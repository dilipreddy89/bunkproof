"""BunkProof — free AI study buddy for students.
Flask + Groq + Supabase. Deployed on Render (free tier) with gunicorn.
No payments, no ads, no premium. API keys live ONLY in env vars.
"""
import hashlib
import hmac
import io
import json
import os
import random
import re
import string
import zipfile
from datetime import date, datetime

import requests
from flask import (
    Flask, Response, abort, jsonify, redirect, render_template,
    request, session, url_for,
)
from pypdf import PdfReader
from werkzeug.security import check_password_hash, generate_password_hash

from db import db

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB uploads

@app.after_request
def _no_cache(resp):
    # Keep browsers from showing a stale page after a new deploy.
    if resp.mimetype in ("text/html", "application/json"):
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
    return resp
app.secret_key = os.environ.get("SESSION_SECRET", os.urandom(32).hex())

GROQ_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_URL = os.environ.get(
    "GROQ_BASE_URL", "https://api.groq.com/openai/v1/chat/completions"
)
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
DAILY_AI_LIMIT = int(os.environ.get("DAILY_AI_LIMIT", "500"))
AI_TIMEOUT = int(os.environ.get("AI_TIMEOUT", "60"))


# ---------------------------------------------------------------- helpers
def flash_error(msg):
    """Return a small JSON error the frontend shows as a friendly toast."""
    return jsonify({"ok": False, "error": msg}), 400


def db_ready():
    if not db.ready():
        raise RuntimeError(
            "Database is not configured yet. Ask the admin to add SUPABASE_URL "
            "and SUPABASE_KEY."
        )


def login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if "uid" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "Please create an account or refresh the page first."}), 401
            return redirect(url_for("signup"))
        return f(*args, **kwargs)

    return wrapper


def get_user():
    if "uid" not in session:
        return None
    try:
        return db.select_one("users", {"id": session["uid"]})
    except Exception:
        return None


def _today():
    return date.today().isoformat()


def user_rows(table, order, limit):
    """Fetch the signed-in user's rows; never crash the page if the DB is down.
    Returns (rows, db_error_flag)."""
    try:
        return db.select(table, {"user_id": session["uid"]}, order=order, limit=limit), False
    except Exception:
        return [], True


def ai_left_today(uid):
    """How many AI calls this user still has today."""
    try:
        row = db.select_one("ai_usage", {"user_id": uid, "day": _today()})
        return DAILY_AI_LIMIT - (row or {}).get("count", 0)
    except Exception:
        return DAILY_AI_LIMIT


class _AiError(Exception):
    pass


def _groq_call(messages, json_mode=False, temperature=0.5, max_tokens=2048):
    """One raw Groq API call. Raises _AiError with a friendly message on failure."""
    if not GROQ_KEY:
        raise _AiError("AI is not configured yet. Ask the admin to add the GROQ_API_KEY.")
    body = {
        "model": GROQ_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    try:
        r = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
            json=body,
            timeout=AI_TIMEOUT,
        )
    except requests.Timeout:
        raise _AiError("⏱️ The AI took too long to answer. Please try again.")
    except Exception:
        raise _AiError("⚠️ Could not reach the AI service. Please try again in a moment.")
    if r.status_code == 429:
        raise _AiError("😮 AI is super busy right now, try again in a few seconds.")
    if not r.ok:
        raise _AiError("⚠️ Could not reach the AI service. Please try again in a moment.")
    try:
        return r.json()["choices"][0]["message"]["content"]
    except Exception:
        raise _AiError("⚠️ The AI gave a strange answer. Please try again.")


def use_ai(uid, prompt_messages, json_mode=False, temperature=0.5, max_tokens=2048):
    """One Groq call, with per-user daily rate limiting.
    Returns (text, None) on success or (None, friendly_error_message).
    """
    left = ai_left_today(uid)
    if left <= 0:
        return None, (
            f"😅 You've used all {DAILY_AI_LIMIT} free AI answers for today. "
            "They refill tomorrow — meanwhile try Notes, Flashcards, "
            "the Bunk calculator, Pomodoro and Deadlines, they work without AI!"
        )
    try:
        text = _groq_call(prompt_messages, json_mode, temperature, max_tokens)
    except _AiError as e:
        return None, str(e)

    # record usage
    try:
        row = db.select_one("ai_usage", {"user_id": uid, "day": _today()})
        if row:
            db.update("ai_usage", {"user_id": uid, "day": _today()}, {"count": row["count"] + 1})
        else:
            db.insert("ai_usage", {"user_id": uid, "day": _today(), "count": 1})
    except Exception:
        pass
    return text, None


def extract_json(text):
    """Robustly pull a JSON object out of an LLM answer."""
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    return None


SYSTEM_STUDENT = (
    "You are BunkProof's helpful study tutor for college students. "
    "Explain simply, use examples, be encouraging but honest. Keep answers compact."
)


def parse_date(s, required=True):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        if required:
            raise ValueError("Please give a valid date like 2026-12-20.")
        return None


@app.context_processor
def inject_layout():
    """Every template gets user, ai_left and db_error so the sidebar works on all pages."""
    ctx = {"user": None, "ai_left": 0, "db_error": False}
    if "uid" in session:
        u = get_user()
        if u:
            ctx["user"] = u
            ctx["ai_left"] = ai_left_today(session["uid"])
    return ctx


# ---------------------------------------------------------------- auth (no login page: create account, then stay signed in)
@app.route("/")
def home():
    if "uid" not in session:
        return redirect(url_for("signup"))
    user = get_user()
    if not user:
        session.clear()
        return redirect(url_for("signup"))
    return render_template("index.html", user=user, ai_left=ai_left_today(session["uid"]))


@app.route("/ask")
@login_required
def ask_page():
    return render_template("ask.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "GET":
        if "uid" in session:
            return redirect(url_for("home"))
        return render_template("signup.html", error=None)
    name = (request.form.get("name") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    if not name or "@" not in email or len(password) < 6:
        return render_template(
            "signup.html",
            error="Please fill everything in. Password needs at least 6 characters.",
        ), 400
    try:
        db_ready()
        existing = db.select_one("users", {"email": email})
        if existing:
            # existing users keep their account; just sign them back in
            if check_password_hash(existing["password_hash"], password):
                session["uid"] = existing["id"]
                return redirect(url_for("home"))
            return render_template(
                "signup.html",
                error="That email already has an account with a different password. Try that password, or use another email.",
            ), 400
        row = db.insert(
            "users",
            {"name": name, "email": email, "password_hash": generate_password_hash(password)},
        )
        session["uid"] = row[0]["id"]
        return redirect(url_for("home"))
    except RuntimeError as e:
        return render_template("signup.html", error=str(e)), 500
    except Exception:
        app.logger.exception("signup failed: database error")
        return render_template(
            "signup.html",
            error="Could not reach the database. Please try again in a minute.",
        ), 500


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("signup"))


# ---------------------------------------------------------------- doubts (multi-turn chat, PDF upload)
@app.route("/api/doubts", methods=["POST"])
@login_required
def doubts_route():
    data = request.get_json(force=True, silent=True) or {}
    q = (data.get("question") or "").strip()
    file_b64 = data.get("file_b64")  # optional PDF, base64 (single)
    files_b64 = data.get("files_b64") or []  # optional multiple PDFs
    if file_b64 and not files_b64:
        files_b64 = [file_b64]
    if not q and not files_b64:
        return flash_error("Type a question first 🙂")

    # load conversation (last 10 messages keep it going without token bloat)
    convo = data.get("history") or []
    try:
        doubt_id = data.get("doubt_id")
        if doubt_id:
            row = db.select_one("doubts", {"id": doubt_id, "user_id": session["uid"]})
            if row:
                convo = row["messages"]
    except Exception:
        pass

    pdf_text = ""
    if files_b64:
        import base64
        parts = []
        for fb in files_b64[:5]:
            try:
                raw = base64.b64decode(fb)
                reader = PdfReader(io.BytesIO(raw))
                pages = []
                for pp in reader.pages[:15]:
                    t = (pp.extract_text() or "").strip()
                    if t:
                        pages.append(t)
                t = "\n".join(pages)
                if t.strip():
                    parts.append(t)
            except Exception:
                pass
        pdf_text = "\n\n---\n\n".join(parts)[:30000]
        if files_b64 and not pdf_text.strip():
            return flash_error(
                "Couldn't read text from those PDFs - they might be scanned/photo PDFs. "
                "Try normal text PDFs, or just type your doubt :)"
            )


    messages = [{"role": "system", "content": SYSTEM_STUDENT}]
    for m in convo[-10:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": m["content"]})
    user_content = q
    if pdf_text:
        user_content = f"{q or 'Explain this PDF simply.'}\n\nThe student uploaded this PDF:\n{pdf_text}"
    messages.append({"role": "user", "content": user_content})

    answer, err = use_ai(session["uid"], messages, max_tokens=3072)
    if err:
        return flash_error(err)

    convo = convo + [
        {"role": "user", "content": q or "(uploaded a PDF)"},
        {"role": "assistant", "content": answer},
    ]
    try:
        if doubt_id:
            db.update("doubts", {"id": doubt_id}, {"messages": convo})
        else:
            title = (q or ("PDF doubt" if files_b64 else "Doubt"))[:80]
            row = db.insert("doubts", {"user_id": session["uid"], "title": title, "messages": convo})
            doubt_id = row[0]["id"]
    except Exception:
        pass
    return jsonify({"ok": True, "answer": answer, "doubt_id": doubt_id})


@app.route("/api/doubts/list")
@login_required
def doubts_list():
    rows = db.select("doubts", {"user_id": session["uid"]}, order="updated_at.desc", limit=30)
    return jsonify({"ok": True, "doubts": [{"id": r["id"], "title": r["title"]} for r in rows]})


@app.route("/api/doubts/<doubt_id>")
@login_required
def doubt_get(doubt_id):
    row = db.select_one("doubts", {"id": doubt_id, "user_id": session["uid"]})
    if not row:
        return flash_error("That conversation no longer exists.")
    return jsonify({"ok": True, "messages": row["messages"]})


# ---------------------------------------------------------------- notes
@app.route("/notes")
@login_required
def notes_page():
    rows, db_err = user_rows("notes", "created_at.desc", 100)
    return render_template("notes.html", notes=rows, db_error=db_err)


@app.route("/api/notes/list")
@login_required
def notes_list():
    rows = db.select("notes", {"user_id": session["uid"]}, order="created_at.desc", limit=100)
    return jsonify({"ok": True, "notes": [{"id": r["id"], "title": r["title"], "content": (r.get("content") or "")[:2000]} for r in rows]})


@app.route("/api/notes", methods=["POST"])
@login_required
def notes_save():
    d = request.get_json(force=True, silent=True) or {}
    title = (d.get("title") or "").strip()
    content = (d.get("content") or "").strip()
    if not title or not content:
        return flash_error("Give the note a title and some content 🙂")
    db_ready()
    db.insert("notes", {"user_id": session["uid"], "title": title, "subject": (d.get("subject") or "").strip(), "content": content})
    return jsonify({"ok": True})


@app.route("/api/notes/<note_id>/summarize", methods=["POST"])
@login_required
def notes_summarize(note_id):
    row = db.select_one("notes", {"id": note_id, "user_id": session["uid"]})
    if not row:
        return flash_error("Note not found.")
    summary, err = use_ai(
        session["uid"],
        [
            {"role": "system", "content": "You are a study summarizer."},
            {"role": "user", "content": f"Summarize these study notes into short bullet points and 3 key takeaways:\n\n{row['content'][:8000]}"},
        ],
    )
    if err:
        return flash_error(err)
    return jsonify({"ok": True, "summary": summary})


# ---------------------------------------------------------------- quizzes + flashcards
@app.route("/quiz")
@login_required
def quiz_page():
    return render_template("quiz.html")


@app.route("/api/quiz/generate", methods=["POST"])
@login_required
def quiz_generate():
    d = request.get_json(force=True, silent=True) or {}
    topic = (d.get("topic") or "").strip()
    note_id = d.get("note_id")
    if note_id:
        nr = db.select_one("notes", {"id": note_id, "user_id": session["uid"]})
        if nr and (nr.get("content") or "").strip():
            topic = (topic + "\n\nStudy source (from saved note):\n" + nr["content"][:6000]).strip()
    n = min(max(int(d.get("count") or 5), 1), 10)
    if not topic:
        return flash_error("Type a subject or topic first 🙂")
    questions, err = use_ai(
        session["uid"],
        [
            {"role": "system", "content": "You are a strict exam setter. Output ONLY JSON, no extra text."},
            {
                "role": "user",
                "content": (
                    f"Create {n} multiple-choice quiz questions on: {topic}.\n"
                    'Return JSON: {"questions":[{"q":"...","options":["a","b","c","d"],"answer_index":0}]} '
                    "Difficulty: college exam level."
                ),
            },
        ],
        json_mode=True,
        temperature=0.4,
    )
    if err:
        return flash_error(err)
    data = extract_json(questions or "")
    if not data or not data.get("questions"):
        return flash_error("The AI returned a weird quiz 😅 please try again.")
    return jsonify({"ok": True, "questions": data["questions"][:n]})


@app.route("/api/quiz/submit", methods=["POST"])
@login_required
def quiz_submit():
    d = request.get_json(force=True, silent=True) or {}
    qs = d.get("questions") or []
    picks = d.get("picks") or []
    if not qs:
        return flash_error("No quiz to submit.")
    score = 0
    details = []
    for i, q in enumerate(qs):
        correct = int(q.get("answer_index", -1))
        chosen = int(picks[i]) if i < len(picks) and picks[i] is not None else -1
        ok = chosen == correct
        score += 1 if ok else 0
        details.append(
            {
                "topic": (q.get("topic") or (d.get("topic") or "general")),
                "q": q.get("q"),
                "correct": ok,
                "chosen": chosen,
                "answer_index": correct,
            }
        )
    db.insert(
        "quiz_attempts",
        {
            "user_id": session["uid"],
            "subject": (d.get("subject") or "").strip(),
            "topic": (d.get("topic") or "").strip(),
            "score": score,
            "total": len(qs),
            "details": details,
        },
    )
    return jsonify({"ok": True, "score": score, "total": len(qs)})


@app.route("/flashcards")
@login_required
def flashcards_page():
    rows, db_err = user_rows("flashcards", "created_at.desc", 200)
    return render_template("flashcards.html", cards=rows, db_error=db_err)


@app.route("/api/flashcards", methods=["POST"])
@login_required
def flashcards_generate():
    d = request.get_json(force=True, silent=True) or {}
    topic = (d.get("topic") or "").strip()
    note_id = d.get("note_id")
    if note_id:
        nr = db.select_one("notes", {"id": note_id, "user_id": session["uid"]})
        if nr and (nr.get("content") or "").strip():
            topic = (topic + "\n\nStudy source (from saved note):\n" + nr["content"][:6000]).strip()
    n = min(max(int(d.get("count") or 8), 1), 15)
    if not topic:
        return flash_error("Type a topic first 🙂")
    out, err = use_ai(
        session["uid"],
        [
            {"role": "system", "content": "You are a flashcard maker. Output ONLY JSON."},
            {
                "role": "user",
                "content": f'Make {n} flashcards about: {topic}. Return JSON: {{"cards":[{{"question":"...","answer":"..."}}]}}',
            },
        ],
        json_mode=True,
    )
    if err:
        return flash_error(err)
    data = extract_json(out or "")
    if not data or not data.get("cards"):
        return flash_error("The AI returned weird flashcards 😅 please try again.")
    cards = data["cards"][:n]
    for c in cards:
        if c.get("question") and c.get("answer"):
            db.insert(
                "flashcards",
                {"user_id": session["uid"], "subject": topic[:60], "question": c["question"], "answer": c["answer"]},
            )
    return jsonify({"ok": True, "count": len(cards)})


# ---------------------------------------------------------------- 1) Exam Rescue
@app.route("/exam-rescue")
@login_required
def exam_rescue_page():
    plans = db.select("exam_rescue", {"user_id": session["uid"]}, order="created_at.desc", limit=10) \
        if _table_exists("exam_rescue") else []
    return render_template("exam_rescue.html", plans=plans)


def _table_exists(name):
    try:
        db.select(name, limit=1)
        return True
    except Exception:
        return False


@app.route("/api/exam-rescue", methods=["POST"])
@login_required
def exam_rescue():
    d = request.get_json(force=True, silent=True) or {}
    try:
        exam_date = parse_date(d.get("exam_date"))
    except ValueError as e:
        return flash_error(str(e))
    syllabus = (d.get("syllabus") or "").strip()
    note_id = d.get("note_id")
    if note_id:
        nr = db.select_one("notes", {"id": note_id, "user_id": session["uid"]})
        if nr and (nr.get("content") or "").strip():
            syllabus = (syllabus + "\n\nStudy source (from saved note):\n" + nr["content"][:6000]).strip()
    if not syllabus:
        return flash_error("Paste your syllabus topics first 🙂")
    days = (exam_date - date.today()).days
    if days < 0:
        return flash_error("That exam date is already over 😅 pick a future date.")
    if days > 120:
        days = 120
    plan, err = use_ai(
        session["uid"],
        [
            {"role": "system", "content": "You are an exam-crunch planner. Output ONLY JSON."},
            {
                "role": "user",
                "content": (
                    f"Exam is in {days} days (exam date {exam_date}). Syllabus:\n{syllabus[:6000]}\n"
                    f'Create a day-by-day study plan covering all topics. Return JSON: '
                    f'{{"days_left":{days},"plan":[{{"day":1,"date":"YYYY-MM-DD","focus":"topics","tasks":["..."],"hours":4}}]}}. '
                    "Include revision + buffer days at the end. Keep hours realistic (3-8)."
                ),
            },
        ],
        json_mode=True,
        temperature=0.3,
    )
    if err:
        return flash_error(err)
    data = extract_json(plan or "")
    if not data or not data.get("plan"):
        return flash_error("The AI returned a weird plan 😅 please try again.")
    try:
        db.insert("exam_rescue", {"user_id": session["uid"], "exam_date": str(exam_date), "plan": data})
    except Exception:
        pass  # table optional; plan still shown
    return jsonify({"ok": True, "plan": data})


# ---------------------------------------------------------------- 2) Quiz Battle
@app.route("/quiz-battle")
@login_required
def quiz_battle_page():
    return render_template("quiz_battle.html")


def _battle_code():
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=6))


@app.route("/api/battle/create", methods=["POST"])
@login_required
def battle_create():
    d = request.get_json(force=True, silent=True) or {}
    topic = (d.get("topic") or "").strip()
    if not topic:
        return flash_error("Type a battle topic first 🙂")
    qs, err = use_ai(
        session["uid"],
        [
            {"role": "system", "content": "You are a quiz battle setter. Output ONLY JSON."},
            {
                "role": "user",
                "content": (
                    f"Create 10 fast multiple-choice questions on: {topic}. "
                    'Return JSON: {"questions":[{"q":"...","options":["...","...","...","..."],"answer_index":0}]}'
                ),
            },
        ],
        json_mode=True,
        temperature=0.5,
    )
    if err:
        return flash_error(err)
    data = extract_json(qs or "")
    if not data or not data.get("questions"):
        return flash_error("The AI returned a weird battle 😅 please try again.")
    questions = data["questions"][:10]
    code = _battle_code()
    for _ in range(5):  # avoid rare code collisions
        if not db.select_one("battles", {"code": code}):
            break
        code = _battle_code()
    db.insert("battles", {"code": code, "host_id": session["uid"], "subject": topic[:60], "topic": topic[:120], "questions": questions})
    return jsonify({"ok": True, "code": code, "count": len(questions)})


@app.route("/battle/<code>")
@login_required
def battle_join(code):
    b = db.select_one("battles", {"code": code.upper()})
    if not b:
        return render_template("error.html", message="No battle found with that code 😅 check the link again."), 404
    return render_template("battle_play.html", battle=b, code=b["code"])


@app.route("/api/battle/<code>/join", methods=["POST"])
@login_required
def battle_player_join(code):
    b = db.select_one("battles", {"code": code.upper()})
    if not b:
        return flash_error("That battle has ended or the link is wrong.")
    d = request.get_json(force=True, silent=True) or {}
    name = (d.get("name") or "Player").strip()[:30]
    row = db.insert("battle_players", {"battle_id": b["id"], "name": name})
    return jsonify({"ok": True, "player_id": row[0]["id"], "questions": b["questions"]})


@app.route("/api/battle/<code>/score", methods=["POST"])
@login_required
def battle_score(code):
    b = db.select_one("battles", {"code": code.upper()})
    if not b:
        return flash_error("That battle has ended.")
    d = request.get_json(force=True, silent=True) or {}
    pid = d.get("player_id")
    score = int(d.get("score") or 0)
    if pid:
        db.update("battle_players", {"id": pid}, {"score": score, "finished": True})
    return jsonify({"ok": True})


@app.route("/api/battle/<code>/leaderboard")
@login_required
def battle_leaderboard(code):
    b = db.select_one("battles", {"code": code.upper()})
    if not b:
        return flash_error("That battle has ended.")
    rows = db.select("battle_players", {"battle_id": b["id"]}, order="score.desc", limit=50)
    return jsonify({"ok": True, "players": rows})


# ---------------------------------------------------------------- 3) Viva Simulator
@app.route("/viva")
@login_required
def viva_page():
    return render_template("viva.html")


@app.route("/api/viva/start", methods=["POST"])
@login_required
def viva_start():
    d = request.get_json(force=True, silent=True) or {}
    subject = (d.get("subject") or "").strip()
    topic = (d.get("topic") or "").strip()
    note_id = d.get("note_id")
    if note_id:
        nr = db.select_one("notes", {"id": note_id, "user_id": session["uid"]})
        if nr and (nr.get("content") or "").strip():
            topic = (topic + " | Study source: " + nr["content"][:1500]).strip()
    if not subject:
        return flash_error("Which subject is the viva on? 🙂")
    first, err = use_ai(
        session["uid"],
        [
            {
                "role": "system",
                "content": (
                    "You are a strict external examiner conducting a university viva voce. "
                    "Ask one question at a time. Probe deeper when answers are shallow. "
                    "Be professional and demanding but never insulting. Max 2-3 sentences per turn."
                ),
            },
            {
                "role": "user",
                "content": f"Start a viva. Subject: {subject}. Topic focus: {topic or 'whole subject'}. Ask your first question.",
            },
        ],
        temperature=0.6,
    )
    if err:
        return flash_error(err)
    row = db.insert("viva_sessions", {"user_id": session["uid"], "subject": subject[:60], "topic": topic[:120], "messages": [
        {"role": "assistant", "content": first}
    ]})
    return jsonify({"ok": True, "session_id": row[0]["id"], "question": first})


@app.route("/api/viva/<session_id>/answer", methods=["POST"])
@login_required
def viva_answer(session_id):
    row = db.select_one("viva_sessions", {"id": session_id, "user_id": session["uid"]})
    if not row:
        return flash_error("That viva session is gone.")
    if row.get("done"):
        return flash_error("This viva is already finished. Start a new one!")
    d = request.get_json(force=True, silent=True) or {}
    ans = (d.get("answer") or "").strip()
    if not ans:
        return flash_error("Say something — the examiner is waiting 😄")
    msgs = row["messages"]
    msgs.append({"role": "user", "content": ans})
    question_count = sum(1 for m in msgs if m["role"] == "assistant")
    finish = d.get("finish") or question_count >= 8

    if finish:
        return viva_finish_flow(session_id, msgs)

    reply, err = use_ai(
        session["uid"],
        [
            {
                "role": "system",
                "content": (
                    "You are a strict external examiner in a viva voce. Ask one question at a time; "
                    "if the student's answer is weak or vague, press with a sharp follow-up. "
                    "Max 2-3 sentences. After 8 questions, say 'END_VIVA' and nothing else."
                ),
            }
        ] + [m for m in msgs if m.get("role") in ("user", "assistant")][-12:],
        temperature=0.6,
    )
    if err:
        return flash_error(err)
    if "END_VIVA" in (reply or ""):
        return viva_finish_flow(session_id, msgs)
    msgs.append({"role": "assistant", "content": reply})
    db.update("viva_sessions", {"id": session_id}, {"messages": msgs})
    return jsonify({"ok": True, "question": reply})


def viva_finish_flow(session_id, msgs):
    reply, err = use_ai(
        session["uid"],
        [
            {
                "role": "system",
                "content": "Examiner scores the viva. Output ONLY JSON: "
                           '{"score": <0-100>, "feedback": "honest feedback paragraph"}',
            },
            {"role": "user", "content": json.dumps([m["content"] for m in msgs])[:8000]},
        ],
        json_mode=True,
    )
    if err:
        return flash_error(err)
    data = extract_json(reply or "") or {"score": 50, "feedback": "Viva ended."}
    db.update(
        "viva_sessions", {"id": session_id},
        {"messages": msgs, "score": int(data.get("score", 50)), "feedback": data.get("feedback", ""), "done": True},
    )
    return jsonify({"ok": True, "done": True, "score": int(data.get("score", 50)), "feedback": data.get("feedback", "")})


# ---------------------------------------------------------------- 4) Weak Topic Map
@app.route("/weak-topics")
@login_required
def weak_topics_page():
    rows, db_err = user_rows("quiz_attempts", "created_at.desc", 100)
    stats = {}
    for r in rows:
        details = r.get("details") or {}
        if isinstance(details, str):
            try:
                details = json.loads(details)
            except Exception:
                details = []
        for q in details if isinstance(details, list) else []:
            topic = (q.get("topic") or "general").strip() or "general"
            s = stats.setdefault(topic, {"right": 0, "wrong": 0})
            if q.get("correct"):
                s["right"] += 1
            else:
                s["wrong"] += 1
    topics = []
    for topic, s in stats.items():
        total = s["right"] + s["wrong"]
        pct = s["right"] / total if total else 0
        if pct >= 0.75:
            color = "green"
        elif pct >= 0.4:
            color = "yellow"
        else:
            color = "red"
        topics.append({"topic": topic, "right": s["right"], "wrong": s["wrong"], "pct": round(pct * 100), "color": color})
    topics.sort(key=lambda t: t["pct"])
    return render_template("weak_topics.html", topics=topics, db_error=db_err)


# ---------------------------------------------------------------- 5) Flowchart maker
@app.route("/flowchart")
@login_required
def flowchart_page():
    return render_template("flowchart.html")


@app.route("/api/flowchart", methods=["POST"])
@login_required
def flowchart_make():
    d = request.get_json(force=True, silent=True) or {}
    desc = (d.get("description") or "").strip()
    if not desc:
        return flash_error("Describe your process first 🙂")
    out, err = use_ai(
        session["uid"],
        [
            {"role": "system", "content": "You convert text to Mermaid flowchart syntax. Output ONLY mermaid code in a code block, nothing else."},
            {
                "role": "user",
                "content": (
                    f"Convert this into a clean Mermaid `flowchart TD` diagram:\n{desc[:3000]}\n"
                    "Rules: start with `flowchart TD`, short node labels, use A/B/C ids, no markdown formatting besides the code block."
                ),
            },
        ],
        temperature=0.2,
    )
    if err:
        return flash_error(err)
    m = re.search(r"```(?:mermaid)?\s*(flowchart[\s\S]*?)```", out or "")
    code = (m.group(1) if m else out or "").strip()
    code = re.sub(r"^```mermaid|^```|```$", "", code, flags=re.M).strip()
    if not code.startswith("flowchart") and not code.startswith("graph"):
        code = "flowchart TD\n" + code
    return jsonify({"ok": True, "mermaid": code})


# ---------------------------------------------------------------- 6) Code Builder
@app.route("/code-builder")
@login_required
def code_builder_page():
    return render_template("code_builder.html")


@app.route("/api/code-builder", methods=["POST"])
@login_required
def code_builder():
    d = request.get_json(force=True, silent=True) or {}
    desc = (d.get("description") or "").strip()
    if not desc:
        return flash_error("Describe your project first 🙂")
    out, err = use_ai(
        session["uid"],
        [
            {"role": "system", "content": "You are a senior dev who outputs ONLY JSON."},
            {
                "role": "user",
                "content": (
                    f"Build this student project: {desc[:3000]}\n"
                    'Return JSON: {"name":"project-name","files":[{"path":"README.md","content":"..."},...]}. '
                    "Include a README.md with setup instructions, and every source file needed. "
                    "Keep it beginner-friendly and runnable. Max 8 files."
                ),
            },
        ],
        json_mode=True,
        max_tokens=3000,
    )
    if err:
        return flash_error(err)
    data = extract_json(out or "")
    if not data or not data.get("files"):
        return flash_error("The AI returned weird files 😅 please try again.")
    name = re.sub(r"[^a-z0-9-]", "-", (data.get("name") or "project").lower())[:40] or "project"
    files = [{"path": re.sub(r"^[./]+", "", f.get("path", "file.txt"))[:80], "content": f.get("content", "")} for f in data["files"][:8]]
    if not any(f["path"].lower() == "readme.md" for f in files):
        files.append({"path": "README.md", "content": f"# {name}\n\nGenerated by BunkProof Code Builder.\n\nProject: {desc[:500]}"})
    return jsonify({"ok": True, "name": name, "files": files})


@app.route("/api/code-builder/download", methods=["POST"])
@login_required
def code_builder_download():
    d = request.get_json(force=True, silent=True) or {}
    name = re.sub(r"[^a-z0-9-]", "-", (d.get("name") or "project").lower())[:40] or "project"
    files = d.get("files") or []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            path = re.sub(r"^[./]+", "", f.get("path", "file.txt"))[:80]
            z.writestr(f"{name}/{path}", f.get("content", ""))
    buf.seek(0)
    return Response(
        buf.getvalue(),
        mimetype="application/zip",
        headers={"Content-Disposition": f"attachment; filename={name}.zip"},
    )


# ---------------------------------------------------------------- 7) Can I bunk?
@app.route("/bunk")
@login_required
def bunk_page():
    return render_template("bunk.html")


@app.route("/api/bunk", methods=["POST"])
@login_required
def bunk_calc():
    d = request.get_json(force=True, silent=True) or {}
    try:
        attended = int(d.get("attended", 0))
        held = int(d.get("held", 0))
        needed = int(d.get("needed", 75))
    except Exception:
        return flash_error("Enter whole numbers only 🙂")
    if held < 0 or attended < 0:
        return flash_error("Attendance can't be negative 🙂")
    if attended > held:
        return flash_error("Attended classes can't be more than classes held 🙂")
    needed = min(max(needed, 1), 100)
    pct = attended / held * 100 if held else 0
    if pct >= needed:
        # how many can they skip before dropping below needed?
        can_skip = (attended * 100 - needed * held) // needed if needed else 0
        return jsonify(
            {
                "ok": True,
                "verdict": "yes",
                "pct": round(pct, 1),
                "can_skip": int(can_skip),
                "message": f"✅ Bunk away! You're at {pct:.1f}% and can skip {int(can_skip)} more class(es) before dropping below {needed}%.",
            }
        )
    must_attend = 0
    # min x so that (attended + x) / (held + x) >= needed/100
    if attended * 100 >= needed * held:
        must_attend = 0
    else:
        must_attend = -(-(needed * held - 100 * attended) // (100 - needed)) if needed < 100 else 0
    return jsonify(
        {
            "ok": True,
            "verdict": "no",
            "pct": round(pct, 1),
            "must_attend": int(must_attend),
            "message": f"❌ No bunking. You're at {pct:.1f}% and need to attend the next {int(must_attend)} class(es) straight to get back to {needed}%.",
        }
    )


# ---------------------------------------------------------------- 8) Pomodoro + deadlines
@app.route("/focus")
@login_required
def focus_page():
    rows, db_err = user_rows("deadlines", "due_date.asc", 100)
    return render_template("focus.html", deadlines=rows, today=str(date.today()), db_error=db_err)


@app.route("/api/deadlines", methods=["POST"])
@login_required
def deadline_add():
    d = request.get_json(force=True, silent=True) or {}
    title = (d.get("title") or "").strip()
    if not title:
        return flash_error("What's the assignment called? 🙂")
    try:
        due = parse_date(d.get("due_date"))
    except ValueError as e:
        return flash_error(str(e))
    db.insert("deadlines", {"user_id": session["uid"], "title": title[:120], "due_date": str(due)})
    return jsonify({"ok": True})


@app.route("/api/deadlines/<deadline_id>/done", methods=["POST"])
@login_required
def deadline_done(deadline_id):
    db.update("deadlines", {"id": deadline_id, "user_id": session["uid"]}, {"done": True})
    return jsonify({"ok": True})


# ---------------------------------------------------------------- dashboard stats
@app.route("/api/dashboard-stats")
@login_required
def dashboard_stats():
    exam_days = None
    try:
        rows = db.select("exam_rescue", {"user_id": session["uid"]}, order="created_at.desc", limit=10)
        for r in rows:
            try:
                ed = r.get("exam_date") or (r.get("plan") or {}).get("exam_date")
                if ed:
                    d = (datetime.strptime(str(ed), "%Y-%m-%d").date() - date.today()).days
                    if d >= 0 and (exam_days is None or d < exam_days):
                        exam_days = d
            except Exception:
                pass
    except Exception:
        pass
    weak_count = 0
    try:
        rows = db.select("quiz_attempts", {"user_id": session["uid"]}, order="created_at.desc", limit=100)
        stats = {}
        for r in rows:
            details = r.get("details") or []
            if isinstance(details, str):
                try:
                    details = json.loads(details)
                except Exception:
                    details = []
            for q in details if isinstance(details, list) else []:
                topic = (q.get("topic") or "general").strip() or "general"
                s = stats.setdefault(topic, {"right": 0, "wrong": 0})
                if q.get("correct"):
                    s["right"] += 1
                else:
                    s["wrong"] += 1
        for topic, s in stats.items():
            total = s["right"] + s["wrong"]
            pct = (s["right"] / total) if total else 0
            if pct < 0.4:
                weak_count += 1
    except Exception:
        pass
    return jsonify({"ok": True, "exam_days": exam_days, "weak_count": weak_count})


# ---------------------------------------------------------------- health + errors
@app.route("/health")
def health():
    return jsonify({
        "ok": True,
        "db": db.ready(),
        "ai": bool(GROQ_KEY),
        "db_error": db.check() if db.ready() else "SUPABASE_URL or SUPABASE_KEY missing",
    })


@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Not found."}), 404
    return render_template("error.html", message="That page doesn't exist 😅"), 404


@app.errorhandler(500)
def server_error(e):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Something broke on our side. Please try again."}), 500
    return render_template("error.html", message="Something broke on our side 😅 please refresh."), 500


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))