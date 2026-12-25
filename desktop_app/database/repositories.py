"""Parameterized SQLite repositories for all A/L Study Manager entities."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from database.db import DatabaseManager, generate_id, utc_now_iso


def _rows_to_dicts(rows: list[Any]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


class SubjectRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_all(self, active_only: bool = True) -> list[dict[str, Any]]:
        query = "SELECT * FROM subjects"
        if active_only:
            query += " WHERE is_active = 1"
        query += " ORDER BY sort_order ASC, name ASC"
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(query).fetchall())

    def get_by_id(self, subject_id: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone()
            return dict(row) if row else None

    def get_by_name(self, name: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM subjects WHERE LOWER(name) = LOWER(?)",
                (name.strip(),),
            ).fetchone()
            return dict(row) if row else None

    def create(
        self,
        name: str,
        parent_group: str = "",
        color_hex: str = "#2563EB",
        subject_id: str | None = None,
    ) -> dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Subject name is required.")
        sid = subject_id or generate_id("subj")
        now = utc_now_iso()
        with self.db.transaction() as conn:
            order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM subjects").fetchone()[0]
            conn.execute(
                """
                INSERT INTO subjects (id, name, parent_group, color_hex, sort_order, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (sid, clean_name, parent_group.strip(), color_hex.strip() or "#2563EB", order, now, now),
            )
            payload = {
                "id": sid,
                "name": clean_name,
                "parent_group": parent_group.strip(),
                "color_hex": color_hex.strip() or "#2563EB",
                "sort_order": order,
                "is_active": 1,
                "created_at": now,
                "updated_at": now,
            }
            self.db.enqueue_sync(conn, "subjects", sid, "upsert", payload)
            return payload

    def update(self, subject_id: str, name: str, parent_group: str = "", color_hex: str = "#2563EB") -> None:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Subject name is required.")
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE subjects
                SET name = ?, parent_group = ?, color_hex = ?, updated_at = ?
                WHERE id = ?
                """,
                (clean_name, parent_group.strip(), color_hex.strip() or "#2563EB", now, subject_id),
            )
            self.db.enqueue_sync(
                conn,
                "subjects",
                subject_id,
                "upsert",
                {"id": subject_id, "name": clean_name, "parent_group": parent_group.strip(), "updated_at": now},
            )

    def delete(self, subject_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
            self.db.enqueue_sync(conn, "subjects", subject_id, "delete", {"id": subject_id})


class TaskRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_tasks(
        self,
        scope: str = "all",
        target_date: str | None = None,
        subject_id: str | None = None,
    ) -> list[dict[str, Any]]:
        today = target_date or date.today().isoformat()
        clauses: list[str] = []
        params: list[Any] = []

        if scope == "today":
            clauses.append("t.task_date = ?")
            params.append(today)
        elif scope == "previous":
            clauses.append("t.task_date < ?")
            params.append(today)
        elif scope == "upcoming":
            clauses.append("t.task_date > ?")
            params.append(today)

        if subject_id:
            clauses.append("t.subject_id = ?")
            params.append(subject_id)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT t.*, COALESCE(s.name, 'General') AS subject_name
            FROM tasks t
            LEFT JOIN subjects s ON t.subject_id = s.id
            {where_sql}
            ORDER BY t.task_date ASC,
                     CASE t.priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END ASC,
                     t.is_completed ASC,
                     t.created_at ASC
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql, params).fetchall())

    def get_by_id(self, task_id: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return dict(row) if row else None

    def upsert(self, data: dict[str, Any]) -> dict[str, Any]:
        task_id = (data.get("id") or "").strip() or generate_id("task")
        title = (data.get("title") or "").strip()
        if not title:
            raise ValueError("Task title is required.")
        task_date = (data.get("task_date") or date.today().isoformat()).strip()
        priority = (data.get("priority") or "Medium").strip()
        if priority not in ("Low", "Medium", "High"):
            priority = "Medium"
        is_completed = 1 if str(data.get("is_completed", 0)).lower() in ("1", "true", "yes", "completed") else 0
        now = utc_now_iso()
        completed_at = data.get("completed_at") or (now if is_completed else None)
        subject_id = (data.get("subject_id") or "").strip() or None
        description = (data.get("description") or "").strip()
        reminder_time = (data.get("reminder_time") or "").strip()

        with self.db.transaction() as conn:
            existing = conn.execute("SELECT created_at FROM tasks WHERE id = ?", (task_id,)).fetchone()
            created_at = existing["created_at"] if existing else now
            conn.execute(
                """
                INSERT INTO tasks (
                    id, subject_id, title, description, task_date, priority,
                    is_completed, completed_at, reminder_time, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    subject_id = excluded.subject_id,
                    title = excluded.title,
                    description = excluded.description,
                    task_date = excluded.task_date,
                    priority = excluded.priority,
                    is_completed = excluded.is_completed,
                    completed_at = excluded.completed_at,
                    reminder_time = excluded.reminder_time,
                    updated_at = excluded.updated_at
                """,
                (
                    task_id,
                    subject_id,
                    title,
                    description,
                    task_date,
                    priority,
                    is_completed,
                    completed_at,
                    reminder_time,
                    created_at,
                    now,
                ),
            )
            record = {
                "id": task_id,
                "subject_id": subject_id,
                "title": title,
                "description": description,
                "task_date": task_date,
                "priority": priority,
                "is_completed": is_completed,
                "completed_at": completed_at,
                "reminder_time": reminder_time,
                "created_at": created_at,
                "updated_at": now,
            }
            self.db.enqueue_sync(conn, "tasks", task_id, "upsert", record)
            return record

    def set_completed(self, task_id: str, completed: bool) -> None:
        now = utc_now_iso()
        completed_at = now if completed else None
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE tasks SET is_completed = ?, completed_at = ?, updated_at = ? WHERE id = ?",
                (1 if completed else 0, completed_at, now, task_id),
            )
            self.db.enqueue_sync(
                conn,
                "tasks",
                task_id,
                "upsert",
                {"id": task_id, "is_completed": 1 if completed else 0, "completed_at": completed_at, "updated_at": now},
            )

    def delete(self, task_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            self.db.enqueue_sync(conn, "tasks", task_id, "delete", {"id": task_id})

    def count_today_summary(self, target_date: str | None = None) -> tuple[int, int]:
        today = target_date or date.today().isoformat()
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(CASE WHEN is_completed = 1 THEN 1 ELSE 0 END), 0) AS completed
                FROM tasks WHERE task_date = ?
                """,
                (today,),
            ).fetchone()
            return int(row["completed"]), int(row["total"])


class StudySessionRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def start_session(self, subject_id: str | None, notes: str = "") -> dict[str, Any]:
        session_id = generate_id("sess")
        now = utc_now_iso()
        today = date.today().isoformat()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO study_sessions (
                    id, subject_id, session_date, started_at, ended_at,
                    duration_seconds, status, notes, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, NULL, 0, 'active', ?, ?, ?)
                """,
                (session_id, subject_id or None, today, now, notes.strip(), now, now),
            )
            return {
                "id": session_id,
                "subject_id": subject_id or None,
                "session_date": today,
                "started_at": now,
                "duration_seconds": 0,
                "status": "active",
                "notes": notes.strip(),
            }

    def checkpoint_session(self, session_id: str, duration_seconds: int, status: str = "active") -> None:
        """Persist elapsed non-paused seconds safely so crashes never lose progress."""
        now = utc_now_iso()
        safe_seconds = max(0, int(duration_seconds))
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE study_sessions
                SET duration_seconds = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (safe_seconds, status, now, session_id),
            )

    def complete_session(self, session_id: str, duration_seconds: int, notes: str = "") -> None:
        now = utc_now_iso()
        safe_seconds = max(0, int(duration_seconds))
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE study_sessions
                SET duration_seconds = ?, ended_at = ?, status = 'completed', notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (safe_seconds, now, notes.strip(), now, session_id),
            )
            row = conn.execute("SELECT * FROM study_sessions WHERE id = ?", (session_id,)).fetchone()
            if row:
                self.db.enqueue_sync(conn, "study_sessions", session_id, "upsert", dict(row))

    def recover_interrupted_sessions(self) -> int:
        """Convert any active/paused sessions left from an unexpected shutdown into interrupted."""
        now = utc_now_iso()
        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                UPDATE study_sessions
                SET status = CASE WHEN duration_seconds > 0 THEN 'completed' ELSE 'interrupted' END,
                    ended_at = COALESCE(ended_at, ?),
                    updated_at = ?
                WHERE status IN ('active', 'paused')
                """,
                (now, now),
            )
            return cur.rowcount

    def list_between(self, start_date: str, end_date: str) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT ss.*, COALESCE(s.name, 'General') AS subject_name
                FROM study_sessions ss
                LEFT JOIN subjects s ON ss.subject_id = s.id
                WHERE ss.session_date BETWEEN ? AND ?
                  AND ss.status = 'completed'
                ORDER BY ss.session_date DESC, ss.started_at DESC
                """,
                (start_date, end_date),
            ).fetchall()
            return _rows_to_dicts(rows)

    def get_weekly_summary(self, reference_date: date | None = None) -> dict[str, Any]:
        ref = reference_date or date.today()
        monday = ref - timedelta(days=ref.weekday())
        sunday = monday + timedelta(days=6)
        sessions = self.list_between(monday.isoformat(), sunday.isoformat())

        by_subject: dict[str, int] = {}
        by_day: dict[str, int] = {(monday + timedelta(days=i)).isoformat(): 0 for i in range(7)}
        total_seconds = 0

        for sess in sessions:
            secs = int(sess["duration_seconds"] or 0)
            subj = str(sess["subject_name"])
            sdate = str(sess["session_date"])
            by_subject[subj] = by_subject.get(subj, 0) + secs
            if sdate in by_day:
                by_day[sdate] += secs
            total_seconds += secs

        return {
            "week_start": monday.isoformat(),
            "week_end": sunday.isoformat(),
            "total_seconds": total_seconds,
            "by_subject": by_subject,
            "by_day": by_day,
            "sessions": sessions,
        }


class ClassRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_all(self) -> list[dict[str, Any]]:
        sql = """
            SELECT c.*, COALESCE(s.name, 'General') AS subject_name
            FROM classes c
            LEFT JOIN subjects s ON c.subject_id = s.id
            WHERE c.is_active = 1
            ORDER BY
                CASE c.day_of_week
                    WHEN 'Monday' THEN 1
                    WHEN 'Tuesday' THEN 2
                    WHEN 'Wednesday' THEN 3
                    WHEN 'Thursday' THEN 4
                    WHEN 'Friday' THEN 5
                    WHEN 'Saturday' THEN 6
                    WHEN 'Sunday' THEN 7
                    ELSE 8
                END ASC,
                c.start_time ASC
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql).fetchall())

    def get_by_id(self, class_id: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
            return dict(row) if row else None

    def upsert(self, data: dict[str, Any]) -> dict[str, Any]:
        cid = (data.get("id") or "").strip() or generate_id("cls")
        class_name = (data.get("class_name") or "").strip()
        if not class_name:
            raise ValueError("Class name is required.")
        now = utc_now_iso()
        subject_id = (data.get("subject_id") or "").strip() or None
        teacher_name = (data.get("teacher_name") or "").strip()
        day_of_week = (data.get("day_of_week") or "Monday").strip()
        start_time = (data.get("start_time") or "08:00").strip()
        end_time = (data.get("end_time") or "10:00").strip()
        meeting_url = (data.get("meeting_url") or "").strip()
        try:
            reminder_minutes = max(0, int(data.get("reminder_minutes", 15)))
        except (TypeError, ValueError):
            reminder_minutes = 15

        with self.db.transaction() as conn:
            existing = conn.execute("SELECT created_at FROM classes WHERE id = ?", (cid,)).fetchone()
            created_at = existing["created_at"] if existing else now
            conn.execute(
                """
                INSERT INTO classes (
                    id, class_name, subject_id, teacher_name, day_of_week,
                    start_time, end_time, meeting_url, reminder_minutes,
                    is_active, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    class_name = excluded.class_name,
                    subject_id = excluded.subject_id,
                    teacher_name = excluded.teacher_name,
                    day_of_week = excluded.day_of_week,
                    start_time = excluded.start_time,
                    end_time = excluded.end_time,
                    meeting_url = excluded.meeting_url,
                    reminder_minutes = excluded.reminder_minutes,
                    is_active = 1,
                    updated_at = excluded.updated_at
                """,
                (
                    cid,
                    class_name,
                    subject_id,
                    teacher_name,
                    day_of_week,
                    start_time,
                    end_time,
                    meeting_url,
                    reminder_minutes,
                    created_at,
                    now,
                ),
            )
            record = {
                "id": cid,
                "class_name": class_name,
                "subject_id": subject_id,
                "teacher_name": teacher_name,
                "day_of_week": day_of_week,
                "start_time": start_time,
                "end_time": end_time,
                "meeting_url": meeting_url,
                "reminder_minutes": reminder_minutes,
                "is_active": 1,
                "created_at": created_at,
                "updated_at": now,
            }
            self.db.enqueue_sync(conn, "classes", cid, "upsert", record)
            return record

    def delete(self, class_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM classes WHERE id = ?", (class_id,))
            self.db.enqueue_sync(conn, "classes", class_id, "delete", {"id": class_id})


class TimetableRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_all(self) -> list[dict[str, Any]]:
        sql = """
            SELECT tt.*, COALESCE(s.name, 'General') AS subject_name
            FROM timetable tt
            LEFT JOIN subjects s ON tt.subject_id = s.id
            ORDER BY
                CASE tt.day_of_week
                    WHEN 'Monday' THEN 1
                    WHEN 'Tuesday' THEN 2
                    WHEN 'Wednesday' THEN 3
                    WHEN 'Thursday' THEN 4
                    WHEN 'Friday' THEN 5
                    WHEN 'Saturday' THEN 6
                    WHEN 'Sunday' THEN 7
                    ELSE 8
                END ASC,
                tt.start_time ASC
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql).fetchall())

    def get_by_id(self, slot_id: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM timetable WHERE id = ?", (slot_id,)).fetchone()
            return dict(row) if row else None

    def upsert(self, data: dict[str, Any]) -> dict[str, Any]:
        slot_id = (data.get("id") or "").strip() or generate_id("tt")
        title = (data.get("title") or "").strip()
        if not title:
            raise ValueError("Timetable slot title is required.")
        now = utc_now_iso()
        subject_id = (data.get("subject_id") or "").strip() or None
        day_of_week = (data.get("day_of_week") or "Monday").strip()
        start_time = (data.get("start_time") or "06:00").strip()
        end_time = (data.get("end_time") or "08:00").strip()
        notes = (data.get("notes") or "").strip()

        with self.db.transaction() as conn:
            existing = conn.execute("SELECT created_at FROM timetable WHERE id = ?", (slot_id,)).fetchone()
            created_at = existing["created_at"] if existing else now
            conn.execute(
                """
                INSERT INTO timetable (
                    id, day_of_week, start_time, end_time, subject_id,
                    title, notes, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    day_of_week = excluded.day_of_week,
                    start_time = excluded.start_time,
                    end_time = excluded.end_time,
                    subject_id = excluded.subject_id,
                    title = excluded.title,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                (slot_id, day_of_week, start_time, end_time, subject_id, title, notes, created_at, now),
            )
            record = {
                "id": slot_id,
                "day_of_week": day_of_week,
                "start_time": start_time,
                "end_time": end_time,
                "subject_id": subject_id,
                "title": title,
                "notes": notes,
                "created_at": created_at,
                "updated_at": now,
            }
            self.db.enqueue_sync(conn, "timetable", slot_id, "upsert", record)
            return record

    def delete(self, slot_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM timetable WHERE id = ?", (slot_id,))
            self.db.enqueue_sync(conn, "timetable", slot_id, "delete", {"id": slot_id})


class PaperRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_papers(
        self,
        category: str,
        subject_id: str | None = None,
        status: str | None = None,
        search: str = "",
    ) -> list[dict[str, Any]]:
        if category not in ("past", "teacher"):
            raise ValueError("Paper category must be 'past' or 'teacher'.")
        clauses = ["p.category = ?"]
        params: list[Any] = [category]

        if subject_id:
            clauses.append("p.subject_id = ?")
            params.append(subject_id)
        if status and status != "All":
            clauses.append("p.status = ?")
            params.append(status)
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(p.paper_name LIKE ? OR p.teacher_name LIKE ? OR p.notes LIKE ?)")
            params.extend([like, like, like])

        sql = f"""
            SELECT p.*, COALESCE(s.name, 'General') AS subject_name
            FROM papers p
            LEFT JOIN subjects s ON p.subject_id = s.id
            WHERE {' AND '.join(clauses)}
            ORDER BY COALESCE(p.year, 0) DESC, p.date_received DESC, p.paper_name ASC
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql, params).fetchall())

    def get_by_id(self, paper_id: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM papers WHERE id = ?", (paper_id,)).fetchone()
            return dict(row) if row else None

    def upsert(self, data: dict[str, Any]) -> dict[str, Any]:
        pid = (data.get("id") or "").strip() or generate_id("pap")
        category = (data.get("category") or "past").strip().lower()
        if category not in ("past", "teacher"):
            raise ValueError("Paper category must be 'past' or 'teacher'.")
        paper_name = (data.get("paper_name") or "").strip()
        if not paper_name:
            raise ValueError("Paper name is required.")
        status = (data.get("status") or "Not Started").strip()
        if status not in ("Not Started", "In Progress", "Completed"):
            status = "Not Started"
        raw_year = data.get("year")
        year = int(raw_year) if raw_year not in (None, "", "None") else None
        raw_marks = data.get("marks_obtained")
        marks = float(raw_marks) if raw_marks not in (None, "", "None") else None
        subject_id = (data.get("subject_id") or "").strip() or None
        paper_number = (data.get("paper_number") or "").strip()
        teacher_name = (data.get("teacher_name") or "").strip()
        date_received = (data.get("date_received") or "").strip()
        pdf_path = (data.get("pdf_path") or "").strip()
        notes = (data.get("notes") or "").strip()
        now = utc_now_iso()

        with self.db.transaction() as conn:
            existing = conn.execute("SELECT created_at FROM papers WHERE id = ?", (pid,)).fetchone()
            created_at = existing["created_at"] if existing else now
            conn.execute(
                """
                INSERT INTO papers (
                    id, category, subject_id, paper_name, year, paper_number,
                    teacher_name, date_received, pdf_path, status, marks_obtained,
                    notes, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    category = excluded.category,
                    subject_id = excluded.subject_id,
                    paper_name = excluded.paper_name,
                    year = excluded.year,
                    paper_number = excluded.paper_number,
                    teacher_name = excluded.teacher_name,
                    date_received = excluded.date_received,
                    pdf_path = excluded.pdf_path,
                    status = excluded.status,
                    marks_obtained = excluded.marks_obtained,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                (
                    pid,
                    category,
                    subject_id,
                    paper_name,
                    year,
                    paper_number,
                    teacher_name,
                    date_received,
                    pdf_path,
                    status,
                    marks,
                    notes,
                    created_at,
                    now,
                ),
            )
            record = {
                "id": pid,
                "category": category,
                "subject_id": subject_id,
                "paper_name": paper_name,
                "year": year,
                "paper_number": paper_number,
                "teacher_name": teacher_name,
                "date_received": date_received,
                "pdf_path": pdf_path,
                "status": status,
                "marks_obtained": marks,
                "notes": notes,
                "created_at": created_at,
                "updated_at": now,
            }
            self.db.enqueue_sync(conn, "papers", pid, "upsert", record)
            return record

    def delete(self, paper_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM papers WHERE id = ?", (paper_id,))
            self.db.enqueue_sync(conn, "papers", paper_id, "delete", {"id": paper_id})


class ReminderRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_due(self, now_iso: str) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT * FROM reminders
                WHERE is_enabled = 1 AND is_notified = 0 AND trigger_at <= ?
                ORDER BY trigger_at ASC
                """,
                (now_iso,),
            ).fetchall()
            return _rows_to_dicts(rows)

    def mark_notified(self, reminder_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE reminders SET is_notified = 1, updated_at = ? WHERE id = ?",
                (utc_now_iso(), reminder_id),
            )

    def upsert(self, data: dict[str, Any]) -> dict[str, Any]:
        rid = (data.get("id") or "").strip() or generate_id("rem")
        now = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute("SELECT created_at FROM reminders WHERE id = ?", (rid,)).fetchone()
            created_at = existing["created_at"] if existing else now
            conn.execute(
                """
                INSERT INTO reminders (
                    id, reminder_type, reference_id, title, message,
                    trigger_at, is_notified, is_enabled, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    reminder_type = excluded.reminder_type,
                    reference_id = excluded.reference_id,
                    title = excluded.title,
                    message = excluded.message,
                    trigger_at = excluded.trigger_at,
                    is_notified = excluded.is_notified,
                    is_enabled = excluded.is_enabled,
                    updated_at = excluded.updated_at
                """,
                (
                    rid,
                    data.get("reminder_type", "custom"),
                    data.get("reference_id", ""),
                    data.get("title", "Study Reminder"),
                    data.get("message", ""),
                    data.get("trigger_at", now),
                    int(data.get("is_notified", 0)),
                    int(data.get("is_enabled", 1)),
                    created_at,
                    now,
                ),
            )
            record = {**data, "id": rid, "created_at": created_at, "updated_at": now}
            self.db.enqueue_sync(conn, "reminders", rid, "upsert", record)
            return record


class SettingsRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get(self, key: str, default: str = "") -> str:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set(self, key: str, value: str) -> None:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, str(value), now),
            )

    def all(self) -> dict[str, str]:
        with self.db.transaction() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            return {str(r["key"]): str(r["value"]) for r in rows}


class SyncQueueRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_pending(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM sync_queue WHERE status = 'pending' ORDER BY created_at ASC LIMIT ?",
                (limit,),
            ).fetchall()
            return _rows_to_dicts(rows)

    def count_pending(self) -> int:
        with self.db.transaction() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM sync_queue WHERE status = 'pending'").fetchone()[0])

    def mark_synced(self, queue_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE sync_queue SET status = 'synced', last_error = '', updated_at = ? WHERE id = ?",
                (utc_now_iso(), queue_id),
            )

    def mark_failed(self, queue_id: str, error_message: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE sync_queue
                SET status = 'failed', retry_count = retry_count + 1, last_error = ?, updated_at = ?
                WHERE id = ?
                """,
                (error_message[:500], utc_now_iso(), queue_id),
            )


class TaskTemplateRepository:
    """Reusable preset task templates for one-click daily task addition."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_all(self) -> list[dict[str, Any]]:
        sql = """
            SELECT tt.*, COALESCE(s.name, 'General') AS subject_name
            FROM task_templates tt
            LEFT JOIN subjects s ON tt.subject_id = s.id
            ORDER BY tt.sort_order ASC, tt.title ASC
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql).fetchall())

    def create(
        self,
        title: str,
        subject_id: str | None = None,
        description: str = "",
        priority: str = "Medium",
        reminder_time: str = "",
    ) -> dict[str, Any]:
        clean = title.strip()
        if not clean:
            raise ValueError("Template title is required.")
        if priority not in ("Low", "Medium", "High"):
            priority = "Medium"
        tid = generate_id("tpl")
        now = utc_now_iso()
        with self.db.transaction() as conn:
            order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM task_templates").fetchone()[0]
            conn.execute(
                """
                INSERT INTO task_templates (
                    id, subject_id, title, description, priority,
                    reminder_time, sort_order, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (tid, subject_id or None, clean, description.strip(), priority, reminder_time.strip(), order, now, now),
            )
            return {
                "id": tid,
                "subject_id": subject_id or None,
                "title": clean,
                "description": description.strip(),
                "priority": priority,
                "reminder_time": reminder_time.strip(),
                "sort_order": order,
            }

    def delete(self, template_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM task_templates WHERE id = ?", (template_id,))

    def add_to_today(self, template_id: str, tasks_repo: TaskRepository, target_date: str | None = None) -> dict[str, Any]:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM task_templates WHERE id = ?", (template_id,)).fetchone()
            if not row:
                raise ValueError(f"Task template not found: {template_id}")
            tpl = dict(row)
        return tasks_repo.upsert(
            {
                "title": tpl["title"],
                "subject_id": tpl.get("subject_id"),
                "description": tpl.get("description", ""),
                "task_date": target_date or date.today().isoformat(),
                "priority": tpl.get("priority", "Medium"),
                "reminder_time": tpl.get("reminder_time", ""),
                "is_completed": 0,
            }
        )


class CalendarEventRepository:
    """Repository for calendar events synced with Google Calendar."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_between(self, start_date: str, end_date: str) -> list[dict[str, Any]]:
        sql = """
            SELECT ce.*, COALESCE(s.name, 'General') AS subject_name
            FROM calendar_events ce
            LEFT JOIN subjects s ON ce.subject_id = s.id
            WHERE ce.event_date BETWEEN ? AND ?
            ORDER BY ce.event_date ASC, ce.start_time ASC
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql, (start_date, end_date)).fetchall())

    def list_upcoming(self, from_date: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
        ref = from_date or date.today().isoformat()
        sql = """
            SELECT ce.*, COALESCE(s.name, 'General') AS subject_name
            FROM calendar_events ce
            LEFT JOIN subjects s ON ce.subject_id = s.id
            WHERE ce.event_date >= ?
            ORDER BY ce.event_date ASC, ce.start_time ASC
            LIMIT ?
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql, (ref, limit)).fetchall())

    def list_all(self) -> list[dict[str, Any]]:
        sql = """
            SELECT ce.*, COALESCE(s.name, 'General') AS subject_name
            FROM calendar_events ce
            LEFT JOIN subjects s ON ce.subject_id = s.id
            ORDER BY ce.event_date ASC, ce.start_time ASC
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql).fetchall())

    def get_by_id(self, event_id: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT ce.*, COALESCE(s.name, 'General') AS subject_name
                FROM calendar_events ce
                LEFT JOIN subjects s ON ce.subject_id = s.id
                WHERE ce.id = ?
                """,
                (event_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_by_source(self, source_kind: str, source_id: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM calendar_events WHERE source_kind = ? AND source_id = ?",
                (source_kind, source_id),
            ).fetchone()
            return dict(row) if row else None

    def upsert(self, data: dict[str, Any]) -> dict[str, Any]:
        eid = (data.get("id") or "").strip() or generate_id("evt")
        title = (data.get("title") or "").strip()
        if not title:
            raise ValueError("Event title is required.")
        event_type = (data.get("event_type") or "study").strip().lower()
        if event_type not in ("class", "study", "revision", "task", "other"):
            event_type = "study"
        event_date = (data.get("event_date") or date.today().isoformat()).strip()
        start_time = (data.get("start_time") or "09:00").strip()
        end_time = (data.get("end_time") or "10:00").strip()
        if end_time <= start_time:
            raise ValueError("End time must be after start time.")
        subject_id = (data.get("subject_id") or "").strip() or None
        description = (data.get("description") or "").strip()
        meeting_url = (data.get("meeting_url") or "").strip()
        recurrence_rule = (data.get("recurrence_rule") or "").strip()
        try:
            reminder_minutes = max(0, int(data.get("reminder_minutes", 15)))
        except (TypeError, ValueError):
            reminder_minutes = 15
        source_kind = (data.get("source_kind") or "manual").strip()
        source_id = (data.get("source_id") or "").strip()
        google_event_id = (data.get("google_event_id") or "").strip()
        google_calendar_id = (data.get("google_calendar_id") or "primary").strip() or "primary"
        sync_status = (data.get("sync_status") or "local").strip()
        if sync_status not in ("local", "pending", "synced", "error"):
            sync_status = "local"
        last_synced_at = (data.get("last_synced_at") or "").strip()
        now = utc_now_iso()

        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT created_at, google_event_id, last_synced_at FROM calendar_events WHERE id = ?",
                (eid,),
            ).fetchone()
            created_at = existing["created_at"] if existing else now
            if existing and not google_event_id:
                google_event_id = str(existing["google_event_id"] or "")
            if existing and not last_synced_at:
                last_synced_at = str(existing["last_synced_at"] or "")

            conn.execute(
                """
                INSERT INTO calendar_events (
                    id, title, event_type, subject_id, event_date, start_time, end_time,
                    description, meeting_url, recurrence_rule, reminder_minutes,
                    source_kind, source_id, google_event_id, google_calendar_id,
                    sync_status, last_synced_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    event_type = excluded.event_type,
                    subject_id = excluded.subject_id,
                    event_date = excluded.event_date,
                    start_time = excluded.start_time,
                    end_time = excluded.end_time,
                    description = excluded.description,
                    meeting_url = excluded.meeting_url,
                    recurrence_rule = excluded.recurrence_rule,
                    reminder_minutes = excluded.reminder_minutes,
                    source_kind = excluded.source_kind,
                    source_id = excluded.source_id,
                    google_event_id = excluded.google_event_id,
                    google_calendar_id = excluded.google_calendar_id,
                    sync_status = excluded.sync_status,
                    last_synced_at = excluded.last_synced_at,
                    updated_at = excluded.updated_at
                """,
                (
                    eid,
                    title,
                    event_type,
                    subject_id,
                    event_date,
                    start_time,
                    end_time,
                    description,
                    meeting_url,
                    recurrence_rule,
                    reminder_minutes,
                    source_kind,
                    source_id,
                    google_event_id,
                    google_calendar_id,
                    sync_status,
                    last_synced_at,
                    created_at,
                    now,
                ),
            )
            record = {
                "id": eid,
                "title": title,
                "event_type": event_type,
                "subject_id": subject_id,
                "event_date": event_date,
                "start_time": start_time,
                "end_time": end_time,
                "description": description,
                "meeting_url": meeting_url,
                "recurrence_rule": recurrence_rule,
                "reminder_minutes": reminder_minutes,
                "source_kind": source_kind,
                "source_id": source_id,
                "google_event_id": google_event_id,
                "google_calendar_id": google_calendar_id,
                "sync_status": sync_status,
                "last_synced_at": last_synced_at,
                "created_at": created_at,
                "updated_at": now,
            }
            self.db.enqueue_sync(conn, "calendar_events", eid, "upsert", record)
            return record

    def mark_synced(self, event_id: str, google_event_id: str, calendar_id: str = "primary") -> None:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE calendar_events
                SET google_event_id = ?, google_calendar_id = ?, sync_status = 'synced',
                    last_synced_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (google_event_id, calendar_id, now, now, event_id),
            )

    def mark_sync_status(self, event_id: str, status: str) -> None:
        if status not in ("local", "pending", "synced", "error"):
            return
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE calendar_events SET sync_status = ?, updated_at = ? WHERE id = ?",
                (status, utc_now_iso(), event_id),
            )

    def delete(self, event_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM calendar_events WHERE id = ?", (event_id,))
            self.db.enqueue_sync(conn, "calendar_events", event_id, "delete", {"id": event_id})


class GoogleSyncQueueRepository:
    """Persistent offline retry queue for Google Calendar API mutations."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def enqueue(
        self,
        entity_type: str,
        entity_id: str,
        operation: str,
        google_event_id: str = "",
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        import json as _json

        if operation not in ("upsert", "delete"):
            raise ValueError("operation must be 'upsert' or 'delete'")
        now = utc_now_iso()
        qid = generate_id("gq")
        with self.db.transaction() as conn:
            # Collapse older pending queue entries for the same entity so retries stay minimal.
            conn.execute(
                """
                DELETE FROM google_calendar_sync_queue
                WHERE entity_type = ? AND entity_id = ? AND status IN ('pending', 'failed')
                """,
                (entity_type, entity_id),
            )
            conn.execute(
                """
                INSERT INTO google_calendar_sync_queue (
                    id, entity_type, entity_id, operation, google_event_id,
                    payload_json, status, retry_count, last_error, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'pending', 0, '', ?, ?)
                """,
                (qid, entity_type, entity_id, operation, google_event_id or "", _json.dumps(payload or {}, ensure_ascii=False), now, now),
            )
            return {
                "id": qid,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "operation": operation,
                "google_event_id": google_event_id or "",
                "status": "pending",
            }

    def list_pending(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT * FROM google_calendar_sync_queue
                WHERE status IN ('pending', 'failed') AND retry_count < 5
                ORDER BY created_at ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return _rows_to_dicts(rows)

    def count_pending(self) -> int:
        with self.db.transaction() as conn:
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM google_calendar_sync_queue WHERE status IN ('pending', 'failed')"
                ).fetchone()[0]
            )

    def mark_synced(self, queue_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE google_calendar_sync_queue SET status = 'synced', last_error = '', updated_at = ? WHERE id = ?",
                (utc_now_iso(), queue_id),
            )

    def mark_failed(self, queue_id: str, error_message: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE google_calendar_sync_queue
                SET status = 'failed', retry_count = retry_count + 1, last_error = ?, updated_at = ?
                WHERE id = ?
                """,
                (error_message[:500], utc_now_iso(), queue_id),
            )

    def clear_synced(self) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM google_calendar_sync_queue WHERE status = 'synced'")

