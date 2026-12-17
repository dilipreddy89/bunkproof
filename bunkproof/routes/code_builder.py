"""Code Builder: a project description becomes a set of files and a downloadable zip."""
import io
import re
import zipfile

from flask import Blueprint, current_app, g, jsonify, send_file

from ..ai_service import AIValidationError
from ..auth import login_required
from ..errors import ApiError
from ..utils import json_body, slugify, text_field

code_builder_bp = Blueprint("code_builder", __name__)

CODE_SYSTEM = (
    "You are a senior developer who creates small, complete starter projects for students. "
    "Every file must be complete and runnable. Return ONLY valid JSON, with no markdown or extra text."
)
MAX_FILES = 20
MAX_FILE_CHARS = 60000
MAX_TOTAL_CHARS = 320000


def _clean_path(raw) -> str:
    if not isinstance(raw, str):
        raise ValueError("file path must be text")
    path = raw.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    if not path or path.startswith("/") or re.match(r"^[A-Za-z]:", path):
        raise ValueError("unsafe file path")
    parts = [part for part in path.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError("unsafe file path")
    cleaned = "/".join(parts)
    if len(cleaned) > 160 or any(ord(ch) < 32 for ch in cleaned):
        raise ValueError("bad file path")
    return cleaned


def _fallback_readme(title: str, summary: str, description: str, files: list[dict]) -> str:
    lines = [f"# {title}", ""]
    intro = summary.strip() or description.strip()
    lines += [intro, "", "## Files", ""]
    for item in files:
        lines.append(f"- `{item['path']}`")
    lines += [
        "",
        "## How to run",
        "",
        "Open the main file listed above and follow the comments at the top. Add your own configuration values in a local `.env` file, never in the code.",
        "",
        "## Notes",
        "",
        "This starter project was generated with BunkProof. Read every file before you submit or deploy it.",
        "",
    ]
    return "\n".join(lines)


@code_builder_bp.get("/api/code-projects")
@login_required
def list_code_projects():
    rows = current_app.extensions["store"].list_code_projects(g.user["id"])
    return jsonify(projects=rows)


@code_builder_bp.post("/api/code-projects/generate")
@login_required
def generate_code_project():
    store = current_app.extensions["store"]
    service = current_app.extensions["ai_service"]
    description = text_field(json_body(), "description", "Project description", 10, 3000)

    def validate(payload: dict) -> tuple[str, str, list[dict]]:
        raw_files = payload.get("files")
        if not isinstance(raw_files, list) or not raw_files:
            raise ValueError("project has no files")
        if len(raw_files) > MAX_FILES:
            raise AIValidationError(
                "That project was too big for one response. Describe a smaller project and try again."
            )
        files = []
        seen = set()
        total_chars = 0
        for item in raw_files:
            if not isinstance(item, dict):
                raise ValueError("file is not an object")
            path = _clean_path(item.get("path"))
            content = item.get("content")
            if not isinstance(content, str):
                raise ValueError("file content must be text")
            if len(content) > MAX_FILE_CHARS:
                raise AIValidationError(
                    "One generated file was too long. Describe a smaller project and try again."
                )
            total_chars += len(content)
            if total_chars > MAX_TOTAL_CHARS:
                raise AIValidationError(
                    "That project was too big for one response. Describe a smaller project and try again."
                )
            key = path.lower()
            if key in seen:
                raise ValueError("duplicate file path")
            seen.add(key)
            files.append({"path": path, "content": content})
        title = payload.get("title")
        if not isinstance(title, str) or not title.strip():
            title = description[:60]
        title = title.strip()[:80]
        summary = payload.get("summary") or ""
        if not isinstance(summary, str):
            summary = ""
        summary = summary.strip()[:500]
        if "readme.md" not in seen:
            files.insert(0, {"path": "README.md", "content": _fallback_readme(title, summary, description, files)})
        else:
            files.sort(key=lambda item: (item["path"].lower() != "readme.md", item["path"].lower()))
            if next(item for item in files if item["path"].lower() == "readme.md")["path"] != "README.md":
                for item in files:
                    if item["path"].lower() == "readme.md":
                        item["path"] = "README.md"
                        break
        return title, summary, files

    messages = [
        {"role": "system", "content": CODE_SYSTEM},
        {
            "role": "user",
            "content": (
                "Build a small complete starter project for this request:\n"
                f"{description}\n\n"
                "Return JSON in this exact shape:\n"
                '{"title":"Project name","summary":"one short sentence","files":[{"path":"README.md","content":"..."},{"path":"main.py","content":"..."}]}\n'
                "Rules:\n"
                "- Use 3 to 10 files. Keep every file short and complete; aim for under 2500 characters per file.\n"
                "- Always include README.md with: what the project does, setup steps, how to run it, and an example.\n"
                "- Use relative paths with forward slashes only, for example src/main.py. Never use .. or a leading slash.\n"
                "- Write real working code, not pseudocode. Do not leave TODO placeholders.\n"
                "- Read secrets and API keys from environment variables. Never put keys in code.\n"
                "- Pick simple, free, common libraries. Include a requirements.txt or package.json when the project needs dependencies.\n"
                "- Keep the whole JSON response compact so it fits in one reply."
            ),
        },
    ]
    model = getattr(service.client, "code_model", None)
    title, summary, files = service.generate_json(
        g.user["id"],
        messages,
        validate,
        max_tokens=6000,
        temperature=0.25,
        model=model,
    )
    saved = store.create_code_project(g.user["id"], title, summary or description, files)
    return jsonify(project=saved, ai=service.usage(g.user["id"])), 201


@code_builder_bp.delete("/api/code-projects/<project_id>")
@login_required
def delete_code_project(project_id: str):
    removed = current_app.extensions["store"].delete_code_project(g.user["id"], project_id)
    if not removed:
        raise ApiError("That project was not found. It may have been deleted.", 404, "not_found")
    return jsonify(ok=True)


@code_builder_bp.get("/api/code-projects/<project_id>/download")
@login_required
def download_code_project(project_id: str):
    project = current_app.extensions["store"].get_code_project(g.user["id"], project_id)
    if not project:
        raise ApiError("That project was not found. It may have been deleted.", 404, "not_found")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in project["files"]:
            archive.writestr(item["path"], item["content"].encode("utf-8"))
    buffer.seek(0)
    return send_file(
        buffer,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"{slugify(project['title'], 'project')}.zip",
    )
