"""Viva Simulator: a strict examiner that asks follow-up questions and scores each answer."""
from flask import Blueprint, current_app, g, jsonify

from ..auth import login_required
from ..errors import ApiError
from ..utils import int_field, json_body, text_field

viva_bp = Blueprint("viva", __name__)

START_SYSTEM = (
    "You are a strict but fair university viva examiner. You test real understanding, not memorised definitions. "
    "Return ONLY valid JSON, with no markdown or extra text."
)
ANSWER_SYSTEM = (
    "You are a strict university viva examiner. Score the student's answer honestly from 0 to 10. "
    "Be concise and specific. Ask one follow-up question that probes their reasoning or fills a gap. "
    "Return ONLY valid JSON, with no markdown or extra text."
)


def _verdict(percentage: int) -> str:
    if percentage >= 85:
        return "Excellent. You know the subject well and defended your answers."
    if percentage >= 70:
        return "Good. Your answers are solid, but a few gaps remain."
    if percentage >= 50:
        return "Almost there. Revise the weak areas and try again."
    return "Not ready yet. Review the basics and try the viva again."


def _public_viva(row: dict) -> dict:
    messages = row.get("messages", [])
    answered = sum(1 for item in messages if item.get("role") == "student")
    total_score = float(row.get("total_score") or 0)
    percentage = round(100 * total_score / (answered * 10)) if answered else None
    return {
        "id": row["id"],
        "subject": row["subject"],
        "max_questions": row["max_questions"],
        "messages": messages,
        "question_count": row["question_count"],
        "answered": answered,
        "status": row["status"],
        "total_score": round(total_score, 1),
        "percentage": percentage,
        "final_verdict": row.get("final_verdict", ""),
        "created_at": row["created_at"],
        "updated_at": row.get("updated_at", row["created_at"]),
    }


def _transcript(messages: list[dict]) -> str:
    lines = []
    for item in messages:
        speaker = "Examiner" if item.get("role") == "examiner" else "Student"
        lines.append(f"{speaker}: {item.get('content', '')}")
    return "\n".join(lines)


def _get_session_or_404(session_id: str) -> dict:
    row = current_app.extensions["store"].get_viva_session(g.user["id"], session_id)
    if not row:
        raise ApiError("That viva session was not found. Start a new viva.", 404, "not_found")
    return row


@viva_bp.post("/api/viva")
@login_required
def start_viva():
    store = current_app.extensions["store"]
    service = current_app.extensions["ai_service"]
    data = json_body()
    subject = text_field(data, "subject", "Subject", 2, 100)
    max_questions = int_field(data, "max_questions", "Number of questions", 3, 7) if "max_questions" in data else 5

    def validate(payload: dict) -> str:
        question = payload.get("question")
        if not isinstance(question, str) or not (10 <= len(question.strip()) <= 700):
            raise ValueError("bad opening question")
        return question.strip()

    messages = [
        {"role": "system", "content": START_SYSTEM},
        {
            "role": "user",
            "content": (
                f'Start a strict viva on the subject "{subject}".\n'
                'Ask the first question. Start with a core concept, then later questions can go deeper.\n'
                'Return JSON: {"question":"the first question","topic":"short topic name"}\n'
                "Ask one question only. Do not greet the student or give hints."
            ),
        },
    ]
    question = service.generate_json(g.user["id"], messages, validate, max_tokens=500, temperature=0.5)
    saved = store.create_viva_session(
        g.user["id"], subject, max_questions, [{"role": "examiner", "content": question}], 1
    )
    return jsonify(viva=_public_viva(saved), ai=service.usage(g.user["id"])), 201


@viva_bp.get("/api/viva/<session_id>")
@login_required
def get_viva(session_id: str):
    return jsonify(viva=_public_viva(_get_session_or_404(session_id)))


@viva_bp.post("/api/viva/<session_id>/answer")
@login_required
def answer_viva(session_id: str):
    store = current_app.extensions["store"]
    service = current_app.extensions["ai_service"]
    session = _get_session_or_404(session_id)
    if session["status"] != "active":
        raise ApiError("This viva is already finished. Start a new viva to try again.", 409, "already_done")
    answer = text_field(json_body(), "answer", "Answer", 1, 3000)

    messages = list(session.get("messages", []))
    max_questions = int(session["max_questions"])
    question_number = min(int(session.get("question_count", 1)), max_questions)
    is_final = question_number >= max_questions

    def validate(payload: dict) -> dict:
        score = payload.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not (0 <= score <= 10):
            raise ValueError("score must be between 0 and 10")
        feedback = payload.get("feedback")
        if not isinstance(feedback, str) or not (1 <= len(feedback.strip()) <= 500):
            raise ValueError("bad feedback")
        next_question = payload.get("next_question")
        if next_question is None:
            next_question = ""
        if not isinstance(next_question, str):
            raise ValueError("bad next question")
        next_question = next_question.strip()
        if not is_final and not (8 <= len(next_question) <= 700):
            raise ValueError("missing follow-up question")
        verdict = payload.get("final_verdict") or ""
        if not isinstance(verdict, str):
            verdict = ""
        return {
            "score": int(round(score)),
            "feedback": feedback.strip(),
            "next_question": "" if is_final else next_question,
            "final_verdict": verdict.strip()[:300],
        }

    transcript = _transcript(messages)
    prompt = (
        f"Subject: {subject_of(session)}\n"
        f"Viva transcript so far:\n{transcript}\n\n"
        f"Student's answer to question {question_number}: {answer}\n\n"
        f"Question {question_number} of {max_questions}. "
        + ("This is the FINAL question. Set next_question to an empty string and give a final verdict." if is_final else "Ask one strict follow-up or next question.")
        + "\nReturn JSON: {\"score\": 0-10, \"feedback\": \"specific comment on this answer\", "
        "\"next_question\": \"one follow-up question, or empty on the final question\", "
        "\"final_verdict\": \"short final remark on the final question, otherwise empty\"}\n"
        "Keep feedback under 45 words and the next question under 40 words. The score must be a whole number."
    )
    ai_messages = [{"role": "system", "content": ANSWER_SYSTEM}, {"role": "user", "content": prompt}]
    evaluated = service.generate_json(
        g.user["id"], ai_messages, validate, max_tokens=700, temperature=0.3
    )

    messages.append(
        {
            "role": "student",
            "content": answer,
            "feedback": evaluated["feedback"],
            "score": evaluated["score"],
        }
    )
    total_score = round(float(session.get("total_score") or 0) + evaluated["score"], 2)
    if is_final:
        answered = sum(1 for item in messages if item.get("role") == "student")
        percentage = round(100 * total_score / (answered * 10)) if answered else 0
        verdict = evaluated["final_verdict"] or _verdict(percentage)
        updated = store.update_viva_session(
            g.user["id"], session_id, messages, max_questions, "completed", total_score, verdict
        )
    else:
        messages.append({"role": "examiner", "content": evaluated["next_question"]})
        updated = store.update_viva_session(
            g.user["id"], session_id, messages, question_number + 1, "active", total_score, ""
        )
    return jsonify(viva=_public_viva(updated), ai=service.usage(g.user["id"]))


def subject_of(session: dict) -> str:
    return session.get("subject", "the subject")


@viva_bp.post("/api/viva/<session_id>/finish")
@login_required
def finish_viva(session_id: str):
    store = current_app.extensions["store"]
    session = _get_session_or_404(session_id)
    if session["status"] != "active":
        return jsonify(viva=_public_viva(session))
    messages = session.get("messages", [])
    answered = sum(1 for item in messages if item.get("role") == "student")
    if answered == 0:
        raise ApiError("Answer at least one question before you end the viva.", 400, "validation")
    total_score = float(session.get("total_score") or 0)
    percentage = round(100 * total_score / (answered * 10))
    updated = store.update_viva_session(
        g.user["id"],
        session_id,
        messages,
        int(session.get("question_count", answered)),
        "completed",
        total_score,
        _verdict(percentage),
    )
    return jsonify(viva=_public_viva(updated))
