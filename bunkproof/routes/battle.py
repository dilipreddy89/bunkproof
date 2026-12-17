"""Quiz Battle: share a code, take the same quiz, and watch a live leaderboard."""
import secrets

from flask import Blueprint, current_app, g, jsonify, request

from ..auth import login_required
from ..errors import ApiError
from ..utils import int_field, json_body, now_iso, text_field
from .study import _quiz_prompt, quiz_validator

battle_bp = Blueprint("battle", __name__)

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))


def _normalize_code(raw: str) -> str:
    code = (raw or "").strip().upper()
    if len(code) != 6 or any(ch not in CODE_ALPHABET for ch in code):
        raise ApiError("This battle link is invalid. Check the code and try again.", 404, "not_found")
    return code


def _get_battle_or_404(code: str) -> dict:
    battle = current_app.extensions["store"].get_battle_by_code(_normalize_code(code))
    if not battle:
        raise ApiError("This battle link is invalid or has expired.", 404, "not_found")
    return battle


def _leaderboard(store, battle_id: str, current_user_id: str) -> list[dict]:
    participants = store.list_battle_participants(battle_id)
    participants.sort(
        key=lambda row: (
            0 if row.get("completed_at") else 1,
            -(int(row.get("score", 0) or 0)),
            row.get("completed_at") or "9999-12-31T23:59:59Z",
            row.get("created_at") or "",
        )
    )
    board = []
    for rank, row in enumerate(participants, start=1):
        board.append(
            {
                "rank": rank,
                "name": row.get("name", "Student"),
                "score": int(row.get("score", 0) or 0),
                "correct": int(row.get("correct", 0) or 0),
                "total": int(row.get("total", 0) or 0),
                "completed": bool(row.get("completed_at")),
                "completed_at": row.get("completed_at"),
                "is_me": row.get("user_id") == current_user_id,
            }
        )
    return board


def _public_participant(row):
    if not row:
        return None
    return {
        "score": int(row.get("score", 0) or 0),
        "correct": int(row.get("correct", 0) or 0),
        "total": int(row.get("total", 0) or 0),
        "completed": bool(row.get("completed_at")),
        "completed_at": row.get("completed_at"),
    }


def _battle_payload(battle: dict, user: dict, include_questions: bool = False) -> dict:
    store = current_app.extensions["store"]
    participant = store.get_battle_participant(battle["id"], user["id"])
    joined = participant is not None
    completed = bool(participant and participant.get("completed_at"))
    board = _leaderboard(store, battle["id"], user["id"])
    payload = {
        "id": battle["id"],
        "code": battle["code"],
        "topic": battle["topic"],
        "host_name": battle.get("host_name", "Student"),
        "question_count": len(battle["questions"]),
        "created_at": battle["created_at"],
        "is_host": battle.get("host_id") == user["id"],
        "joined": joined,
        "completed": completed,
        "participant": _public_participant(participant),
        "participants": len(board),
        "leaderboard": board,
    }
    if include_questions and joined and not completed:
        payload["questions"] = [
            {"question": item["question"], "options": item["options"]} for item in battle["questions"]
        ]
    return payload


def _score_answers(questions: list[dict], answers) -> dict:
    if not isinstance(answers, list) or len(answers) != len(questions):
        raise ApiError("Answer every question before you submit.", 400, "validation")
    clean = []
    for value in answers:
        if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value <= 3):
            raise ApiError("Answer every question before you submit.", 400, "validation")
        clean.append(value)
    correct = 0
    results = []
    mistakes = []
    for number, (question, given) in enumerate(zip(questions, clean), start=1):
        is_correct = given == question["answer"]
        correct += 1 if is_correct else 0
        results.append(
            {
                "number": number,
                "question": question["question"],
                "options": question["options"],
                "your_answer": given,
                "correct_answer": question["answer"],
                "is_correct": is_correct,
                "explanation": question["explanation"],
            }
        )
        if not is_correct:
            mistakes.append(
                {
                    "question": question["question"],
                    "your_answer": question["options"][given],
                    "correct_answer": question["options"][question["answer"]],
                    "explanation": question["explanation"],
                }
            )
    total = len(questions)
    return {
        "score": correct,
        "correct": correct,
        "total": total,
        "percent": round(100 * correct / total) if total else 0,
        "results": results,
        "mistakes": mistakes,
    }


@battle_bp.post("/api/battles")
@login_required
def create_battle():
    store = current_app.extensions["store"]
    service = current_app.extensions["ai_service"]
    data = json_body()
    topic = text_field(data, "topic", "Topic", 2, 100)
    count = int_field(data, "question_count", "Number of questions", 3, 10)
    questions = service.generate_json(
        g.user["id"],
        _quiz_prompt(topic, count, "medium"),
        quiz_validator(topic, count),
        max_tokens=3200,
        temperature=0.5,
    )
    for _ in range(10):
        code = _new_code()
        if not store.get_battle_by_code(code):
            break
    else:  # pragma: no cover - extremely unlikely
        raise ApiError("Could not create a battle code. Please try again.", 503, "server")
    battle = store.create_battle(g.user["id"], g.user["name"], code, topic, questions)
    return (
        jsonify(battle=_battle_payload(battle, g.user, include_questions=True), ai=service.usage(g.user["id"])),
        201,
    )


@battle_bp.get("/api/battles/<code>")
@login_required
def get_battle(code: str):
    battle = _get_battle_or_404(code)
    return jsonify(battle=_battle_payload(battle, g.user, include_questions=True))


@battle_bp.post("/api/battles/<code>/join")
@login_required
def join_battle(code: str):
    store = current_app.extensions["store"]
    battle = _get_battle_or_404(code)
    store.join_battle(battle["id"], g.user["id"], g.user["name"])
    return jsonify(battle=_battle_payload(battle, g.user, include_questions=True))


@battle_bp.post("/api/battles/<code>/submit")
@login_required
def submit_battle(code: str):
    store = current_app.extensions["store"]
    battle = _get_battle_or_404(code)
    participant = store.get_battle_participant(battle["id"], g.user["id"])
    if not participant:
        raise ApiError("Join the battle before you submit your answers.", 403, "not_joined")
    if participant.get("completed_at"):
        raise ApiError("You already finished this battle.", 409, "already_done")
    scored = _score_answers(battle["questions"], json_body().get("answers"))
    updated = store.submit_battle(
        battle["id"], g.user["id"], scored["score"], scored["correct"], scored["total"]
    )
    if not updated or not updated.get("completed_at"):
        raise ApiError("You already finished this battle.", 409, "already_done")
    store.create_quiz_attempt(
        g.user["id"],
        None,
        battle["code"],
        battle["topic"],
        scored["correct"],
        scored["total"],
        scored["mistakes"],
    )
    result = {key: scored[key] for key in ("score", "correct", "total", "percent", "results")}
    payload = _battle_payload(battle, g.user, include_questions=False)
    return jsonify(result=result, battle=payload, leaderboard=payload["leaderboard"])


@battle_bp.get("/api/battles/<code>/leaderboard")
@login_required
def battle_leaderboard(code: str):
    battle = _get_battle_or_404(code)
    payload = _battle_payload(battle, g.user, include_questions=False)
    return jsonify(
        leaderboard=payload["leaderboard"],
        participants=payload["participants"],
        joined=payload["joined"],
        updated_at=now_iso(),
    )
