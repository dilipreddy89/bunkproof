"""HTML pages and health check."""
import re

from flask import Blueprint, abort, current_app, jsonify, render_template

from ..auth import get_current_user
from ..utils import public_user

pages_bp = Blueprint("pages", __name__)

BATTLE_CODE_RE = re.compile(r"^[A-Z0-9]{6}$")


def _render_app(user, battle_code=""):
    token = current_app.extensions["ensure_csrf_token"]()
    return render_template(
        "app.html",
        user=public_user(user),
        csrf_token=token,
        initial_battle_code=battle_code,
    )


def _render_auth(auth_mode="signup", next_url="/", join_code=""):
    token = current_app.extensions["ensure_csrf_token"]()
    return render_template(
        "signup.html",
        csrf_token=token,
        next_url=next_url,
        join_code=join_code,
        auth_mode=auth_mode,
    )


@pages_bp.get("/")
def home():
    user = get_current_user()
    if not user:
        return _render_auth("signup", "/", "")
    return _render_app(user)


@pages_bp.get("/login")
def login_page():
    user = get_current_user()
    if user:
        return _render_app(user)
    return _render_auth("login", "/", "")


@pages_bp.get("/signup")
def signup_page():
    user = get_current_user()
    if user:
        return _render_app(user)
    return _render_auth("signup", "/", "")


@pages_bp.get("/battle/<code>")
def battle_page(code: str):
    code = (code or "").strip().upper()
    if not BATTLE_CODE_RE.fullmatch(code):
        abort(404)
    user = get_current_user()
    if not user:
        return _render_auth("signup", f"/battle/{code}", code)
    return _render_app(user, battle_code=code)


@pages_bp.get("/healthz")
def healthz():
    service = current_app.extensions["ai_service"]
    return jsonify(
        ok=True,
        service="bunkproof",
        database=current_app.extensions.get("store") is not None,
        ai_configured=bool(service.is_configured),
    )
