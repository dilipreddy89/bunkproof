"""Flashcards, quizzes, quiz attempts, and the Weak Topic Map."""
from flask import Blueprint, current_app, g, jsonify

from ..ai_service import AIValidationError
from ..auth import login_required
from ..errors import ApiError
from ..utils import int_field, json_body, text_field

study_bp = Blueprint("study", __name__)

QUIZ_SYSTEM = (
    "You are an exam writer for students. Return ONLY valid JSON, with no markdown or extra text. "
    "Questions must be clear, correct, and have exactly one best answer."
)
FLASHCARD_SYSTEM = (
    "You are a study coach who writes short, memorable flashcards. Return ONLY valid JSON, with no markdown or extra text."
)


def quiz_validator(topic: str, count: int):
    def validate(data: dict) -> list[dict]:
        raw = data.get("questions")
        if not isinstance(raw, list) or len(raw) != count:
            raise ValueError("wrong number of questions")
        questions = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("question is not an object")
            text = item.get("question")
            options = item.get("options")
            answer = item.get("answer")
            explanation = item.get("explanation", "")
            if not isinstance(text, str) or not (5 <= len(text.strip()) <= 600):
                raise ValueError("bad question text")
            if not isinstance(options, list) or len(options) != 4:
                raise ValueError("a question needs four options")
            clean_options = []
            for option in options:
                if not isinstance(option, str) or not (1 <= len(option.strip()) <= 250):
                    raise ValueError("bad option")
                clean_options.append(option.strip())
            if len(set(clean_options)) != 4:
                raise ValueError("options must be different")
            if isinstance(answer, bool) or not isinstance(answer, int) or not (0 <= answer <= 3):
                raise ValueError("bad answer index")
            if not isinstance(explanation, str) or len(explanation.strip()) > 600:
                raise ValueError("bad explanation")
            questions.append(
                {
                    "question": text.strip(),
                    "options": clean_options,
                    "answer": answer,
                    "explanation": explanation.strip() or f"The correct answer is {clean_options[answer]}.",
                    "topic": topic,
                }
            )
        return questions

    return validate


def _quiz_prompt(topic: str, count: int, difficulty: str) -> list[dict]:
    user_prompt = (
        f'Create {count} multiple-choice questions on the topic "{topic}" at {difficulty} difficulty.\n'
        "Return JSON in this exact shape:\n"
        '{"questions":[{"question":"...","options":["...","...","...","..."],"answer":0,"explanation":"..."}]}\n'
        "Rules: exactly 4 options per question, answer is the 0-based index of the correct option, "
        "explanation is one or two short sentences, no duplicate options, no numbering inside option text."
    )
    return [{"role": "system", "content": QUIZ_SYSTEM}, {"role": "user", "content": user_prompt}]


def public_quiz(quiz: dict, include_answers: bool = False) -> dict:
    questions = []
    for item in quiz["questions"]:
        question = {"question": item["question"], "options": item["options"]}
        if include_answers:
            question["answer"] = item["answer"]
            question["explanation"] = item["explanation"]
        questions.append(question)
    return {
        "id": quiz["id"],
        "topic": quiz["topic"],
        "difficulty": quiz.get("difficulty", "medium"),
        "question_count": len(questions),
        "questions": questions,
        "created_at": quiz["created_at"],
    }


# ----------------------------- Flashcards -----------------------------


@study_bp.get("/api/flashcards")
@login_required
def list_flashcards():
    rows = current_app.extensions["store"].list_flashcard_sets(g.user["id"])
    return jsonify(sets=rows)


@study_bp.post("/api/flashcards/generate")
@login_required
def generate_flashcards():
    store = current_app.extensions["store"]
    service = current_app.extensions["ai_service"]
    data = json_body()
    topic = text_field(data, "topic", "Topic", 2, 100)
    notes = data.get("notes", "")
    if notes is None:
        notes = ""
    if not isinstance(notes, str) or len(notes) > 6000:
        raise ApiError("Notes must be text under 6000 characters.", 400, "validation")
    count = int_field(data, "count", "Number of cards", 3, 15)

    def validate(payload: dict) -> list[dict]:
        raw = payload.get("cards")
        if not isinstance(raw, list) or len(raw) != count:
            raise ValueError("wrong number of cards")
        cards = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("card is not an object")
            front = item.get("front")
            back = item.get("back")
            if not isinstance(front, str) or not (2 <= len(front.strip()) <= 300):
                raise ValueError("bad card front")
            if not isinstance(back, str) or not (2 <= len(back.strip()) <= 800):
                raise ValueError("bad card back")
            cards.append({"front": front.strip(), "back": back.strip()})
        return cards

    prompt = (
        f'Create {count} flashcards on the topic "{topic}".\n'
        'Return JSON: {"cards":[{"front":"short question or term","back":"clear answer"}]}\n'
        "Rules: front is one question or term, back is two sentences at most. Cover different ideas. No duplicates."
    )
    if notes.strip():
        prompt += f"\n\nBase the cards on these student notes:\n{notes.strip()}"
    messages = [{"role": "system", "content": FLASHCARD_SYSTEM}, {"role": "user", "content": prompt}]
    cards = service.generate_json(g.user["id"], messages, validate, max_tokens=2200, temperature=0.4)
    saved = store.create_flashcard_set(g.user["id"], topic, cards)
    return jsonify(set=saved, ai=service.usage(g.user["id"])), 201


@study_bp.delete("/api/flashcards/<set_id>")
@login_required
def delete_flashcards(set_id: str):
    removed = current_app.extensions["store"].delete_flashcard_set(g.user["id"], set_id)
    if not removed:
        raise ApiError("That flashcard set was not found. It may have been deleted.", 404, "not_found")
    return jsonify(ok=True)


# ----------------------------- Quizzes -----------------------------


@study_bp.post("/api/quizzes/generate")
@login_required
def generate_quiz():
    store = current_app.extensions["store"]
    service = current_app.extensions["ai_service"]
    data = json_body()
    topic = text_field(data, "topic", "Topic", 2, 100)
    difficulty = data.get("difficulty", "medium")
    if difficulty not in {"easy", "medium", "hard"}:
        raise ApiError("Difficulty must be easy, medium, or hard.", 400, "validation")
    count = int_field(data, "count", "Number of questions", 3, 10)
    questions = service.generate_json(
        g.user["id"],
        _quiz_prompt(topic, count, difficulty),
        quiz_validator(topic, count),
        max_tokens=3200,
        temperature=0.4,
    )
    quiz = store.create_quiz(g.user["id"], topic, difficulty, questions)
    return jsonify(quiz=public_quiz(quiz), ai=service.usage(g.user["id"])), 201


@study_bp.get("/api/quizzes/<quiz_id>")
@login_required
def get_quiz(quiz_id: str):
    quiz = current_app.extensions["store"].get_quiz(g.user["id"], quiz_id)
    if not quiz:
        raise ApiError("That quiz was not found. Generate a new quiz.", 404, "not_found")
    return jsonify(quiz=public_quiz(quiz))


@study_bp.post("/api/quizzes/<quiz_id>/submit")
@login_required
def submit_quiz(quiz_id: str):
    store = current_app.extensions["store"]
    quiz = store.get_quiz(g.user["id"], quiz_id)
    if not quiz:
        raise ApiError("That quiz was not found. Generate a new quiz.", 404, "not_found")
    data = json_body()
    answers = data.get("answers")
    questions = quiz["questions"]
    if not isinstance(answers, list) or len(answers) != len(questions):
        raise ApiError("Answer every question before you submit the quiz.", 400, "validation")
    clean_answers = []
    for value in answers:
        if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value <= 3):
            raise ApiError("Answer every question before you submit the quiz.", 400, "validation")
        clean_answers.append(value)

    results = []
    mistakes = []
    correct = 0
    for index, (question, given) in enumerate(zip(questions, clean_answers)):
        is_correct = given == question["answer"]
        correct += 1 if is_correct else 0
        result = {
            "number": index + 1,
            "question": question["question"],
            "options": question["options"],
            "your_answer": given,
            "correct_answer": question["answer"],
            "is_correct": is_correct,
            "explanation": question["explanation"],
        }
        results.append(result)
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
    store.create_quiz_attempt(g.user["id"], quiz["id"], None, quiz["topic"], correct, total, mistakes)
    return jsonify(
        score=correct,
        correct=correct,
        total=total,
        percent=round(100 * correct / total),
        results=results,
        weak_topic=quiz["topic"] if correct < total else None,
    )


# ----------------------------- Weak Topic Map -----------------------------


@study_bp.get("/api/weak-topics")
@login_required
def weak_topics():
    attempts = current_app.extensions["store"].list_quiz_attempts(g.user["id"], 200)
    topics: dict[str, dict] = {}
    for attempt in attempts:
        topic = (attempt.get("topic") or "General").strip() or "General"
        entry = topics.setdefault(
            topic,
            {"topic": topic, "correct": 0, "total": 0, "attempts": 0, "mistakes": [], "last_attempt": ""},
        )
        entry["correct"] += int(attempt.get("correct", 0) or 0)
        entry["total"] += int(attempt.get("total", 0) or 0)
        entry["attempts"] += 1
        if attempt.get("created_at", "") > entry["last_attempt"]:
            entry["last_attempt"] = attempt.get("created_at", "")
        for mistake in attempt.get("mistakes") or []:
            if len(entry["mistakes"]) < 3:
                entry["mistakes"].append(
                    {
                        "question": mistake.get("question", ""),
                        "your_answer": mistake.get("your_answer", ""),
                        "correct_answer": mistake.get("correct_answer", ""),
                    }
                )

    rows = []
    for entry in topics.values():
        total = entry["total"]
        if total <= 0:
            continue
        accuracy = round(100 * entry["correct"] / total)
        if accuracy < 50:
            level, label = "red", "Needs work"
        elif accuracy < 80:
            level, label = "yellow", "Getting there"
        else:
            level, label = "green", "Strong"
        entry["accuracy"] = accuracy
        entry["percent"] = accuracy
        entry["level"] = level
        entry["label"] = label
        rows.append(entry)
    rows.sort(key=lambda row: (row["accuracy"], -row["attempts"], row["topic"].lower()))
    summary = {
        "red": sum(1 for row in rows if row["level"] == "red"),
        "yellow": sum(1 for row in rows if row["level"] == "yellow"),
        "green": sum(1 for row in rows if row["level"] == "green"),
        "topics": len(rows),
        "attempts": len(attempts),
    }
    return jsonify(topics=rows, summary=summary)
