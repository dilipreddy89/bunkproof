"""Account creation and session endpoints. There is no login page by design."""
import re

from flask import Blueprint, current_app, jsonify, request, session

from ..auth import get_current_user, hash_password
from ..errors import ApiError, DuplicateEmailError
from ..utils import EMAIL_RE, json_body, new_id, now_iso, public_user

auth_bp = Blueprint("auth", __name__)


def _validate_signup(data: dict) -> tuple[str, str, str]:
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    if not isinstance(name, str) or not (2 <= len(name.strip()) <= 60):
        raise ApiError("Please enter your name (2 to 60 characters).", 400, "validation")
    if not isinstance(email, str):
        raise ApiError("Please enter a valid email address.", 400, "validation")
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL_RE.fullmatch(email):
        raise ApiError("Please enter a valid email address.", 400, "validation")
    if not isinstance(password, str) or not (8 <= len(password) <= 128):
        raise ApiError("Password must be 8 to 128 characters.", 400, "validation")
    return re.sub(r"\s+", " ", name.strip()), email, password


@auth_bp.get("/api/session")
def get_session():
    store = current_app.extensions.get("store")
    service = current_app.extensions["ai_service"]
    token = current_app.extensions["ensure_csrf_token"]()
    user = get_current_user() if store else None
    usage = service.usage(user["id"]) if user else None
    return jsonify(
        user=public_user(user) if user else None,
        csrf_token=token,
        ai=usage,
        database=store is not None,
        ai_configured=bool(service.is_configured),
    )


@auth_bp.post("/api/auth/signup")
def signup():
    store = current_app.extensions.get("store")
    if store is None:
        raise ApiError(
            "BunkProof is not connected to its database yet. The site owner must add the Supabase keys.",
            503,
            "setup",
        )
    data = json_body()
    name, email, password = _validate_signup(data)
    user_row = {
        "id": new_id(),
        "name": name,
        "email": email,
        "password_hash": hash_password(password),
        "created_at": now_iso(),
    }
    try:
        created = store.create_user(user_row)
    except DuplicateEmailError as exc:
        raise ApiError(
            "An account with this email already exists. If it is yours, use the device where you are already signed in.",
            409,
            "email_taken",
        ) from exc

    session.clear()
    session["user_id"] = created["id"]
    session.permanent = True
    token = current_app.extensions["ensure_csrf_token"]()
    return jsonify(user=public_user(created), csrf_token=token), 201


@auth_bp.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify(ok=True)
