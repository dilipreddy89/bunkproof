"""BunkProof Flask application factory."""
import hmac
import logging
import os
import secrets

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from werkzeug.middleware.proxy_fix import ProxyFix

load_dotenv()

from .ai_service import AIService, GroqClient  # noqa: E402
from .auth import json_error  # noqa: E402
from .config import Config  # noqa: E402
from .errors import ApiError  # noqa: E402
from .store import MemoryStore, SupabaseStore  # noqa: E402

_UNSET = object()
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def ensure_csrf_token() -> str:
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def _build_store(app: Flask, override):
    if override is not _UNSET:
        return override
    if app.config.get("STORE_BACKEND") == "memory" and (
        app.config.get("TESTING") or app.config.get("ALLOW_MEMORY_STORE")
    ):
        app.logger.warning("Using the in-memory store. Data will be lost when the server stops.")
        return MemoryStore()
    url = app.config.get("SUPABASE_URL", "")
    key = app.config.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if url and key:
        return SupabaseStore(url, key)
    return None


def create_app(test_config: dict | None = None) -> Flask:
    test_config = dict(test_config or {})
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object(Config)

    store_override = test_config.pop("STORE", _UNSET)
    ai_override = test_config.pop("AI_CLIENT", _UNSET)
    app.config.update(test_config)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is required on Render. Set it in the Render environment variables.")
    logging.basicConfig(level=logging.INFO)

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    store = _build_store(app, store_override)
    # Auto-create/repair Supabase tables when a direct Postgres URL is given.
    try:
        from .migrate import run_migration

        if store is not None and store.__class__.__name__ == "SupabaseStore":
            run_migration()
    except Exception as exc:  # noqa: BLE001
        app.logger.warning("Auto-migration skipped: %s", exc)
    if ai_override is not _UNSET:
        ai_client = ai_override
    else:
        ai_client = GroqClient(
            app.config.get("GROQ_API_KEY", ""),
            app.config.get("GROQ_MODEL", "llama-3.1-8b-instant"),
            app.config.get("GROQ_CODE_MODEL", ""),
        )
    ai_service = AIService(ai_client, store, app.config.get("AI_DAILY_LIMIT", 25))

    app.extensions["store"] = store
    app.extensions["ai_service"] = ai_service
    app.extensions["ai_client"] = ai_client
    app.extensions["ensure_csrf_token"] = ensure_csrf_token
    app.jinja_env.globals["csrf_token"] = ensure_csrf_token

    @app.before_request
    def csrf_protect():
        if request.path.startswith("/api/") and request.method in MUTATING_METHODS:
            sent = request.headers.get("X-CSRF-Token", "")
            token = session.get("csrf_token", "")
            if not token or not sent or not hmac.compare_digest(sent, token):
                return (
                    jsonify(
                        error="Your security token is missing or expired. Refresh the page and try again.",
                        code="csrf",
                    ),
                    403,
                )
        return None

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        if request.path.startswith("/api/"):
            return json_error(error)
        return render_template("error.html", message=error.message), error.status

    @app.errorhandler(404)
    def handle_not_found(_error):
        if request.path.startswith("/api/"):
            return jsonify(error="That item was not found.", code="not_found"), 404
        return render_template("error.html", message="That page was not found."), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_error):
        if request.path.startswith("/api/"):
            return jsonify(error="That action is not allowed here.", code="method"), 405
        return render_template("error.html", message="That action is not allowed here."), 405

    @app.errorhandler(413)
    def handle_too_large(_error):
        message = "That file is too large. Upload a PDF under 10 MB."
        if request.path.startswith("/api/"):
            return jsonify(error=message, code="too_large"), 413
        return render_template("error.html", message=message), 413

    @app.errorhandler(Exception)
    def handle_unexpected(error):
        app.logger.exception("Unhandled error on %s", request.path)
        message = "Something went wrong on our side. Please try again."
        if request.path.startswith("/api/"):
            return jsonify(error=message, code="server", detail=str(error)[:300]), 500
        return render_template("error.html", message=message), 500

    from .routes.attendance import attendance_bp
    from .routes.auth import auth_bp
    from .routes.battle import battle_bp
    from .routes.code_builder import code_builder_bp
    from .routes.exam import exam_bp
    from .routes.flowcharts import flowcharts_bp
    from .routes.notes import notes_bp
    from .routes.pages import pages_bp
    from .routes.study import study_bp
    from .routes.viva import viva_bp

    for blueprint in (
        pages_bp,
        auth_bp,
        notes_bp,
        study_bp,
        exam_bp,
        battle_bp,
        viva_bp,
        flowcharts_bp,
        code_builder_bp,
        attendance_bp,
    ):
        app.register_blueprint(blueprint)

    return app
