"""Attendance 'Can I bunk?' calculator and assignment deadline tracker."""
from flask import Blueprint, current_app, g, jsonify

from ..auth import login_required
from ..errors import ApiError
from ..utils import int_field, json_body, parse_iso_datetime, text_field

attendance_bp = Blueprint("attendance", __name__)

PRIORITIES = {"low", "medium", "high"}


# ----------------------------- Attendance -----------------------------


def attendance_stats(attended: int, total: int, required: int) -> dict:
    """Return how many classes can be bunked, or how many must be attended to recover."""
    if total == 0:
        return {
            "current_percent": None,
            "required_percent": required,
            "can_bunk": 0,
            "needed_to_recover": 0,
            "status": "empty",
            "message": "No classes held yet. Update this course after a class happens.",
        }
    current = 100.0 * attended / total
    if attended * 100 >= required * total:
        can_bunk = (attended * 100 - required * total) // required
        if can_bunk > 0:
            status = "safe"
            noun = "class" if can_bunk == 1 else "classes"
            message = f"You can bunk {can_bunk} {noun} and still stay at or above {required}%."
        else:
            status = "at_limit"
            message = f"You are right at the {required}% limit. Do not bunk the next class."
        return {
            "current_percent": round(current, 1),
            "required_percent": required,
            "can_bunk": int(can_bunk),
            "needed_to_recover": 0,
            "status": status,
            "message": message,
        }
    can_bunk = 0
    if required >= 100:
        needed = None
        message = "You cannot reach 100% this semester because you already missed a class."
    else:
        deficit = required * total - 100 * attended
        step = 100 - required
        needed = (deficit + step - 1) // step
        noun = "class" if needed == 1 else "classes"
        message = f"Attend the next {needed} {noun} in a row to reach {required}%."
    return {
        "current_percent": round(current, 1),
        "required_percent": required,
        "can_bunk": can_bunk,
        "needed_to_recover": needed,
        "status": "below",
        "message": message,
    }


def _attendance_payload(row: dict) -> dict:
    return {
        **row,
        "stats": attendance_stats(int(row["attended"]), int(row["total"]), int(row["required_percent"])),
    }


def _attendance_fields(data: dict) -> tuple[str, int, int, int]:
    name = text_field(data, "name", "Course name", 1, 80)
    attended = int_field(data, "attended", "Classes attended", 0, 10000)
    total = int_field(data, "total", "Total classes", 0, 10000)
    required = int_field(data, "required_percent", "Required attendance", 1, 100)
    if attended > total:
        raise ApiError("Classes attended cannot be more than total classes.", 400, "validation")
    return name, attended, total, required


@attendance_bp.get("/api/attendance")
@login_required
def list_attendance():
    rows = current_app.extensions["store"].list_attendance(g.user["id"])
    return jsonify(courses=[_attendance_payload(row) for row in rows])


@attendance_bp.post("/api/attendance")
@login_required
def create_attendance():
    name, attended, total, required = _attendance_fields(json_body())
    row = current_app.extensions["store"].create_attendance(g.user["id"], name, attended, total, required)
    return jsonify(course=_attendance_payload(row)), 201


@attendance_bp.patch("/api/attendance/<course_id>")
@login_required
def update_attendance(course_id: str):
    name, attended, total, required = _attendance_fields(json_body())
    row = current_app.extensions["store"].update_attendance(g.user["id"], course_id, attended, total, required)
    if not row:
        raise ApiError("That course was not found. It may have been deleted.", 404, "not_found")
    return jsonify(course=_attendance_payload(row))


@attendance_bp.delete("/api/attendance/<course_id>")
@login_required
def delete_attendance(course_id: str):
    removed = current_app.extensions["store"].delete_attendance(g.user["id"], course_id)
    if not removed:
        raise ApiError("That course was not found. It may have been deleted.", 404, "not_found")
    return jsonify(ok=True)


# ----------------------------- Assignments -----------------------------


def _optional_text(value, label: str, max_len: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ApiError(f"{label} must be text.", 400, "validation")
    value = value.strip()
    if len(value) > max_len:
        raise ApiError(f"{label} is too long. Keep it under {max_len} characters.", 400, "validation")
    return value


def _assignment_fields(data: dict, existing: dict | None = None) -> dict:
    merged = dict(existing or {})
    for key, default in (
        ("title", ""),
        ("subject", ""),
        ("due_date", ""),
        ("priority", "medium"),
        ("notes", ""),
        ("completed", False),
    ):
        merged.setdefault(key, default)

    if existing is None or "title" in data:
        merged["title"] = text_field(data, "title", "Assignment title", 1, 120)
    if existing is None or "subject" in data:
        merged["subject"] = _optional_text(data.get("subject"), "Subject", 80)
    if existing is None or "due_date" in data:
        merged["due_date"] = parse_iso_datetime(data.get("due_date"), "Due date")
    if existing is None or "priority" in data:
        priority = data.get("priority", "medium")
        if priority not in PRIORITIES:
            raise ApiError("Priority must be low, medium, or high.", 400, "validation")
        merged["priority"] = priority
    if existing is None or "notes" in data:
        merged["notes"] = _optional_text(data.get("notes"), "Notes", 1000)
    if "completed" in data:
        if not isinstance(data["completed"], bool):
            raise ApiError("Completed must be true or false.", 400, "validation")
        merged["completed"] = data["completed"]
    return merged


def _sorted_assignments(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda row: (bool(row.get("completed")), row.get("due_date", ""), row.get("created_at", "")))


@attendance_bp.get("/api/assignments")
@login_required
def list_assignments():
    rows = current_app.extensions["store"].list_assignments(g.user["id"])
    return jsonify(assignments=_sorted_assignments(rows))


@attendance_bp.post("/api/assignments")
@login_required
def create_assignment():
    fields = _assignment_fields(json_body())
    row = current_app.extensions["store"].create_assignment(
        g.user["id"],
        fields["title"],
        fields["subject"],
        fields["due_date"],
        fields["priority"],
        fields["notes"],
    )
    return jsonify(assignment=row), 201


@attendance_bp.patch("/api/assignments/<assignment_id>")
@login_required
def update_assignment(assignment_id: str):
    store = current_app.extensions["store"]
    existing = store.get_assignment(g.user["id"], assignment_id)
    if not existing:
        raise ApiError("That assignment was not found. It may have been deleted.", 404, "not_found")
    fields = _assignment_fields(json_body(), existing)
    row = store.update_assignment(g.user["id"], assignment_id, fields)
    if not row:
        raise ApiError("That assignment was not found. It may have been deleted.", 404, "not_found")
    return jsonify(assignment=row)


@attendance_bp.delete("/api/assignments/<assignment_id>")
@login_required
def delete_assignment(assignment_id: str):
    removed = current_app.extensions["store"].delete_assignment(g.user["id"], assignment_id)
    if not removed:
        raise ApiError("That assignment was not found. It may have been deleted.", 404, "not_found")
    return jsonify(ok=True)
