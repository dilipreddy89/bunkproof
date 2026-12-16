"""End-to-end test for BunkProof — runs every feature with a fake DB and fake AI.
No real keys needed. Run: python3 test_app.py  (from the bunkproof/ dir)
"""
import base64
import io
import json
import os
import sys
import zipfile

os.environ.setdefault("SESSION_SECRET", "test-secret")
os.environ.setdefault("DAILY_AI_LIMIT", "3")  # small so we can test the limit fast

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app as appmod
from flask import Flask

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✅ {name}")
    else:
        FAIL += 1
        print(f"  ❌ {name} {extra}")


# ------------------------------------------------ fake DB (mimics PostgREST helper)
class FakeDB:
    def __init__(self):
        self.tables = {}
    def ready(self):
        return True
    def _t(self, name):
        return self.tables.setdefault(name, [])
    def select(self, table, filters=None, order=None, limit=None):
        rows = [r for r in self._t(table) if all(r.get(k) == v for k, v in (filters or {}).items())]
        if order:
            col, direction = order.rsplit(".", 1)
            rows = sorted(rows, key=lambda r: str(r.get(col, "")), reverse=(direction == "desc"))
        return rows[:limit] if limit else rows
    def select_one(self, table, filters):
        rows = self.select(table, filters, limit=1)
        return rows[0] if rows else None
    def insert(self, table, data):
        row = dict(data)
        row["id"] = f"{table}-{len(self._t(table)) + 1}"
        self._t(table).append(row)
        return [row]
    def update(self, table, filters, data):
        n = 0
        for r in self._t(table):
            if all(r.get(k) == v for k, v in filters.items()):
                r.update(data); n += 1
        return [r for r in self._t(table) if True][:n]

fdb = FakeDB()
appmod.db = fdb


def reset_ai():
    """Fresh daily quota before each AI-heavy test section."""
    fdb.tables["ai_usage"] = [{"user_id": fdb.tables["users"][0]["id"], "day": appmod._today(), "count": 0}]


# ------------------------------------------------ fake AI (only the raw Groq call; rate limiting stays real)
CALLS = {"n": 0}
def fake_groq(messages, json_mode=False, temperature=0.5, max_tokens=1024):
    CALLS["n"] += 1
    user_text = messages[-1]["content"]
    sys_text = messages[0]["content"] if messages else ""
    if "score" in sys_text.lower() and json_mode:
        payload = {"score": 72, "feedback": "Decent answers, revise trees."}
    elif "quiz" in user_text.lower() or "multiple-choice" in user_text.lower():
        payload = {"questions": [
            {"q": f"Q{i+1}: what is 2+{i}?", "options": [f"{i}", f"{i+1}", f"{i+2}", f"{i+3}"], "answer_index": i % 4}
            for i in range(10)
        ]}
    elif "flashcard" in user_text.lower():
        payload = {"cards": [{"question": f"Q{i}", "answer": f"A{i}"} for i in range(8)]}
    elif "study plan" in user_text.lower():
        payload = {"days_left": 5, "plan": [{"day": 1, "date": "2026-12-17", "focus": "Unit 1", "tasks": ["read", "notes"], "hours": 4}]}
    elif "flowchart" in user_text.lower() or "Mermaid" in user_text:
        return "```mermaid\nflowchart TD\n  A[Start] --> B{Yes?}\n  B -->|yes| C[Done]\n```"
    elif "Build this student project" in user_text:
        payload = {"name": "todo-app", "files": [
            {"path": "README.md", "content": "# todo app"},
            {"path": "main.py", "content": "print('todo')"},
        ]}
    elif "examiner" in str(messages[0]).lower():
        return "Why is a balanced tree better for search? Be specific."
    else:
        return "Here is a clear explanation with an example."
    return json.dumps(payload)

appmod._groq_call = fake_groq


# ------------------------------------------------ helpers
def make_pdf_bytes(text="Hello this is a real PDF with study notes about photosynthesis."):
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(width=612, height=792)  # we'll write text via blank + metadata trick
    # simpler: use a page with actual text via a tiny content stream
    return make_text_pdf(text)

def make_text_pdf(text):
    from pypdf import PdfWriter
    # Build minimal PDF manually with a text-drawing content stream
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
    objs = []
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>")
    objs.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return out.getvalue()


# ------------------------------------------------ run tests
client = appmod.app.test_client()
print("\n== 1. Auth: signup only, no login page ==")
r = client.get("/")
check("root redirects to signup when signed out", r.status_code == 302 and "/signup" in r.headers["Location"])

r = client.get("/signup")
check("signup page loads", r.status_code == 200 and b"BunkProof" in r.data)

r = client.post("/signup", data={"name": "Rahul", "email": "r@x.com", "password": "secret123"}, follow_redirects=True)
check("signup creates account + signs in (lands on home)", r.status_code == 200 and b"Rahul" in r.data)
check("password is hashed, not stored raw", any("secret123" not in str(u.get("password_hash", "")) and len(str(u.get("password_hash", ""))) > 20 for u in fdb.tables["users"]))
check("no /login route exists", client.get("/login").status_code == 404 or client.get("/login").status_code == 302)

uid = fdb.tables["users"][0]["id"]
with client.session_transaction() as s:
    s["uid"] = uid

print("\n== 2. Doubt chat: multi-turn + PDF upload fix ==")
r = client.post("/api/doubts", json={"question": "Explain quicksort simply"})
d = r.get_json()
check("first doubt answered", r.status_code == 200 and d["ok"] and len(d["answer"]) > 5)
did = d["doubt_id"]

r = client.post("/api/doubts", json={"question": "now compare it with mergesort", "doubt_id": did})
d2 = r.get_json()
check("second question keeps conversation going (same doubt id)", d2["ok"] and d2["doubt_id"] == did)
rows = fdb.select("doubts")
check("conversation stored with full history", len(rows[0]["messages"]) == 4)

pdf = make_text_pdf("Photosynthesis converts light energy into chemical energy in chloroplasts.")
r = client.post("/api/doubts", json={"question": "explain the pdf", "file_b64": base64.b64encode(pdf).decode()})
d3 = r.get_json()
check("real text PDF reads fine (upload fix)", d3.get("ok") and len(d3.get("answer", "")) > 5)

blank_pdf = make_text_pdf("")  # no text at all
r = client.post("/api/doubts", json={"question": "explain", "file_b64": base64.b64encode(blank_pdf).decode()})
d4 = r.get_json()
check("empty/scanned PDF gives friendly error, not crash", not d4.get("ok") and "PDF" in d4.get("error", ""))

r = client.post("/api/doubts", json={"question": "explain", "file_b64": base64.b64encode(b"not a pdf").decode()})
d5 = r.get_json()
check("corrupt file gives friendly error", not d5.get("ok") and "PDF" in d5.get("error", ""))

print("\n== 3. Notes ==")
reset_ai()
r = client.post("/api/notes", json={"title": "DBMS", "content": "Normalization is about reducing redundancy.", "subject": "DBMS"})
check("note saves", r.get_json()["ok"])
note_id = fdb.tables["notes"][0]["id"]
r = client.post(f"/api/notes/{note_id}/summarize")
check("note summarize works", r.get_json()["ok"])
check("notes page renders", client.get("/notes").status_code == 200)

print("\n== 4. Quiz + flashcards ==")
reset_ai()
r = client.post("/api/quiz/generate", json={"topic": "OS scheduling", "count": 5})
qz = r.get_json()
check("quiz generates", qz["ok"] and len(qz["questions"]) == 5)
qs = qz["questions"]
picks = [q["answer_index"] if i != 1 else (q["answer_index"] + 1) % 4 for i, q in enumerate(qs)]
r = client.post("/api/quiz/submit", json={"questions": qs, "picks": picks, "topic": "OS scheduling", "subject": "OS"})
sm = r.get_json()
check("quiz submits with score", sm["ok"] and sm["score"] == 4 and sm["total"] == 5)
r = client.post("/api/flashcards", json={"topic": "DBMS"})
check("flashcards generate + save", r.get_json()["ok"] and len(fdb.tables["flashcards"]) == 8)

print("\n== 5. Weak Topic Map (from quiz mistakes) ==")
# add a few more attempts with a known topic split
for topic, right, wrong in [("trees", 1, 9), ("graphs", 8, 2), ("sql", 5, 5)]:
    fdb.insert("quiz_attempts", {"user_id": uid, "subject": "CS", "topic": topic, "score": right, "total": right + wrong,
        "details": [{"topic": topic, "correct": i < right} for i in range(right + wrong)]})
r = client.get("/weak-topics")
check("weak topics page renders", r.status_code == 200)
body = r.data.decode()
check("red topic shown for weak (trees)", 'tag red' in body and "trees" in body)
check("green topic shown for strong (graphs)", 'tag green' in body and "graphs" in body)
check("yellow topic shown for middle (sql)", 'tag yellow' in body and "sql" in body)

print("\n== 6. Exam Rescue ==")
reset_ai()
r = client.post("/api/exam-rescue", json={"exam_date": "2026-12-21", "syllabus": "Unit 1 basics; Unit 2 trees; Unit 3 graphs"})
er = r.get_json()
check("plan generated", er["ok"] and er["plan"]["plan"][0]["focus"] == "Unit 1")
r = client.post("/api/exam-rescue", json={"exam_date": "2020-01-01", "syllabus": "x"})
check("past exam date rejected friendly", not r.get_json()["ok"])
r = client.post("/api/exam-rescue", json={"exam_date": "2026-12-21"})
check("missing syllabus rejected friendly", not r.get_json()["ok"])

print("\n== 7. Quiz Battle (share link + live leaderboard) ==")
reset_ai()
r = client.post("/api/battle/create", json={"topic": "World capitals"})
bc = r.get_json()
check("battle created with share code", bc["ok"] and len(bc["code"]) == 6)
code = bc["code"]
r = client.get(f"/battle/{code}")
check("share link opens battle page", r.status_code == 200)
r = client.get("/battle/ZZZZZZ")
check("bad battle code shows friendly 404", r.status_code == 404)
r = client.post(f"/api/battle/{code}/join", json={"name": "Asha"})
pj = r.get_json()
pid = pj["player_id"]
check("player joins", pj["ok"] and len(pj["questions"]) == 10)
r = client.post(f"/api/battle/{code}/score", json={"player_id": pid, "score": 7})
check("score submitted", r.get_json()["ok"])
r = client.post(f"/api/battle/{code}/join", json={"name": "Bro"})
pid2 = r.get_json()["player_id"]
client.post(f"/api/battle/{code}/score", json={"player_id": pid2, "score": 4})
r = client.get(f"/api/battle/{code}/leaderboard")
lb = r.get_json()
check("leaderboard sorts high→low live", lb["ok"] and lb["players"][0]["name"] == "Asha" and lb["players"][0]["score"] == 7)

print("\n== 8. Viva Simulator ==")
reset_ai()
r = client.post("/api/viva/start", json={"subject": "DSA", "topic": "trees"})
vs = r.get_json()
check("examiner asks first question", vs["ok"] and len(vs["question"]) > 10)
sid = vs["session_id"]
r = client.post(f"/api/viva/{sid}/answer", json={"answer": "because height is log n"})
va = r.get_json()
check("follow-up question comes back", va["ok"] and len(va.get("question", "")) > 10)
r = client.post(f"/api/viva/{sid}/answer", json={"answer": "done", "finish": True})
vf = r.get_json()
check("viva scores + feedback on finish", vf["ok"] and vf["done"] and 0 <= vf["score"] <= 100 and "revise" in vf["feedback"].lower())
r = client.post(f"/api/viva/{sid}/answer", json={"answer": "again"})
check("finished viva refuses more answers friendly", not r.get_json()["ok"])

print("\n== 9. Flowchart maker ==")
reset_ai()
r = client.post("/api/flowchart", json={"description": "student submits assignment then teacher grades it"})
fc = r.get_json()
check("mermaid code extracted", fc["ok"] and fc["mermaid"].startswith("flowchart"))
check("flowchart page renders", client.get("/flowchart").status_code == 200)

print("\n== 10. Code Builder (+ zip download) ==")
reset_ai()
r = client.post("/api/code-builder", json={"description": "python todo list app"})
cb = r.get_json()
check("project files generated", cb["ok"] and any(f["path"] == "README.md" for f in cb["files"]))
r = client.post("/api/code-builder/download", json={"name": cb["name"], "files": cb["files"]})
check("zip downloads", r.status_code == 200 and r.content_type == "application/zip")
zf = zipfile.ZipFile(io.BytesIO(r.data))
check("zip contains README + code file", "todo-app/README.md" in zf.namelist() and "todo-app/main.py" in zf.namelist())

print("\n== 11. Can I bunk? ==")
r = client.post("/api/bunk", json={"attended": 43, "held": 50, "needed": 75})
bk = r.get_json()
# 43/(50+s) >= .75  ->  s <= 7.33 -> 7 skippable
check("safe to bunk verdict + skip count", bk["ok"] and bk["verdict"] == "yes" and bk["can_skip"] == 7)
r = client.post("/api/bunk", json={"attended": 40, "held": 60, "needed": 75})
bk2 = r.get_json()
check("no-bunk verdict + must attend count", bk2["ok"] and bk2["verdict"] == "no" and bk2["must_attend"] == 20)
r = client.post("/api/bunk", json={"attended": 60, "held": 50})
check("bad input rejected friendly", not r.get_json()["ok"])

print("\n== 12. Pomodoro page + deadlines ==")
check("focus page renders (pomodoro + tracker)", client.get("/focus").status_code == 200)
r = client.post("/api/deadlines", json={"title": "Assignment 2", "due_date": "2026-12-20"})
check("deadline added", r.get_json()["ok"])
dl_id = fdb.tables["deadlines"][0]["id"]
r = client.post(f"/api/deadlines/{dl_id}/done")
check("deadline marked done", r.get_json()["ok"])

print("\n== 13. Rate limit per user ==")
CALLS["n"] = 0
# force this user to the daily cap (limit is 3 in tests)
fdb.tables["ai_usage"] = [{"user_id": uid, "day": appmod._today(), "count": 3}]
r = client.post("/api/doubts", json={"question": "one more"})
d = r.get_json()
check("limit hit → friendly message, no AI call made", not d.get("ok") and "tomorrow" in d.get("error", "") and CALLS["n"] == 0)
# lift the cap again: limit really counts and resets
fdb.tables["ai_usage"] = [{"user_id": uid, "day": appmod._today(), "count": 2}]
r = client.post("/api/doubts", json={"question": "still fine"})
d = r.get_json()
check("under the cap still works and usage increments", d.get("ok") and fdb.tables["ai_usage"][0]["count"] == 3)

print("\n== 14. Misc / health / errors ==")
h = client.get("/health").get_json()
check("health endpoint", h["ok"] is True)
r = client.get("/nonexistent-page")
check("friendly 404 page", r.status_code == 404 and "😅" in r.data.decode())
with client.session_transaction() as s:
    s.clear()
r = client.get("/api/doubts", method="GET") if False else client.get("/api/doubts/list")
check("signed-out API user gets friendly JSON error", r.status_code == 401 and r.get_json()["ok"] is False)

print(f"\n{'='*50}\nRESULT: {PASS} passed, {FAIL} failed\n{'='*50}")
sys.exit(1 if FAIL else 0)