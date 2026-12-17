"""Flowchart maker: text description to a downloadable Mermaid diagram."""
import io
import re

from flask import Blueprint, current_app, g, jsonify, send_file

from ..ai_service import AIValidationError
from ..auth import login_required
from ..errors import ApiError
from ..utils import json_body, slugify, text_field

flowcharts_bp = Blueprint("flowcharts", __name__)

FLOWCHART_SYSTEM = (
    "You turn process descriptions into clean Mermaid flowcharts. Return ONLY valid JSON, with no markdown or extra text."
)
OTHER_DIAGRAM_RE = re.compile(
    r"^(sequenceDiagram|classDiagram|stateDiagram(?:-v2)?|erDiagram|gantt|pie|mindmap|journey|gitGraph|requirementDiagram|C4Context)\b",
    re.I,
)
FLOWCHART_RE = re.compile(r"^(flowchart|graph)(\s+(TD|TB|LR|RL|BT))?\b", re.I)


def _clean_mermaid(raw: str) -> str:
    code = (raw or "").strip()
    code = re.sub(r"^```(?:mermaid)?\s*", "", code, flags=re.I)
    code = re.sub(r"\s*```$", "", code)
    code = code.strip()
    if code.lower().startswith("mermaid\n"):
        code = code.split("\n", 1)[1].strip()
    first_line = code.splitlines()[0].strip() if code else ""
    if OTHER_DIAGRAM_RE.match(first_line):
        raise ValueError("not a flowchart")
    if not FLOWCHART_RE.match(first_line):
        code = "flowchart TD\n" + code
    if len(code) > 7000:
        raise AIValidationError("That flowchart is too big. Describe a smaller process and try again.")
    lowered = code.lower()
    if "<script" in lowered or "javascript:" in lowered or re.search(r"^\s*click\s+", lowered, re.M):
        raise ValueError("unsafe mermaid directive")
    return code


@flowcharts_bp.get("/api/flowcharts")
@login_required
def list_flowcharts():
    rows = current_app.extensions["store"].list_flowcharts(g.user["id"])
    return jsonify(flowcharts=rows)


@flowcharts_bp.post("/api/flowcharts/generate")
@login_required
def generate_flowchart():
    store = current_app.extensions["store"]
    service = current_app.extensions["ai_service"]
    prompt_text = text_field(json_body(), "prompt", "Process description", 5, 2000)

    def validate(payload: dict) -> tuple[str, str]:
        raw_code = payload.get("mermaid")
        if not isinstance(raw_code, str) or not raw_code.strip():
            raise ValueError("missing mermaid code")
        code = _clean_mermaid(raw_code)
        title = payload.get("title")
        if not isinstance(title, str) or not title.strip():
            title = prompt_text[:60]
        title = title.strip()[:80]
        return title, code

    messages = [
        {"role": "system", "content": FLOWCHART_SYSTEM},
        {
            "role": "user",
            "content": (
                "Turn this process into a Mermaid flowchart:\n"
                f"{prompt_text}\n\n"
                "Return JSON in this exact shape:\n"
                '{"title":"short title","mermaid":"flowchart TD\\n  A[Start] --> B{Decision?}\\n  B -->|Yes| C[Do this]\\n  B -->|No| D[Do that]"}\n'
                "Rules: use flowchart TD (top-down). Keep labels short enough to fit in a box. "
                "Use letters and numbers for node IDs. Put labels with spaces or punctuation inside double quotes, like A[\"Check the file\"]. "
                "Use decision nodes with Yes/No labels when there is a branch. Use at most 20 nodes. "
                "Do not use HTML, click directives, links, or markdown fences. Output valid Mermaid syntax only inside the JSON string."
            ),
        },
    ]
    title, code = service.generate_json(
        g.user["id"], messages, validate, max_tokens=1800, temperature=0.25
    )
    saved = store.create_flowchart(g.user["id"], title, prompt_text, code)
    return jsonify(flowchart=saved, ai=service.usage(g.user["id"])), 201


@flowcharts_bp.delete("/api/flowcharts/<chart_id>")
@login_required
def delete_flowchart(chart_id: str):
    removed = current_app.extensions["store"].delete_flowchart(g.user["id"], chart_id)
    if not removed:
        raise ApiError("That flowchart was not found. It may have been deleted.", 404, "not_found")
    return jsonify(ok=True)


@flowcharts_bp.get("/api/flowcharts/<chart_id>/download")
@login_required
def download_flowchart(chart_id: str):
    chart = current_app.extensions["store"].get_flowchart(g.user["id"], chart_id)
    if not chart:
        raise ApiError("That flowchart was not found. It may have been deleted.", 404, "not_found")
    data = io.BytesIO((chart["mermaid"].rstrip() + "\n").encode("utf-8"))
    return send_file(
        data,
        mimetype="text/plain; charset=utf-8",
        as_attachment=True,
        download_name=f"{slugify(chart['title'], 'flowchart')}.mmd",
    )
