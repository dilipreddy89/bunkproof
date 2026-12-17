"""Small helpers shared by the route modules."""
import re
import uuid
from datetime import date, datetime, timezone

from flask import request

from .errors import ApiError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def new_id() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return utc_now().isoformat(timespec="milliseconds").replace("+00:00", "Z")


def today_utc() -> date:
    return utc_now().date()


def json_body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Send valid JSON in the request body.", 400, "bad_json")
    return data


def text_field(data: dict, key: str, label: str, min_len: int, max_len: int, required: bool = True) -> str:
    value = data.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ApiError(f"{label} must be text.", 400, "validation")
    value = value.strip()
    if required and len(value) < min_len:
        if min_len <= 1:
            raise ApiError(f"Please enter {label.lower()}.", 400, "validation")
        raise ApiError(f"{label} must be at least {min_len} characters.", 400, "validation")
    if len(value) > max_len:
        raise ApiError(f"{label} is too long. Keep it under {max_len} characters.", 400, "validation")
    return value


def int_field(data: dict, key: str, label: str, minimum: int, maximum: int) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ApiError(f"{label} must be a number.", 400, "validation")
    if isinstance(value, float) and not value.is_integer():
        raise ApiError(f"{label} must be a whole number.", 400, "validation")
    value = int(value)
    if value < minimum or value > maximum:
        raise ApiError(f"{label} must be between {minimum} and {maximum}.", 400, "validation")
    return value


def parse_iso_datetime(value, label: str = "Date") -> str:
    if not isinstance(value, str) or not value.strip():
        raise ApiError(f"Please enter a valid {label.lower()}.", 400, "validation")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ApiError(f"Please enter a valid {label.lower()}.", 400, "validation") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    parsed = parsed.astimezone(timezone.utc)
    return parsed.isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_iso_date(value, label: str = "Date") -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        raise ApiError(f"Please enter a valid {label.lower()}.", 400, "validation")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ApiError(f"Please enter a valid {label.lower()}.", 400, "validation") from exc


def safe_next_url(value, default: str = "/") -> str:
    """Only allow same-site absolute paths as redirect targets."""
    if not isinstance(value, str):
        return default
    value = value.strip()
    if not value.startswith("/") or value.startswith("//") or "\\" in value:
        return default
    if len(value) > 200 or any(ch in value for ch in "\r\n\t"):
        return default
    return value


def slugify(text: str, fallback: str = "file", max_len: int = 50) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").lower()).strip("-")
    slug = re.sub(r"-+", "-", slug)[:max_len].strip("-")
    return slug or fallback


def public_user(user: dict) -> dict:
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
    }
