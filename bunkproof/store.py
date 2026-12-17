"""Storage layer: Supabase in production, an in-memory store for tests and local smoke runs."""
import copy
import logging
import threading
from collections import defaultdict
from datetime import datetime, timezone

from .errors import DuplicateEmailError, StoreError
from .utils import new_id, now_iso

logger = logging.getLogger(__name__)

TABLES = [
    "users",
    "ai_usage",
    "doubt_sessions",
    "notes",
    "flashcard_sets",
    "quizzes",
    "quiz_attempts",
    "quiz_battles",
    "battle_participants",
    "exam_plans",
    "viva_sessions",
    "flowcharts",
    "code_projects",
    "attendance_courses",
    "assignments",
]


class MemoryStore:
    """Thread-safe in-memory implementation with the same methods as SupabaseStore."""

    def __init__(self):
        self._lock = threading.RLock()
        self.users = {}
        self.ai_usage = defaultdict(int)
        self.doubt_sessions = {}
        self.notes = {}
        self.flashcard_sets = {}
        self.quizzes = {}
        self.quiz_attempts = {}
        self.battles = {}
        self.battle_participants = {}
        self.exam_plans = {}
        self.viva_sessions = {}
        self.flowcharts = {}
        self.code_projects = {}
        self.attendance_courses = {}
        self.assignments = {}

    @staticmethod
    def _rows(table: dict, user_id: str, limit: int | None = None) -> list[dict]:
        rows = [copy.deepcopy(row) for row in table.values() if row["user_id"] == user_id]
        rows.sort(key=lambda row: row.get("created_at", ""), reverse=True)
        return rows[:limit] if limit else rows

    # Users
    def create_user(self, user: dict) -> dict:
        with self._lock:
            if any(row["email"] == user["email"] for row in self.users.values()):
                raise DuplicateEmailError("email already exists")
            row = copy.deepcopy(user)
            row.setdefault("created_at", now_iso())
            self.users[row["id"]] = row
            return copy.deepcopy(row)

    def get_user(self, user_id: str):
        with self._lock:
            row = self.users.get(user_id)
            return copy.deepcopy(row) if row else None

    def get_user_by_email(self, email: str):
        with self._lock:
            for row in self.users.values():
                if row["email"] == email:
                    return copy.deepcopy(row)
            return None

    # AI quota
    def get_ai_usage(self, user_id: str, day: str) -> int:
        with self._lock:
            return int(self.ai_usage[(user_id, day)])

    def consume_ai_request(self, user_id: str, day: str, limit: int) -> tuple[bool, int]:
        with self._lock:
            used = int(self.ai_usage[(user_id, day)])
            if used >= limit:
                return False, used
            used += 1
            self.ai_usage[(user_id, day)] = used
            return True, used

    def refund_ai_request(self, user_id: str, day: str) -> None:
        with self._lock:
            used = int(self.ai_usage[(user_id, day)])
            if used > 0:
                self.ai_usage[(user_id, day)] = used - 1

    # Doubts
    def list_doubt_sessions(self, user_id: str, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._rows(self.doubt_sessions, user_id)
            rows.sort(key=lambda row: row.get("updated_at", ""), reverse=True)
            return rows[:limit]

    def get_doubt_session(self, user_id: str, session_id: str):
        with self._lock:
            row = self.doubt_sessions.get(session_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def create_doubt_session(self, user_id: str, title: str, messages: list[dict]) -> dict:
        with self._lock:
            stamp = now_iso()
            row = {
                "id": new_id(),
                "user_id": user_id,
                "title": title,
                "messages": copy.deepcopy(messages),
                "created_at": stamp,
                "updated_at": stamp,
            }
            self.doubt_sessions[row["id"]] = row
            return copy.deepcopy(row)

    def update_doubt_session(self, user_id: str, session_id: str, messages: list[dict], title=None):
        with self._lock:
            row = self.doubt_sessions.get(session_id)
            if not row or row["user_id"] != user_id:
                return None
            row["messages"] = copy.deepcopy(messages)
            if title is not None:
                row["title"] = title
            row["updated_at"] = now_iso()
            return copy.deepcopy(row)

    def delete_doubt_session(self, user_id: str, session_id: str) -> bool:
        with self._lock:
            row = self.doubt_sessions.get(session_id)
            if row and row["user_id"] == user_id:
                del self.doubt_sessions[session_id]
                return True
            return False

    # Notes
    def list_notes(self, user_id: str, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._rows(self.notes, user_id)
            rows.sort(key=lambda row: row.get("updated_at", ""), reverse=True)
            return rows[:limit]

    def get_note(self, user_id: str, note_id: str):
        with self._lock:
            row = self.notes.get(note_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def create_note(self, user_id: str, title: str, content: str) -> dict:
        with self._lock:
            stamp = now_iso()
            row = {
                "id": new_id(),
                "user_id": user_id,
                "title": title,
                "content": content,
                "created_at": stamp,
                "updated_at": stamp,
            }
            self.notes[row["id"]] = row
            return copy.deepcopy(row)

    def update_note(self, user_id: str, note_id: str, title: str, content: str):
        with self._lock:
            row = self.notes.get(note_id)
            if not row or row["user_id"] != user_id:
                return None
            row.update(title=title, content=content, updated_at=now_iso())
            return copy.deepcopy(row)

    def delete_note(self, user_id: str, note_id: str) -> bool:
        with self._lock:
            row = self.notes.get(note_id)
            if row and row["user_id"] == user_id:
                del self.notes[note_id]
                return True
            return False

    # Flashcards
    def list_flashcard_sets(self, user_id: str, limit: int = 50) -> list[dict]:
        with self._lock:
            return self._rows(self.flashcard_sets, user_id, limit)

    def get_flashcard_set(self, user_id: str, set_id: str):
        with self._lock:
            row = self.flashcard_sets.get(set_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def create_flashcard_set(self, user_id: str, title: str, cards: list[dict]) -> dict:
        with self._lock:
            row = {
                "id": new_id(),
                "user_id": user_id,
                "title": title,
                "cards": copy.deepcopy(cards),
                "created_at": now_iso(),
            }
            self.flashcard_sets[row["id"]] = row
            return copy.deepcopy(row)

    def delete_flashcard_set(self, user_id: str, set_id: str) -> bool:
        with self._lock:
            row = self.flashcard_sets.get(set_id)
            if row and row["user_id"] == user_id:
                del self.flashcard_sets[set_id]
                return True
            return False

    # Quizzes and attempts
    def create_quiz(self, user_id: str, topic: str, difficulty: str, questions: list[dict]) -> dict:
        with self._lock:
            row = {
                "id": new_id(),
                "user_id": user_id,
                "topic": topic,
                "difficulty": difficulty,
                "questions": copy.deepcopy(questions),
                "created_at": now_iso(),
            }
            self.quizzes[row["id"]] = row
            return copy.deepcopy(row)

    def get_quiz(self, user_id: str, quiz_id: str):
        with self._lock:
            row = self.quizzes.get(quiz_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def create_quiz_attempt(self, user_id: str, quiz_id, battle_code, topic: str, correct: int, total: int, mistakes: list[dict]) -> dict:
        with self._lock:
            row = {
                "id": new_id(),
                "user_id": user_id,
                "quiz_id": quiz_id,
                "battle_code": battle_code,
                "topic": topic,
                "correct": correct,
                "total": total,
                "mistakes": copy.deepcopy(mistakes),
                "created_at": now_iso(),
            }
            self.quiz_attempts[row["id"]] = row
            return copy.deepcopy(row)

    def list_quiz_attempts(self, user_id: str, limit: int = 200) -> list[dict]:
        with self._lock:
            rows = self._rows(self.quiz_attempts, user_id, None)
            return rows[:limit]

    # Quiz battles
    def create_battle(self, host_id: str, host_name: str, code: str, topic: str, questions: list[dict]) -> dict:
        with self._lock:
            stamp = now_iso()
            row = {
                "id": new_id(),
                "code": code,
                "host_id": host_id,
                "host_name": host_name,
                "topic": topic,
                "questions": copy.deepcopy(questions),
                "created_at": stamp,
            }
            self.battles[row["id"]] = row
            self.battle_participants[(row["id"], host_id)] = {
                "id": new_id(),
                "battle_id": row["id"],
                "user_id": host_id,
                "name": host_name,
                "score": 0,
                "correct": 0,
                "total": 0,
                "completed_at": None,
                "created_at": stamp,
            }
            return copy.deepcopy(row)

    def get_battle_by_code(self, code: str):
        with self._lock:
            for row in self.battles.values():
                if row["code"] == code:
                    return copy.deepcopy(row)
            return None

    def get_battle(self, battle_id: str):
        with self._lock:
            row = self.battles.get(battle_id)
            return copy.deepcopy(row) if row else None

    def get_battle_participant(self, battle_id: str, user_id: str):
        with self._lock:
            row = self.battle_participants.get((battle_id, user_id))
            return copy.deepcopy(row) if row else None

    def join_battle(self, battle_id: str, user_id: str, name: str) -> dict:
        with self._lock:
            key = (battle_id, user_id)
            if key not in self.battle_participants:
                self.battle_participants[key] = {
                    "id": new_id(),
                    "battle_id": battle_id,
                    "user_id": user_id,
                    "name": name,
                    "score": 0,
                    "correct": 0,
                    "total": 0,
                    "completed_at": None,
                    "created_at": now_iso(),
                }
            return copy.deepcopy(self.battle_participants[key])

    def submit_battle(self, battle_id: str, user_id: str, score: int, correct: int, total: int):
        with self._lock:
            row = self.battle_participants.get((battle_id, user_id))
            if not row or row.get("completed_at"):
                return None
            row.update(score=score, correct=correct, total=total, completed_at=now_iso())
            return copy.deepcopy(row)

    def list_battle_participants(self, battle_id: str) -> list[dict]:
        with self._lock:
            return [
                copy.deepcopy(row)
                for row in self.battle_participants.values()
                if row["battle_id"] == battle_id
            ]

    # Exam plans
    def list_exam_plans(self, user_id: str, limit: int = 20) -> list[dict]:
        with self._lock:
            return self._rows(self.exam_plans, user_id, limit)

    def get_exam_plan(self, user_id: str, plan_id: str):
        with self._lock:
            row = self.exam_plans.get(plan_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def create_exam_plan(self, user_id: str, exam_date: str, title: str, syllabus: str, daily_hours: float, plan: list[dict]) -> dict:
        with self._lock:
            row = {
                "id": new_id(),
                "user_id": user_id,
                "exam_date": exam_date,
                "title": title,
                "syllabus": syllabus,
                "daily_hours": daily_hours,
                "plan": copy.deepcopy(plan),
                "created_at": now_iso(),
            }
            self.exam_plans[row["id"]] = row
            return copy.deepcopy(row)

    def delete_exam_plan(self, user_id: str, plan_id: str) -> bool:
        with self._lock:
            row = self.exam_plans.get(plan_id)
            if row and row["user_id"] == user_id:
                del self.exam_plans[plan_id]
                return True
            return False

    # Viva
    def create_viva_session(self, user_id: str, subject: str, max_questions: int, messages: list[dict], question_count: int = 1) -> dict:
        with self._lock:
            stamp = now_iso()
            row = {
                "id": new_id(),
                "user_id": user_id,
                "subject": subject,
                "max_questions": max_questions,
                "messages": copy.deepcopy(messages),
                "question_count": question_count,
                "status": "active",
                "total_score": 0,
                "final_verdict": "",
                "created_at": stamp,
                "updated_at": stamp,
            }
            self.viva_sessions[row["id"]] = row
            return copy.deepcopy(row)

    def get_viva_session(self, user_id: str, session_id: str):
        with self._lock:
            row = self.viva_sessions.get(session_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def update_viva_session(self, user_id: str, session_id: str, messages: list[dict], question_count: int, status: str, total_score: float, final_verdict: str = ""):
        with self._lock:
            row = self.viva_sessions.get(session_id)
            if not row or row["user_id"] != user_id:
                return None
            row.update(
                messages=copy.deepcopy(messages),
                question_count=question_count,
                status=status,
                total_score=total_score,
                final_verdict=final_verdict,
                updated_at=now_iso(),
            )
            return copy.deepcopy(row)

    # Flowcharts
    def list_flowcharts(self, user_id: str, limit: int = 50) -> list[dict]:
        with self._lock:
            return self._rows(self.flowcharts, user_id, limit)

    def get_flowchart(self, user_id: str, chart_id: str):
        with self._lock:
            row = self.flowcharts.get(chart_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def create_flowchart(self, user_id: str, title: str, prompt: str, mermaid: str) -> dict:
        with self._lock:
            row = {
                "id": new_id(),
                "user_id": user_id,
                "title": title,
                "prompt": prompt,
                "mermaid": mermaid,
                "created_at": now_iso(),
            }
            self.flowcharts[row["id"]] = row
            return copy.deepcopy(row)

    def delete_flowchart(self, user_id: str, chart_id: str) -> bool:
        with self._lock:
            row = self.flowcharts.get(chart_id)
            if row and row["user_id"] == user_id:
                del self.flowcharts[chart_id]
                return True
            return False

    # Code projects
    def list_code_projects(self, user_id: str, limit: int = 30) -> list[dict]:
        with self._lock:
            return self._rows(self.code_projects, user_id, limit)

    def get_code_project(self, user_id: str, project_id: str):
        with self._lock:
            row = self.code_projects.get(project_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def create_code_project(self, user_id: str, title: str, description: str, files: list[dict]) -> dict:
        with self._lock:
            row = {
                "id": new_id(),
                "user_id": user_id,
                "title": title,
                "description": description,
                "files": copy.deepcopy(files),
                "created_at": now_iso(),
            }
            self.code_projects[row["id"]] = row
            return copy.deepcopy(row)

    def delete_code_project(self, user_id: str, project_id: str) -> bool:
        with self._lock:
            row = self.code_projects.get(project_id)
            if row and row["user_id"] == user_id:
                del self.code_projects[project_id]
                return True
            return False

    # Attendance
    def list_attendance(self, user_id: str, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._rows(self.attendance_courses, user_id)
            rows.sort(key=lambda row: row.get("name", "").lower())
            return rows[:limit]

    def get_attendance(self, user_id: str, course_id: str):
        with self._lock:
            row = self.attendance_courses.get(course_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def create_attendance(self, user_id: str, name: str, attended: int, total: int, required_percent: int) -> dict:
        with self._lock:
            stamp = now_iso()
            row = {
                "id": new_id(),
                "user_id": user_id,
                "name": name,
                "attended": attended,
                "total": total,
                "required_percent": required_percent,
                "created_at": stamp,
                "updated_at": stamp,
            }
            self.attendance_courses[row["id"]] = row
            return copy.deepcopy(row)

    def update_attendance(self, user_id: str, course_id: str, name: str, attended: int, total: int, required_percent: int):
        with self._lock:
            row = self.attendance_courses.get(course_id)
            if not row or row["user_id"] != user_id:
                return None
            row.update(
                name=name,
                attended=attended,
                total=total,
                required_percent=required_percent,
                updated_at=now_iso(),
            )
            return copy.deepcopy(row)

    def delete_attendance(self, user_id: str, course_id: str) -> bool:
        with self._lock:
            row = self.attendance_courses.get(course_id)
            if row and row["user_id"] == user_id:
                del self.attendance_courses[course_id]
                return True
            return False

    # Assignments
    def list_assignments(self, user_id: str, limit: int = 200) -> list[dict]:
        with self._lock:
            rows = self._rows(self.assignments, user_id)
            rows.sort(key=lambda row: (bool(row.get("completed")), row.get("due_date", "")))
            return rows[:limit]

    def get_assignment(self, user_id: str, assignment_id: str):
        with self._lock:
            row = self.assignments.get(assignment_id)
            if row and row["user_id"] == user_id:
                return copy.deepcopy(row)
            return None

    def create_assignment(self, user_id: str, title: str, subject: str, due_date: str, priority: str, notes: str) -> dict:
        with self._lock:
            stamp = now_iso()
            row = {
                "id": new_id(),
                "user_id": user_id,
                "title": title,
                "subject": subject,
                "due_date": due_date,
                "priority": priority,
                "notes": notes,
                "completed": False,
                "created_at": stamp,
                "updated_at": stamp,
            }
            self.assignments[row["id"]] = row
            return copy.deepcopy(row)

    def update_assignment(self, user_id: str, assignment_id: str, fields: dict):
        with self._lock:
            row = self.assignments.get(assignment_id)
            if not row or row["user_id"] != user_id:
                return None
            for key in ("title", "subject", "due_date", "priority", "notes", "completed"):
                if key in fields:
                    row[key] = fields[key]
            row["updated_at"] = now_iso()
            return copy.deepcopy(row)

    def delete_assignment(self, user_id: str, assignment_id: str) -> bool:
        with self._lock:
            row = self.assignments.get(assignment_id)
            if row and row["user_id"] == user_id:
                del self.assignments[assignment_id]
                return True
            return False


class SupabaseStore:
    """Supabase Postgres storage through the server-only service_role key."""

    def __init__(self, url: str, service_role_key: str):
        from supabase import create_client

        self.client = create_client(url, service_role_key)
        self._rpc_available = True

    def _table(self, name: str):
        return self.client.table(name)

    @staticmethod
    def _first(query):
        result = query.limit(1).execute()
        rows = result.data or []
        return rows[0] if rows else None

    @staticmethod
    def _rows(result) -> list[dict]:
        return list(result.data or [])

    # Users
    def create_user(self, user: dict) -> dict:
        try:
            result = self._table("users").insert(user).execute()
            return (result.data or [user])[0]
        except Exception as exc:
            text = str(exc).lower()
            if "duplicate" in text or "23505" in text or "users_email" in text:
                raise DuplicateEmailError("email already exists") from exc
            raise StoreError("Could not create the account.") from exc

    def get_user(self, user_id: str):
        return self._first(self._table("users").select("*").eq("id", user_id))

    def get_user_by_email(self, email: str):
        return self._first(self._table("users").select("*").eq("email", email))

    # AI quota
    def get_ai_usage(self, user_id: str, day: str) -> int:
        row = self._first(
            self._table("ai_usage").select("count").eq("user_id", user_id).eq("day", day)
        )
        return int(row["count"]) if row else 0

    def consume_ai_request(self, user_id: str, day: str, limit: int) -> tuple[bool, int]:
        if self._rpc_available:
            try:
                result = self.client.rpc(
                    "consume_ai_request",
                    {"p_user_id": user_id, "p_day": day, "p_limit": limit},
                ).execute()
                data = result.data
                row = data[0] if isinstance(data, list) and data else data
                if isinstance(row, dict) and "allowed" in row:
                    return bool(row["allowed"]), int(row["used"])
            except Exception as exc:
                text = str(exc)
                if "PGRST202" in text or "consume_ai_request" in text:
                    self._rpc_available = False
                    logger.warning("consume_ai_request RPC is missing; using non-atomic fallback")
                else:
                    raise
        # Fallback when the SQL function was not installed yet.
        row = self._first(
            self._table("ai_usage").select("count").eq("user_id", user_id).eq("day", day)
        )
        used = int(row["count"]) if row else 0
        if used >= limit:
            return False, used
        used += 1
        self._table("ai_usage").upsert(
            {"user_id": user_id, "day": day, "count": used}, on_conflict="user_id,day"
        ).execute()
        return True, used

    def refund_ai_request(self, user_id: str, day: str) -> None:
        if self._rpc_available:
            try:
                self.client.rpc(
                    "refund_ai_request", {"p_user_id": user_id, "p_day": day}
                ).execute()
                return
            except Exception as exc:
                text = str(exc)
                if "PGRST202" not in text and "refund_ai_request" not in text:
                    raise
                self._rpc_available = False
        row = self._first(
            self._table("ai_usage").select("count").eq("user_id", user_id).eq("day", day)
        )
        if row and int(row["count"]) > 0:
            self._table("ai_usage").update({"count": int(row["count"]) - 1}).eq(
                "user_id", user_id
            ).eq("day", day).execute()

    # Doubts
    def list_doubt_sessions(self, user_id: str, limit: int = 50) -> list[dict]:
        return self._rows(
            self._table("doubt_sessions")
            .select("*")
            .eq("user_id", user_id)
            .order("updated_at", desc=True)
            .limit(limit)
            .execute()
        )

    def get_doubt_session(self, user_id: str, session_id: str):
        return self._first(
            self._table("doubt_sessions").select("*").eq("id", session_id).eq("user_id", user_id)
        )

    def create_doubt_session(self, user_id: str, title: str, messages: list[dict]) -> dict:
        stamp = now_iso()
        row = {
            "id": new_id(),
            "user_id": user_id,
            "title": title,
            "messages": copy.deepcopy(messages),
            "created_at": stamp,
            "updated_at": stamp,
        }
        self._table("doubt_sessions").insert(row).execute()
        return row

    def update_doubt_session(self, user_id: str, session_id: str, messages: list[dict], title=None):
        payload = {"messages": copy.deepcopy(messages), "updated_at": now_iso()}
        if title is not None:
            payload["title"] = title
        self._table("doubt_sessions").update(payload).eq("id", session_id).eq("user_id", user_id).execute()
        return self.get_doubt_session(user_id, session_id)

    def delete_doubt_session(self, user_id: str, session_id: str) -> bool:
        if not self.get_doubt_session(user_id, session_id):
            return False
        self._table("doubt_sessions").delete().eq("id", session_id).eq("user_id", user_id).execute()
        return True

    # Notes
    def list_notes(self, user_id: str, limit: int = 100) -> list[dict]:
        return self._rows(
            self._table("notes").select("*").eq("user_id", user_id).order("updated_at", desc=True).limit(limit).execute()
        )

    def get_note(self, user_id: str, note_id: str):
        return self._first(self._table("notes").select("*").eq("id", note_id).eq("user_id", user_id))

    def create_note(self, user_id: str, title: str, content: str) -> dict:
        stamp = now_iso()
        row = {
            "id": new_id(),
            "user_id": user_id,
            "title": title,
            "content": content,
            "created_at": stamp,
            "updated_at": stamp,
        }
        self._table("notes").insert(row).execute()
        return row

    def update_note(self, user_id: str, note_id: str, title: str, content: str):
        self._table("notes").update({"title": title, "content": content, "updated_at": now_iso()}).eq(
            "id", note_id
        ).eq("user_id", user_id).execute()
        return self.get_note(user_id, note_id)

    def delete_note(self, user_id: str, note_id: str) -> bool:
        if not self.get_note(user_id, note_id):
            return False
        self._table("notes").delete().eq("id", note_id).eq("user_id", user_id).execute()
        return True

    # Flashcards
    def list_flashcard_sets(self, user_id: str, limit: int = 50) -> list[dict]:
        return self._rows(
            self._table("flashcard_sets").select("*").eq("user_id", user_id).order("created_at", desc=True).limit(limit).execute()
        )

    def get_flashcard_set(self, user_id: str, set_id: str):
        return self._first(self._table("flashcard_sets").select("*").eq("id", set_id).eq("user_id", user_id))

    def create_flashcard_set(self, user_id: str, title: str, cards: list[dict]) -> dict:
        row = {
            "id": new_id(),
            "user_id": user_id,
            "title": title,
            "cards": copy.deepcopy(cards),
            "created_at": now_iso(),
        }
        self._table("flashcard_sets").insert(row).execute()
        return row

    def delete_flashcard_set(self, user_id: str, set_id: str) -> bool:
        if not self.get_flashcard_set(user_id, set_id):
            return False
        self._table("flashcard_sets").delete().eq("id", set_id).eq("user_id", user_id).execute()
        return True

    # Quizzes and attempts
    def create_quiz(self, user_id: str, topic: str, difficulty: str, questions: list[dict]) -> dict:
        row = {
            "id": new_id(),
            "user_id": user_id,
            "topic": topic,
            "difficulty": difficulty,
            "questions": copy.deepcopy(questions),
            "created_at": now_iso(),
        }
        self._table("quizzes").insert(row).execute()
        return row

    def get_quiz(self, user_id: str, quiz_id: str):
        return self._first(self._table("quizzes").select("*").eq("id", quiz_id).eq("user_id", user_id))

    def create_quiz_attempt(self, user_id: str, quiz_id, battle_code, topic: str, correct: int, total: int, mistakes: list[dict]) -> dict:
        row = {
            "id": new_id(),
            "user_id": user_id,
            "quiz_id": quiz_id,
            "battle_code": battle_code,
            "topic": topic,
            "correct": correct,
            "total": total,
            "mistakes": copy.deepcopy(mistakes),
            "created_at": now_iso(),
        }
        self._table("quiz_attempts").insert(row).execute()
        return row

    def list_quiz_attempts(self, user_id: str, limit: int = 200) -> list[dict]:
        return self._rows(
            self._table("quiz_attempts").select("*").eq("user_id", user_id).order("created_at", desc=True).limit(limit).execute()
        )

    # Quiz battles
    def create_battle(self, host_id: str, host_name: str, code: str, topic: str, questions: list[dict]) -> dict:
        stamp = now_iso()
        row = {
            "id": new_id(),
            "code": code,
            "host_id": host_id,
            "host_name": host_name,
            "topic": topic,
            "questions": copy.deepcopy(questions),
            "created_at": stamp,
        }
        self._table("quiz_battles").insert(row).execute()
        self._table("battle_participants").insert(
            {
                "id": new_id(),
                "battle_id": row["id"],
                "user_id": host_id,
                "name": host_name,
                "score": 0,
                "correct": 0,
                "total": 0,
                "completed_at": None,
                "created_at": stamp,
            }
        ).execute()
        return row

    def get_battle_by_code(self, code: str):
        return self._first(self._table("quiz_battles").select("*").eq("code", code))

    def get_battle(self, battle_id: str):
        return self._first(self._table("quiz_battles").select("*").eq("id", battle_id))

    def get_battle_participant(self, battle_id: str, user_id: str):
        return self._first(
            self._table("battle_participants").select("*").eq("battle_id", battle_id).eq("user_id", user_id)
        )

    def join_battle(self, battle_id: str, user_id: str, name: str) -> dict:
        existing = self.get_battle_participant(battle_id, user_id)
        if existing:
            return existing
        row = {
            "id": new_id(),
            "battle_id": battle_id,
            "user_id": user_id,
            "name": name,
            "score": 0,
            "correct": 0,
            "total": 0,
            "completed_at": None,
            "created_at": now_iso(),
        }
        try:
            self._table("battle_participants").insert(row).execute()
        except Exception:
            # A concurrent request may have joined first; the unique constraint protects us.
            existing = self.get_battle_participant(battle_id, user_id)
            if existing:
                return existing
            raise
        return row

    def submit_battle(self, battle_id: str, user_id: str, score: int, correct: int, total: int):
        existing = self.get_battle_participant(battle_id, user_id)
        if not existing or existing.get("completed_at"):
            return None
        payload = {"score": score, "correct": correct, "total": total, "completed_at": now_iso()}
        self._table("battle_participants").update(payload).eq("battle_id", battle_id).eq(
            "user_id", user_id
        ).is_("completed_at", "null").execute()
        return self.get_battle_participant(battle_id, user_id)

    def list_battle_participants(self, battle_id: str) -> list[dict]:
        return self._rows(
            self._table("battle_participants").select("*").eq("battle_id", battle_id).execute()
        )

    # Exam plans
    def list_exam_plans(self, user_id: str, limit: int = 20) -> list[dict]:
        return self._rows(
            self._table("exam_plans").select("*").eq("user_id", user_id).order("created_at", desc=True).limit(limit).execute()
        )

    def get_exam_plan(self, user_id: str, plan_id: str):
        return self._first(self._table("exam_plans").select("*").eq("id", plan_id).eq("user_id", user_id))

    def create_exam_plan(self, user_id: str, exam_date: str, title: str, syllabus: str, daily_hours: float, plan: list[dict]) -> dict:
        row = {
            "id": new_id(),
            "user_id": user_id,
            "exam_date": exam_date,
            "title": title,
            "syllabus": syllabus,
            "daily_hours": daily_hours,
            "plan": copy.deepcopy(plan),
            "created_at": now_iso(),
        }
        self._table("exam_plans").insert(row).execute()
        return row

    def delete_exam_plan(self, user_id: str, plan_id: str) -> bool:
        if not self.get_exam_plan(user_id, plan_id):
            return False
        self._table("exam_plans").delete().eq("id", plan_id).eq("user_id", user_id).execute()
        return True

    # Viva
    def create_viva_session(self, user_id: str, subject: str, max_questions: int, messages: list[dict], question_count: int = 1) -> dict:
        stamp = now_iso()
        row = {
            "id": new_id(),
            "user_id": user_id,
            "subject": subject,
            "max_questions": max_questions,
            "messages": copy.deepcopy(messages),
            "question_count": question_count,
            "status": "active",
            "total_score": 0,
            "final_verdict": "",
            "created_at": stamp,
            "updated_at": stamp,
        }
        self._table("viva_sessions").insert(row).execute()
        return row

    def get_viva_session(self, user_id: str, session_id: str):
        return self._first(self._table("viva_sessions").select("*").eq("id", session_id).eq("user_id", user_id))

    def update_viva_session(self, user_id: str, session_id: str, messages: list[dict], question_count: int, status: str, total_score: float, final_verdict: str = ""):
        self._table("viva_sessions").update(
            {
                "messages": copy.deepcopy(messages),
                "question_count": question_count,
                "status": status,
                "total_score": total_score,
                "final_verdict": final_verdict,
                "updated_at": now_iso(),
            }
        ).eq("id", session_id).eq("user_id", user_id).execute()
        return self.get_viva_session(user_id, session_id)

    # Flowcharts
    def list_flowcharts(self, user_id: str, limit: int = 50) -> list[dict]:
        return self._rows(
            self._table("flowcharts").select("*").eq("user_id", user_id).order("created_at", desc=True).limit(limit).execute()
        )

    def get_flowchart(self, user_id: str, chart_id: str):
        return self._first(self._table("flowcharts").select("*").eq("id", chart_id).eq("user_id", user_id))

    def create_flowchart(self, user_id: str, title: str, prompt: str, mermaid: str) -> dict:
        row = {
            "id": new_id(),
            "user_id": user_id,
            "title": title,
            "prompt": prompt,
            "mermaid": mermaid,
            "created_at": now_iso(),
        }
        self._table("flowcharts").insert(row).execute()
        return row

    def delete_flowchart(self, user_id: str, chart_id: str) -> bool:
        if not self.get_flowchart(user_id, chart_id):
            return False
        self._table("flowcharts").delete().eq("id", chart_id).eq("user_id", user_id).execute()
        return True

    # Code projects
    def list_code_projects(self, user_id: str, limit: int = 30) -> list[dict]:
        return self._rows(
            self._table("code_projects").select("*").eq("user_id", user_id).order("created_at", desc=True).limit(limit).execute()
        )

    def get_code_project(self, user_id: str, project_id: str):
        return self._first(self._table("code_projects").select("*").eq("id", project_id).eq("user_id", user_id))

    def create_code_project(self, user_id: str, title: str, description: str, files: list[dict]) -> dict:
        row = {
            "id": new_id(),
            "user_id": user_id,
            "title": title,
            "description": description,
            "files": copy.deepcopy(files),
            "created_at": now_iso(),
        }
        self._table("code_projects").insert(row).execute()
        return row

    def delete_code_project(self, user_id: str, project_id: str) -> bool:
        if not self.get_code_project(user_id, project_id):
            return False
        self._table("code_projects").delete().eq("id", project_id).eq("user_id", user_id).execute()
        return True

    # Attendance
    def list_attendance(self, user_id: str, limit: int = 100) -> list[dict]:
        return self._rows(
            self._table("attendance_courses").select("*").eq("user_id", user_id).order("name").limit(limit).execute()
        )

    def get_attendance(self, user_id: str, course_id: str):
        return self._first(self._table("attendance_courses").select("*").eq("id", course_id).eq("user_id", user_id))

    def create_attendance(self, user_id: str, name: str, attended: int, total: int, required_percent: int) -> dict:
        stamp = now_iso()
        row = {
            "id": new_id(),
            "user_id": user_id,
            "name": name,
            "attended": attended,
            "total": total,
            "required_percent": required_percent,
            "created_at": stamp,
            "updated_at": stamp,
        }
        self._table("attendance_courses").insert(row).execute()
        return row

    def update_attendance(self, user_id: str, course_id: str, name: str, attended: int, total: int, required_percent: int):
        self._table("attendance_courses").update(
            {
                "name": name,
                "attended": attended,
                "total": total,
                "required_percent": required_percent,
                "updated_at": now_iso(),
            }
        ).eq("id", course_id).eq("user_id", user_id).execute()
        return self.get_attendance(user_id, course_id)

    def delete_attendance(self, user_id: str, course_id: str) -> bool:
        if not self.get_attendance(user_id, course_id):
            return False
        self._table("attendance_courses").delete().eq("id", course_id).eq("user_id", user_id).execute()
        return True

    # Assignments
    def list_assignments(self, user_id: str, limit: int = 200) -> list[dict]:
        return self._rows(
            self._table("assignments").select("*").eq("user_id", user_id).order("due_date").limit(limit).execute()
        )

    def get_assignment(self, user_id: str, assignment_id: str):
        return self._first(self._table("assignments").select("*").eq("id", assignment_id).eq("user_id", user_id))

    def create_assignment(self, user_id: str, title: str, subject: str, due_date: str, priority: str, notes: str) -> dict:
        stamp = now_iso()
        row = {
            "id": new_id(),
            "user_id": user_id,
            "title": title,
            "subject": subject,
            "due_date": due_date,
            "priority": priority,
            "notes": notes,
            "completed": False,
            "created_at": stamp,
            "updated_at": stamp,
        }
        self._table("assignments").insert(row).execute()
        return row

    def update_assignment(self, user_id: str, assignment_id: str, fields: dict):
        allowed = {key: fields[key] for key in ("title", "subject", "due_date", "priority", "notes", "completed") if key in fields}
        allowed["updated_at"] = now_iso()
        self._table("assignments").update(allowed).eq("id", assignment_id).eq("user_id", user_id).execute()
        return self.get_assignment(user_id, assignment_id)

    def delete_assignment(self, user_id: str, assignment_id: str) -> bool:
        if not self.get_assignment(user_id, assignment_id):
            return False
        self._table("assignments").delete().eq("id", assignment_id).eq("user_id", user_id).execute()
        return True
