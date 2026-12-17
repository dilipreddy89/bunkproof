"""Exam Rescue: exam date and syllabus become a day-by-day study plan."""
from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify

from ..ai_service import AIValidationError
from ..auth import login_required
from ..errors import ApiError
from ..utils import int_field, json_body, parse_iso_date, text_field, today_utc

exam_bp = Blueprint("exam", __name__)

EXAM_SYSTEM = (
    "You are a calm exam coach. Build realistic, balanced revision plans for students. "
    "Return ONLY valid JSON, with no markdown or extra text."
)
MAX_PLAN_DAYS = 30


def _clean_list(value, limit: int = 5, max_len: int = 160) -> list[str]:
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        if isinstance(item, (str, int, float)):
            text = str(item).strip()
            if text and len(text) <= max_len and text not in result:
                result.append(text)
        if len(result) >= limit:
            break
    return result


@exam_bp.get("/api/exam-plans")
@login_required
def list_exam_plans():
    rows = current_app.extensions["store"].list_exam_plans(g.user["id"])
    return jsonify(plans=rows)


@exam_bp.post("/api/exam-plans/generate")
@login_required
def generate_exam_plan():
    store = current_app.extensions["store"]
    service = current_app.extensions["ai_service"]
    data = json_body()
    title = text_field(data, "title", "Exam name", 1, 80, required=False) or "Exam plan"
    exam_date = parse_iso_date(data.get("exam_date"), "Exam date")
    today = today_utc()
    days_until = (exam_date - today).days
    if days_until < 0:
        raise ApiError("The exam date is in the past. Choose today or a future date.", 400, "validation")
    if days_until + 1 > MAX_PLAN_DAYS:
        raise ApiError(
            f"Exam Rescue plans exams in the next {MAX_PLAN_DAYS} days. Choose an exam date within {MAX_PLAN_DAYS} days.",
            400,
            "validation",
        )
    daily_hours = int_field(data, "daily_hours", "Daily study hours", 1, 12)
    syllabus = text_field(data, "syllabus", "Syllabus", 10, 4000)
    dates = [(today + timedelta(days=offset)).isoformat() for offset in range(days_until + 1)]

    def validate(payload: dict) -> list[dict]:
        raw_days = payload.get("days")
        if not isinstance(raw_days, list) or not raw_days or not any(isinstance(item, dict) for item in raw_days):
            raise ValueError("plan has no days")
        by_date = {}
        for item in raw_days:
            if isinstance(item, dict):
                key = str(item.get("date", ""))[:10]
                if key:
                    by_date[key] = item
        plan = []
        for index, day_date in enumerate(dates):
            item = by_date.get(day_date)
            if item is None:
                # Fall back to the matching position, then to a simple revision day.
                positional = raw_days[index] if index < len(raw_days) else None
                item = positional if isinstance(positional, dict) else {}
            focus = str(item.get("focus") or "Revision and practice").strip()[:120] or "Revision and practice"
            topics = _clean_list(item.get("topics"), 4, 100) or [focus]
            tasks = _clean_list(item.get("tasks"), 4, 180) or [
                "Review the topics and write short notes.",
                "Solve practice questions without looking at the answers.",
            ]
            raw_hours = item.get("hours")
            if isinstance(raw_hours, (int, float)) and not isinstance(raw_hours, bool) and 0 < raw_hours <= 24:
                hours = min(float(raw_hours), float(daily_hours))
            else:
                hours = float(daily_hours)
            plan.append(
                {
                    "day": index + 1,
                    "date": day_date,
                    "focus": focus,
                    "topics": topics,
                    "tasks": tasks,
                    "hours": round(hours, 1),
                }
            )
        return plan

    date_lines = "\n".join(f"- Day {i + 1}: {value}" for i, value in enumerate(dates))
    prompt = (
        f'Create a daily study plan for "{title}".\n'
        f"Exam date: {exam_date.isoformat()}. Today: {today.isoformat()}. Total study days: {len(dates)}.\n"
        f"Available study time: about {daily_hours} hours per day.\n"
        f"Use these exact day numbers and dates:\n{date_lines}\n\n"
        f"Syllabus:\n{syllabus}\n\n"
        "Return JSON in this exact shape:\n"
        '{"days":[{"day":1,"date":"YYYY-MM-DD","focus":"main goal for the day","topics":["topic 1","topic 2"],"tasks":["specific task 1","specific task 2"],"hours":2}]}\n'
        "Rules: include one entry for every date listed above. Cover all syllabus topics, start with the basics, "
        "add revision and practice tests near the end, keep the last day for a light final review. "
        "Keep each task short and doable. Do not add rest days."
    )
    messages = [{"role": "system", "content": EXAM_SYSTEM}, {"role": "user", "content": prompt}]
    plan = service.generate_json(
        g.user["id"], messages, validate, max_tokens=3800, temperature=0.4
    )
    saved = store.create_exam_plan(
        g.user["id"], exam_date.isoformat(), title, syllabus, float(daily_hours), plan
    )
    return jsonify(plan=saved, ai=service.usage(g.user["id"])), 201


@exam_bp.delete("/api/exam-plans/<plan_id>")
@login_required
def delete_exam_plan(plan_id: str):
    removed = current_app.extensions["store"].delete_exam_plan(g.user["id"], plan_id)
    if not removed:
        raise ApiError("That study plan was not found. It may have been deleted.", 404, "not_found")
    return jsonify(ok=True)
