"""PDF text extraction, notes, and multi-turn doubt chat."""
import io
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request
from pypdf import PdfReader
from werkzeug.utils import secure_filename

from ..ai_service import AIFailed
from ..auth import login_required
from ..errors import ApiError
from ..utils import json_body, text_field

notes_bp = Blueprint("notes", __name__)

MAX_PDF_BYTES = 10 * 1024 * 1024
MAX_PDF_TEXT = 15000
PDF_EXCERPT_CHARS = 6000

DOUBT_SYSTEM = (
    "You are BunkProof's patient study tutor for students. Explain clearly in simple steps. "
    "Use short paragraphs, small examples, and bold key terms. Ask a quick check question only when useful. "
    "If PDF context is provided, base your answer on it and say when the PDF does not contain the answer. "
    "Keep answers focused and under 350 words unless the student asks for more detail."
)


def _clean_messages(messages: list[dict]) -> list[dict]:
    """Hide stored PDF excerpts from API responses; the frontend only shows the question."""
    cleaned = []
    for message in messages:
        item = {key: value for key, value in message.items() if key != "pdf_excerpt"}
        cleaned.append(item)
    return cleaned


def _clean_session(row: dict) -> dict:
    return {**row, "messages": _clean_messages(row.get("messages", []))}


def _extract_pdf(upload) -> dict:
    raw_name = upload.filename or "document.pdf"
    filename = secure_filename(raw_name) or "document.pdf"
    if Path(filename).suffix.lower() != ".pdf":
        raise ApiError("Please upload a PDF file that ends with .pdf.", 400, "bad_file")
    data = upload.read(MAX_PDF_BYTES + 1)
    if not data:
        raise ApiError("The PDF file is empty. Please choose another file.", 400, "bad_file")
    if len(data) > MAX_PDF_BYTES:
        raise ApiError("That PDF is too large. Upload a PDF under 10 MB.", 413, "too_large")
    if b"%PDF-" not in data[:2048]:
        raise ApiError("This file is not a valid PDF. Export it again and upload the .pdf file.", 422, "pdf_unreadable")

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                unlocked = reader.decrypt("")
            except Exception as exc:
                raise ApiError(
                    "This PDF is password-protected. Remove the password, save it again, and upload it.",
                    422,
                    "pdf_locked",
                ) from exc
            if not unlocked:
                raise ApiError(
                    "This PDF is password-protected. Remove the password, save it again, and upload it.",
                    422,
                    "pdf_locked",
                )
        pages = len(reader.pages)
        if pages == 0:
            raise ApiError("This PDF has no pages. Choose another file.", 422, "pdf_unreadable")
        pieces = []
        for page in reader.pages:
            try:
                text = page.extract_text() or ""
            except Exception:
                text = ""
            if text.strip():
                pieces.append(text.strip())
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(
            "We could not read this PDF. It may be damaged. Export it again and upload the new file.",
            422,
            "pdf_unreadable",
        ) from exc

    text = "\n\n".join(pieces).strip()
    if not text:
        raise ApiError(
            "This PDF has no selectable text. Scanned PDFs need OCR, which BunkProof does not support.",
            422,
            "pdf_no_text",
        )
    truncated = len(text) > MAX_PDF_TEXT
    if truncated:
        text = text[:MAX_PDF_TEXT].rsplit(" ", 1)[0] + "\n...[PDF text shortened]"
    return {
        "filename": filename,
        "text": text,
        "pages": pages,
        "chars": len(text),
        "truncated": truncated,
    }


@notes_bp.post("/api/files/extract")
@login_required
def extract_pdf_file():
    upload = request.files.get("file")
    if upload is None:
        raise ApiError("Choose a PDF file to upload.", 400, "bad_file")
    return jsonify(_extract_pdf(upload))


# ----------------------------- Notes -----------------------------


def _derive_title(content: str, title) -> str:
    if isinstance(title, str) and title.strip():
        title = title.strip()
        if len(title) > 100:
            raise ApiError("Title is too long. Keep it under 100 characters.", 400, "validation")
        return title
    first_line = next((line.strip() for line in content.splitlines() if line.strip()), "Untitled note")
    return (first_line[:60] + ("..." if len(first_line) > 60 else "")) or "Untitled note"


def _note_fields(data: dict) -> tuple[str, str]:
    content = text_field(data, "content", "Note content", 1, 20000)
    title = _derive_title(content, data.get("title"))
    return title, content


@notes_bp.get("/api/notes")
@login_required
def list_notes():
    from flask import g

    rows = current_app.extensions["store"].list_notes(g.user["id"])
    return jsonify(notes=rows)


@notes_bp.post("/api/notes")
@login_required
def create_note():
    from flask import g

    title, content = _note_fields(json_body())
    note = current_app.extensions["store"].create_note(g.user["id"], title, content)
    return jsonify(note=note), 201


@notes_bp.patch("/api/notes/<note_id>")
@login_required
def update_note(note_id: str):
    from flask import g

    title, content = _note_fields(json_body())
    note = current_app.extensions["store"].update_note(g.user["id"], note_id, title, content)
    if not note:
        raise ApiError("That note was not found. It may have been deleted.", 404, "not_found")
    return jsonify(note=note)


@notes_bp.delete("/api/notes/<note_id>")
@login_required
def delete_note(note_id: str):
    from flask import g

    removed = current_app.extensions["store"].delete_note(g.user["id"], note_id)
    if not removed:
        raise ApiError("That note was not found. It may have been deleted.", 404, "not_found")
    return jsonify(ok=True)


# ----------------------------- Doubts -----------------------------


@notes_bp.get("/api/doubts")
@login_required
def list_doubts():
    from flask import g

    rows = current_app.extensions["store"].list_doubt_sessions(g.user["id"])
    return jsonify(sessions=[_clean_session(row) for row in rows])


@notes_bp.post("/api/doubts/chat")
@login_required
def doubt_chat():
    from flask import g

    data = json_body()
    message = text_field(data, "message", "Question", 1, 2000)
    session_id = data.get("session_id") or None
    if session_id is not None and not isinstance(session_id, str):
        raise ApiError("That doubt conversation is not valid. Start a new doubt.", 400, "validation")

    pdf_name = ""
    pdf_text = ""
    pdf = data.get("pdf_context")
    if pdf is not None:
        if not isinstance(pdf, dict):
            raise ApiError("The PDF attachment is not valid. Upload the PDF again.", 400, "validation")
        raw_text = pdf.get("text", "")
        raw_name = pdf.get("name", "PDF")
        if not isinstance(raw_text, str) or not isinstance(raw_name, str):
            raise ApiError("The PDF attachment is not valid. Upload the PDF again.", 400, "validation")
        pdf_text = raw_text.strip()[:PDF_EXCERPT_CHARS]
        pdf_name = Path(raw_name).name[:120] or "PDF"

    store = current_app.extensions["store"]
    service = current_app.extensions["ai_service"]
    existing = None
    if session_id:
        existing = store.get_doubt_session(g.user["id"], session_id)
        if not existing:
            raise ApiError("That doubt conversation was not found. Start a new doubt.", 404, "not_found")

    history = existing.get("messages", []) if existing else []
    ai_messages = [{"role": "system", "content": DOUBT_SYSTEM}]
    for item in history[-16:]:
        content = str(item.get("content", ""))
        if item.get("role") == "user" and item.get("pdf_excerpt"):
            content = (
                f"PDF context from {item.get('pdf_name', 'uploaded PDF')}:\n"
                f"{item['pdf_excerpt']}\n\nStudent question: {content}"
            )
        role = "assistant" if item.get("role") == "assistant" else "user"
        ai_messages.append({"role": role, "content": content})

    current_content = message
    if pdf_text:
        current_content = (
            f"PDF context from {pdf_name or 'uploaded PDF'}:\n{pdf_text}\n\nStudent question: {message}"
        )
    ai_messages.append({"role": "user", "content": current_content})

    reply = service.generate_text(g.user["id"], ai_messages, max_tokens=1400, temperature=0.4).strip()
    if not reply:
        raise AIFailed()

    user_message = {"role": "user", "content": message}
    if pdf_text:
        user_message["pdf_name"] = pdf_name
        user_message["pdf_excerpt"] = pdf_text
    updated_messages = list(history) + [user_message, {"role": "assistant", "content": reply}]
    if existing:
        saved = store.update_doubt_session(g.user["id"], session_id, updated_messages)
    else:
        title = message[:60] + ("..." if len(message) > 60 else "")
        saved = store.create_doubt_session(g.user["id"], title, updated_messages)

    return jsonify(
        session_id=saved["id"],
        title=saved["title"],
        messages=_clean_messages(saved["messages"]),
        reply=reply,
        ai=service.usage(g.user["id"]),
    )


@notes_bp.patch("/api/doubts/<session_id>")
@login_required
def rename_doubt(session_id: str):
    from flask import g

    data = json_body()
    title = text_field(data, "title", "Chat title", 1, 80)
    store = current_app.extensions["store"]
    existing = store.get_doubt_session(g.user["id"], session_id)
    if not existing:
        raise ApiError("That doubt conversation was not found. Start a new doubt.", 404, "not_found")
    saved = store.update_doubt_session(
        g.user["id"], session_id, existing.get("messages", []), title=title
    )
    if not saved:
        raise ApiError("That doubt conversation was not found. Start a new doubt.", 404, "not_found")
    return jsonify(session=_clean_session(saved))


@notes_bp.delete("/api/doubts/<session_id>")
@login_required
def delete_doubt(session_id: str):
    from flask import g

    removed = current_app.extensions["store"].delete_doubt_session(g.user["id"], session_id)
    if not removed:
        raise ApiError("That doubt conversation was not found. It may have been deleted.", 404, "not_found")
    return jsonify(ok=True)
