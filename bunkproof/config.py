"""Application configuration. All secrets come from environment variables."""
import os
from datetime import timedelta


def _int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return min(max(value, minimum), maximum)


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or os.environ.get("SESSION_SECRET") or (
        None if os.environ.get("RENDER") else "bunkproof-local-dev-secret"
    )

    SUPABASE_URL = (os.environ.get("SUPABASE_URL", "") or "").strip()
    SUPABASE_SERVICE_ROLE_KEY = (
        os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
        or os.environ.get("SUPABASE_KEY", "")
        or os.environ.get("SUPABASE_SERVICE_KEY", "")
    ).strip()

    GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
    GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.1-8b-instant").strip()
    GROQ_CODE_MODEL = os.environ.get("GROQ_CODE_MODEL", "").strip()
    AI_DAILY_LIMIT = _int_env("AI_DAILY_LIMIT", _int_env("DAILY_AI_LIMIT", 25, 1, 200), 1, 200)

    PERMANENT_SESSION_LIFETIME = timedelta(days=180)
    SESSION_COOKIE_NAME = "bunkproof_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool_env("SESSION_COOKIE_SECURE", bool(os.environ.get("RENDER")))

    MAX_CONTENT_LENGTH = 12 * 1024 * 1024  # 12 MB request cap; PDFs are capped at 10 MB.
    JSON_SORT_KEYS = False
