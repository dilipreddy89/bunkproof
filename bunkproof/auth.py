"""Account session helpers. There is no login page: one account is created per device."""
from functools import wraps

from flask import current_app, g, jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash

from .errors import ApiError


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="scrypt")


def verify_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


def _store():
    return current_app.extensions.get("store")


def get_current_user():
    if "user" in g:
        return g.user
    store = _store()
    user_id = session.get("user_id")
    user = store.get_user(user_id) if store and user_id else None
    if user_id and not user:
        session.pop("user_id", None)
    g.user = user
    return user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        store = _store()
        if store is None:
            raise ApiError(
                "BunkProof is not connected to its database yet. The site owner must add the Supabase keys.",
                503,
                "setup",
            )
        user = get_current_user()
        if not user:
            raise ApiError("Please create your free account first.", 401, "auth")
        g.user = user
        return view(*args, **kwargs)

    return wrapped


def json_error(error: ApiError):
    payload = {"error": error.message}
    if error.code:
        payload["code"] = error.code
    if error.details:
        payload["details"] = error.details
    return jsonify(payload), error.status
