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
        recording_url = (data.get("recording_url") or "").strip()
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
                    start_time, end_time, meeting_url, recording_url, reminder_minutes,
                    is_active, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    class_name = excluded.class_name,
                    subject_id = excluded.subject_id,
                    teacher_name = excluded.teacher_name,
                    day_of_week = excluded.day_of_week,
                    start_time = excluded.start_time,
                    end_time = excluded.end_time,
                    meeting_url = excluded.meeting_url,
                    recording_url = excluded.recording_url,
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
                    recording_url,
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
                "recording_url": recording_url,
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
        year: int | None = None,
    ) -> list[dict[str, Any]]:
        if category not in ("past", "teacher"):
            raise ValueError("Paper category must be 'past' or 'teacher'.")
        clauses = ["p.category = ?"]
        params: list[Any] = [category]

        if subject_id:
            clauses.append("p.subject_id = ?")
            params.append(subject_id)
        if year is not None:
            clauses.append("p.year = ?")
            params.append(int(year))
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


class QuestionRepository:
    """Repository for Past Paper Practice questions (2010-2026) with zero fake content."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def ensure_year_slots(
        self,
        subject_id: str,
        year: int,
        question_type: str,
        count: int,
    ) -> int:
        """Create blank numbered tracker slots (e.g. Q1..Q10 or Q1..Q50) without inventing fake questions."""
        if year < 2010 or year > 2026:
            raise ValueError("Year must be between 2010 and 2026.")
        if question_type not in ("short", "mcq", "structured"):
            raise ValueError("Invalid question type.")
        count = max(1, min(100, int(count)))
        now = utc_now_iso()
        inserted = 0
        with self.db.transaction() as conn:
            for qnum in range(1, count + 1):
                exists = conn.execute(
                    """
                    SELECT 1 FROM practice_questions
                    WHERE subject_id = ? AND year = ? AND question_type = ? AND question_number = ?
                    """,
                    (subject_id, year, question_type, qnum),
                ).fetchone()
                if exists:
                    continue
                qid = generate_id("q")
                conn.execute(
                    """
                    INSERT INTO practice_questions (
                        id, subject_id, year, question_type, question_number,
                        title, is_completed, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, '', 0, ?, ?)
                    """,
                    (qid, subject_id, year, question_type, qnum, now, now),
                )
                inserted += 1
        return inserted

    def list_questions(
        self,
        subject_id: str | None = None,
        year: int | None = None,
        question_type: str | None = None,
        search: str = "",
        completed_only: bool | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if subject_id:
            clauses.append("q.subject_id = ?")
            params.append(subject_id)
        if year is not None:
            clauses.append("q.year = ?")
            params.append(int(year))
        if question_type and question_type != "all":
            clauses.append("q.question_type = ?")
            params.append(question_type)
        if completed_only is True:
            clauses.append("q.is_completed = 1")
        elif completed_only is False:
            clauses.append("q.is_completed = 0")
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(q.title LIKE ? OR q.question_text LIKE ? OR q.notes LIKE ?)")
            params.extend([like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT q.*, COALESCE(s.name, 'General') AS subject_name,
                   COALESCE(s.color_hex, '#2563EB') AS subject_color
            FROM practice_questions q
            LEFT JOIN subjects s ON q.subject_id = s.id
            {where_sql}
            ORDER BY q.year DESC, q.subject_id ASC, q.question_type ASC, q.question_number ASC
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql, params).fetchall())

    def get_by_id(self, question_id: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT q.*, COALESCE(s.name, 'General') AS subject_name,
                       COALESCE(s.color_hex, '#2563EB') AS subject_color
                FROM practice_questions q
                LEFT JOIN subjects s ON q.subject_id = s.id
                WHERE q.id = ?
                """,
                (question_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_by_key(
        self, subject_id: str | None, year: int, question_type: str, question_number: int
    ) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT * FROM practice_questions
                WHERE subject_id IS ? AND year = ? AND question_type = ? AND question_number = ?
                """,
                (subject_id, int(year), question_type, int(question_number)),
            ).fetchone()
            return dict(row) if row else None

    def upsert(self, data: dict[str, Any]) -> dict[str, Any]:
        subject_id = (data.get("subject_id") or "").strip() or None
        year = int(data.get("year") or 2024)
        if year < 2010 or year > 2026:
            raise ValueError("Year must be between 2010 and 2026.")
        qtype = (data.get("question_type") or "short").strip().lower()
        if qtype not in ("short", "mcq", "structured"):
            raise ValueError("Question type must be 'short', 'mcq', or 'structured'.")
        qnum = max(1, int(data.get("question_number") or 1))
        qid = (data.get("id") or "").strip()
        now = utc_now_iso()
        is_completed = 1 if str(data.get("is_completed", 0)).lower() in ("1", "true", "yes", "completed") else 0
        completed_at = data.get("completed_at") or (now if is_completed else None)

        with self.db.transaction() as conn:
            if not qid:
                existing_key = conn.execute(
                    """
                    SELECT id, created_at FROM practice_questions
                    WHERE subject_id IS ? AND year = ? AND question_type = ? AND question_number = ?
                    """,
                    (subject_id, year, qtype, qnum),
                ).fetchone()
                qid = str(existing_key["id"]) if existing_key else generate_id("q")
                created_at = str(existing_key["created_at"]) if existing_key else now
            else:
                existing = conn.execute(
                    "SELECT created_at FROM practice_questions WHERE id = ?", (qid,)
                ).fetchone()
                created_at = str(existing["created_at"]) if existing else now

            prev_row = conn.execute(
                "SELECT is_completed FROM practice_questions WHERE id = ?", (qid,)
            ).fetchone()
            prev_completed = int(prev_row["is_completed"]) if prev_row else 0

            conn.execute(
                """
                INSERT INTO practice_questions (
                    id, subject_id, year, question_type, question_number,
                    title, question_text, option_a, option_b, option_c, option_d,
                    correct_answer, explanation, selected_answer, pdf_path, image_path,
                    is_completed, completed_at, notes, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    subject_id = excluded.subject_id,
                    year = excluded.year,
                    question_type = excluded.question_type,
                    question_number = excluded.question_number,
                    title = excluded.title,
                    question_text = excluded.question_text,
                    option_a = excluded.option_a,
                    option_b = excluded.option_b,
                    option_c = excluded.option_c,
                    option_d = excluded.option_d,
                    correct_answer = excluded.correct_answer,
                    explanation = excluded.explanation,
                    selected_answer = excluded.selected_answer,
                    pdf_path = excluded.pdf_path,
                    image_path = excluded.image_path,
                    is_completed = excluded.is_completed,
                    completed_at = excluded.completed_at,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                (
                    qid,
                    subject_id,
                    year,
                    qtype,
                    qnum,
                    (data.get("title") or "").strip(),
                    (data.get("question_text") or "").strip(),
                    (data.get("option_a") or "").strip(),
                    (data.get("option_b") or "").strip(),
                    (data.get("option_c") or "").strip(),
                    (data.get("option_d") or "").strip(),
                    (data.get("correct_answer") or "").strip().upper(),
                    (data.get("explanation") or "").strip(),
                    (data.get("selected_answer") or "").strip().upper(),
                    (data.get("pdf_path") or "").strip(),
                    (data.get("image_path") or "").strip(),
                    is_completed,
                    completed_at,
                    (data.get("notes") or "").strip(),
                    created_at,
                    now,
                ),
            )
            if is_completed and not prev_completed:
                conn.execute(
                    """
                    INSERT INTO practice_history (id, question_id, subject_id, year, question_type, event_date, completed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (generate_id("ph"), qid, subject_id, year, qtype, date.today().isoformat(), now),
                )
            elif not is_completed and prev_completed:
                conn.execute("DELETE FROM practice_history WHERE question_id = ?", (qid,))

            record = dict(
                conn.execute("SELECT * FROM practice_questions WHERE id = ?", (qid,)).fetchone()
            )
            self.db.enqueue_sync(conn, "practice_questions", qid, "upsert", record)
            return record

    def set_completed(self, question_id: str, completed: bool, event_date: str | None = None) -> None:
        now = utc_now_iso()
        target_date = event_date or date.today().isoformat()
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT subject_id, year, question_type, is_completed FROM practice_questions WHERE id = ?",
                (question_id,),
            ).fetchone()
            if not row:
                return
            conn.execute(
                """
                UPDATE practice_questions
                SET is_completed = ?, completed_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (1 if completed else 0, now if completed else None, now, question_id),
            )
            conn.execute(
                """
                UPDATE daily_practice_items
                SET is_completed = ?, completed_at = ?, updated_at = ?
                WHERE question_id = ? AND practice_date = ?
                """,
                (1 if completed else 0, now if completed else None, now, question_id, target_date),
            )
            if completed and not int(row["is_completed"]):
                conn.execute(
                    """
                    INSERT INTO practice_history (id, question_id, subject_id, year, question_type, event_date, completed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (generate_id("ph"), question_id, row["subject_id"], row["year"], row["question_type"], target_date, now),
                )
            elif not completed:
                conn.execute("DELETE FROM practice_history WHERE question_id = ?", (question_id,))

    def set_selected_answer(self, question_id: str, choice: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE practice_questions SET selected_answer = ?, updated_at = ? WHERE id = ?",
                ((choice or "").strip().upper(), utc_now_iso(), question_id),
            )

    def delete(self, question_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM practice_history WHERE question_id = ?", (question_id,))
            conn.execute("DELETE FROM practice_questions WHERE id = ?", (question_id,))
            self.db.enqueue_sync(conn, "practice_questions", question_id, "delete", {"id": question_id})

    def count_summary(self) -> dict[str, int]:
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(CASE WHEN is_completed = 1 THEN 1 ELSE 0 END), 0) AS completed
                FROM practice_questions
                """
            ).fetchone()
            return {"total": int(row["total"]), "completed": int(row["completed"])}

    def get_year_summary_map(self, subject_id: str, question_type: str) -> dict[int, tuple[int, int]]:
        """Return {year: (completed_count, target_count)} for fast year-grid badges."""
        from config import get_slot_count

        default_count = get_slot_count(subject_id, question_type)
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT year,
                       COALESCE(SUM(CASE WHEN is_completed = 1 THEN 1 ELSE 0 END), 0) AS done,
                       COALESCE(MAX(question_number), 0) AS max_num
                FROM practice_questions
                WHERE subject_id = ? AND question_type = ?
                GROUP BY year
                """,
                (subject_id, question_type),
            ).fetchall()
        out: dict[int, tuple[int, int]] = {}
        for r in rows:
            target = max(default_count, int(r["max_num"]))
            out[int(r["year"])] = (int(r["done"]), target)
        return out

    def toggle_number_slot(
        self,
        subject_id: str,
        year: int,
        question_type: str,
        question_number: int,
        completed: bool,
        event_date: str | None = None,
    ) -> dict[str, Any]:
        """Toggle a numbered box (auto-creating blank slot if missing) in a single click."""
        target_date = event_date or date.today().isoformat()
        now = utc_now_iso()
        qtype = (question_type or "short").strip().lower()
        qnum = max(1, int(question_number))
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT id, is_completed FROM practice_questions
                WHERE subject_id = ? AND year = ? AND question_type = ? AND question_number = ?
                """,
                (subject_id, int(year), qtype, qnum),
            ).fetchone()
            if not row:
                qid = generate_id("q")
                conn.execute(
                    """
                    INSERT INTO practice_questions (
                        id, subject_id, year, question_type, question_number,
                        title, question_text, option_a, option_b, option_c, option_d,
                        correct_answer, explanation, selected_answer, pdf_path, image_path,
                        is_completed, completed_at, notes, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, '', '', '', '', '', '', '', '', '', '', '', ?, ?, '', ?, ?)
                    """,
                    (qid, subject_id, int(year), qtype, qnum, 1 if completed else 0, now if completed else None, now, now),
                )
                prev_completed = 0
            else:
                qid = str(row["id"])
                prev_completed = int(row["is_completed"])
                conn.execute(
                    """
                    UPDATE practice_questions
                    SET is_completed = ?, completed_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (1 if completed else 0, now if completed else None, now, qid),
                )
            conn.execute(
                """
                UPDATE daily_practice_items
                SET is_completed = ?, completed_at = ?, updated_at = ?
                WHERE question_id = ? AND practice_date = ?
                """,
                (1 if completed else 0, now if completed else None, now, qid, target_date),
            )
            if completed and not prev_completed:
                conn.execute(
                    """
                    INSERT INTO practice_history (id, question_id, subject_id, year, question_type, event_date, completed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (generate_id("ph"), qid, subject_id, int(year), qtype, target_date, now),
                )
            elif not completed:
                conn.execute("DELETE FROM practice_history WHERE question_id = ?", (qid,))
            rec = dict(conn.execute("SELECT * FROM practice_questions WHERE id = ?", (qid,)).fetchone())
            return rec

    def bulk_set_completed(
        self,
        subject_id: str,
        year: int,
        question_type: str,
        count: int,
        completed: bool,
        event_date: str | None = None,
    ) -> None:
        """Ensure slots 1..count exist and mark all completed or uncompleted."""
        self.ensure_year_slots(subject_id, year, question_type, count)
        target_date = event_date or date.today().isoformat()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT id, is_completed FROM practice_questions
                WHERE subject_id = ? AND year = ? AND question_type = ? AND question_number <= ?
                """,
                (subject_id, int(year), question_type, int(count)),
            ).fetchall()
            for r in rows:
                qid = str(r["id"])
                prev = int(r["is_completed"])
                conn.execute(
                    "UPDATE practice_questions SET is_completed = ?, completed_at = ?, updated_at = ? WHERE id = ?",
                    (1 if completed else 0, now if completed else None, now, qid),
                )
                conn.execute(
                    "UPDATE daily_practice_items SET is_completed = ?, completed_at = ?, updated_at = ? WHERE question_id = ? AND practice_date = ?",
                    (1 if completed else 0, now if completed else None, now, qid, target_date),
                )
                if completed and not prev:
                    conn.execute(
                        """
                        INSERT INTO practice_history (id, question_id, subject_id, year, question_type, event_date, completed_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (generate_id("ph"), qid, subject_id, int(year), question_type, target_date, now),
                    )
                elif not completed:
                    conn.execute("DELETE FROM practice_history WHERE question_id = ?", (qid,))

    def get_practice_analysis(self, focus_date: str | None = None) -> dict[str, Any]:
        """Return subject-wise and year-wise done vs remaining analysis for Daily Practice."""
        from config import get_slot_count, get_subject_visual

        fdate = focus_date or date.today().isoformat()
        with self.db.transaction() as conn:
            q_rows = conn.execute(
                "SELECT id, subject_id, year, question_type, question_number, is_completed FROM practice_questions"
            ).fetchall()
            focus_rows = conn.execute(
                """
                SELECT q.subject_id, q.year, q.question_type
                FROM daily_practice_items dpi
                JOIN practice_questions q ON dpi.question_id = q.id
                WHERE dpi.practice_date = ?
                """,
                (fdate,),
            ).fetchall()
            subj_rows = conn.execute(
                "SELECT id, name FROM subjects WHERE is_active = 1 ORDER BY sort_order ASC"
            ).fetchall()

        focus_keys = {(str(r["subject_id"]), int(r["year"]), str(r["question_type"])) for r in focus_rows}
        groups: dict[tuple[str, int, str], dict[str, set[int]]] = {}
        for r in q_rows:
            key = (str(r["subject_id"]), int(r["year"]), str(r["question_type"]))
            g = groups.setdefault(key, {"done": set(), "all": set()})
            qnum = int(r["question_number"])
            g["all"].add(qnum)
            if int(r["is_completed"]):
                g["done"].add(qnum)

        by_paper_year: list[dict[str, Any]] = []
        for (sid, yr, qtype), g in groups.items():
            default_cnt = get_slot_count(sid, qtype)
            target_cnt = max(default_cnt, max(g["all"], default=0))
            done_nums = sorted(g["done"])
            rem_nums = [n for n in range(1, target_cnt + 1) if n not in g["done"]]
            done_cnt = len(done_nums)
            rem_cnt = max(0, target_cnt - done_cnt)
            vis = get_subject_visual(sid)
            by_paper_year.append(
                {
                    "subject_id": sid,
                    "subject_name": vis["short"],
                    "year": yr,
                    "question_type": qtype,
                    "target_count": target_cnt,
                    "completed_count": done_cnt,
                    "remaining_count": rem_cnt,
                    "pct": round((done_cnt / target_cnt) * 100) if target_cnt else 0,
                    "completed_numbers": done_nums,
                    "remaining_numbers": rem_nums,
                    "in_selected_date": (sid, yr, qtype) in focus_keys,
                }
            )

        by_paper_year.sort(
            key=lambda x: (not x["in_selected_date"], -x["year"], x["subject_name"], x["question_type"])
        )

        by_subject: list[dict[str, Any]] = []
        for s in subj_rows[:4]:
            sid = str(s["id"])
            vis = get_subject_visual(sid, str(s["name"]))
            s_rows = [r for r in by_paper_year if r["subject_id"] == sid]
            done_s = sum(r["completed_count"] for r in s_rows)
            tot_s = sum(r["target_count"] for r in s_rows)
            rem_s = max(0, tot_s - done_s)
            by_subject.append(
                {
                    "subject_id": sid,
                    "short": vis["short"],
                    "completed": done_s,
                    "total": tot_s,
                    "remaining": rem_s,
                    "pct": round((done_s / tot_s) * 100) if tot_s else 0,
                    "years_started": len({r["year"] for r in s_rows}),
                }
            )

        total_tracked = sum(r["target_count"] for r in by_paper_year)
        completed_total = sum(r["completed_count"] for r in by_paper_year)
        remaining_total = max(0, total_tracked - completed_total)
        return {
            "totals": {
                "completed": completed_total,
                "total_tracked": total_tracked,
                "remaining": remaining_total,
                "active_papers": len(by_paper_year),
                "pct": round((completed_total / total_tracked) * 100) if total_tracked else 0,
            },
            "by_subject": by_subject,
            "by_paper_year": by_paper_year,
        }


class DailyPracticeRepository:
    """Persistent daily practice checklists, smart subject distribution, and multi-day history."""

    DIST_KEYS = {
        "subj-pure-math": "daily_dist_pure",
        "subj-applied-math": "daily_dist_applied",
        "subj-physics": "daily_dist_physics",
        "subj-ict": "daily_dist_ict",
    }

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.settings = SettingsRepository(db)

    def get_target(self) -> int:
        try:
            return max(1, min(100, int(self.settings.get("daily_question_target", "15"))))
        except ValueError:
            return 15

    def get_distribution(self) -> dict[str, int]:
        defaults = {"subj-pure-math": 3, "subj-applied-math": 3, "subj-physics": 5, "subj-ict": 4}
        result: dict[str, int] = {}
        for sid, key in self.DIST_KEYS.items():
            try:
                result[sid] = max(0, min(50, int(self.settings.get(key, str(defaults[sid])))))
            except ValueError:
                result[sid] = defaults[sid]
        return result

    def set_target_and_distribution(self, target: int, dist: dict[str, int]) -> None:
        self.settings.set("daily_question_target", str(max(1, min(100, int(target)))))
        for sid, key in self.DIST_KEYS.items():
            if sid in dist:
                self.settings.set(key, str(max(0, min(50, int(dist[sid])))))

    def list_for_date(self, practice_date: str | None = None) -> list[dict[str, Any]]:
        target_date = practice_date or date.today().isoformat()
        sql = """
            SELECT dpi.id AS item_id, dpi.practice_date, dpi.sort_order,
                   dpi.is_completed AS daily_completed, dpi.completed_at AS daily_completed_at,
                   q.*, COALESCE(s.name, 'General') AS subject_name,
                   COALESCE(s.color_hex, '#2563EB') AS subject_color
            FROM daily_practice_items dpi
            JOIN practice_questions q ON dpi.question_id = q.id
            LEFT JOIN subjects s ON q.subject_id = s.id
            WHERE dpi.practice_date = ?
            ORDER BY dpi.sort_order ASC, dpi.created_at ASC
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql, (target_date,)).fetchall())

    def list_history_dates(self, limit: int = 30) -> list[dict[str, Any]]:
        sql = """
            SELECT practice_date,
                   COUNT(*) AS total,
                   COALESCE(SUM(CASE WHEN is_completed = 1 THEN 1 ELSE 0 END), 0) AS completed
            FROM daily_practice_items
            GROUP BY practice_date
            ORDER BY practice_date DESC
            LIMIT ?
        """
        with self.db.transaction() as conn:
            return _rows_to_dicts(conn.execute(sql, (limit,)).fetchall())

    def add_question(self, practice_date: str, question_id: str) -> bool:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            q_row = conn.execute(
                "SELECT id, subject_id, is_completed FROM practice_questions WHERE id = ?",
                (question_id,),
            ).fetchone()
            if not q_row:
                return False
            exists = conn.execute(
                "SELECT 1 FROM daily_practice_items WHERE practice_date = ? AND question_id = ?",
                (practice_date, question_id),
            ).fetchone()
            if exists:
                return False
            next_order = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM daily_practice_items WHERE practice_date = ?",
                (practice_date,),
            ).fetchone()[0]
            conn.execute(
                """
                INSERT INTO daily_practice_items (
                    id, practice_date, question_id, subject_id, sort_order,
                    is_completed, completed_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    generate_id("dpi"),
                    practice_date,
                    question_id,
                    q_row["subject_id"],
                    next_order,
                    int(q_row["is_completed"]),
                    now if int(q_row["is_completed"]) else None,
                    now,
                    now,
                ),
            )
            return True

    def remove_item(self, item_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM daily_practice_items WHERE id = ?", (item_id,))

    def set_item_completed(self, item_id: str, completed: bool) -> None:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            item = conn.execute(
                "SELECT practice_date, question_id, subject_id FROM daily_practice_items WHERE id = ?",
                (item_id,),
            ).fetchone()
            if not item:
                return
            qid = str(item["question_id"])
            pdate = str(item["practice_date"])
            conn.execute(
                "UPDATE daily_practice_items SET is_completed = ?, completed_at = ?, updated_at = ? WHERE id = ?",
                (1 if completed else 0, now if completed else None, now, item_id),
            )
            q_row = conn.execute(
                "SELECT subject_id, year, question_type, is_completed FROM practice_questions WHERE id = ?",
                (qid,),
            ).fetchone()
            if q_row:
                conn.execute(
                    "UPDATE practice_questions SET is_completed = ?, completed_at = ?, updated_at = ? WHERE id = ?",
                    (1 if completed else 0, now if completed else None, now, qid),
                )
                if completed and not int(q_row["is_completed"]):
                    conn.execute(
                        """
                        INSERT INTO practice_history (id, question_id, subject_id, year, question_type, event_date, completed_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (generate_id("ph"), qid, q_row["subject_id"], q_row["year"], q_row["question_type"], pdate, now),
                    )
                elif not completed:
                    conn.execute("DELETE FROM practice_history WHERE question_id = ?", (qid,))

    def generate_smart_checklist(
        self,
        practice_date: str | None = None,
        distribution: dict[str, int] | None = None,
        replace_uncompleted: bool = False,
    ) -> int:
        """Select uncompleted questions across all four subjects and varied years without duplicates."""
        target_date = practice_date or date.today().isoformat()
        dist = distribution or self.get_distribution()
        added = 0
        now = utc_now_iso()

        with self.db.transaction() as conn:
            if replace_uncompleted:
                conn.execute(
                    "DELETE FROM daily_practice_items WHERE practice_date = ? AND is_completed = 0",
                    (target_date,),
                )
            existing_rows = conn.execute(
                "SELECT question_id, subject_id FROM daily_practice_items WHERE practice_date = ?",
                (target_date,),
            ).fetchall()
            existing_qids = {str(r["question_id"]) for r in existing_rows}
            existing_by_subject: dict[str, int] = {}
            for r in existing_rows:
                r_sid = str(r["subject_id"])
                existing_by_subject[r_sid] = existing_by_subject.get(r_sid, 0) + 1
            next_order = int(
                conn.execute(
                    "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM daily_practice_items WHERE practice_date = ?",
                    (target_date,),
                ).fetchone()[0]
            )
            for sid, quota in dist.items():
                remaining = max(0, quota - existing_by_subject.get(sid, 0))
                if remaining <= 0:
                    continue
                # Prefer uncompleted questions spread across different years (most recent first per year)
                candidates = conn.execute(
                    """
                    SELECT id, year, question_number FROM practice_questions
                    WHERE subject_id = ? AND is_completed = 0
                    ORDER BY year DESC, question_number ASC
                    """,
                    (sid,),
                ).fetchall()
                chosen: list[str] = []
                # Round-robin across years so daily practice spans multiple past papers
                by_year: dict[int, list[str]] = {}
                for row in candidates:
                    qid = str(row["id"])
                    if qid in existing_qids:
                        continue
                    by_year.setdefault(int(row["year"]), []).append(qid)
                years = sorted(by_year.keys(), reverse=True)
                while len(chosen) < remaining and years:
                    next_years: list[int] = []
                    for yr in years:
                        if len(chosen) >= remaining:
                            break
                        bucket = by_year[yr]
                        if bucket:
                            chosen.append(bucket.pop(0))
                        if bucket:
                            next_years.append(yr)
                    years = next_years

                for qid in chosen:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO daily_practice_items (
                            id, practice_date, question_id, subject_id, sort_order,
                            is_completed, completed_at, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, 0, NULL, ?, ?)
                        """,
                        (generate_id("dpi"), target_date, qid, sid, next_order, now, now),
                    )
                    existing_qids.add(qid)
                    next_order += 1
                    added += 1
        return added


class AnalyticsRepository:
    """Real SQLite aggregations for all Dashboard & Analytics charts (zero demo numbers)."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_dashboard_metrics(self, reference_date: date | None = None) -> dict[str, Any]:
        from config import DAILY_QUESTION_BANK, SYLLABUS_TOTAL_QUESTIONS, get_subject_visual, get_years_for_subject

        ref = reference_date or date.today()
        today_str = ref.isoformat()
        monday = ref - timedelta(days=ref.weekday())
        sunday = monday + timedelta(days=6)
        month_start = ref - timedelta(days=29)

        valid_specs: dict[tuple[str, str], tuple[int, set[int], int]] = {}
        syllabus_targets_by_subj: dict[str, int] = {}
        for entry in DAILY_QUESTION_BANK:
            sid = str(entry["subject_id"])
            qt = str(entry["question_type"])
            per_yr = int(entry["per_year"])
            yrs = {int(y) for y in entry["years"]}  # type: ignore[union-attr]
            target = int(entry["target"])
            valid_specs[(sid, qt)] = (per_yr, yrs, target)
            syllabus_targets_by_subj[sid] = syllabus_targets_by_subj.get(sid, 0) + target

        with self.db.transaction() as conn:
            pq_rows = conn.execute(
                """
                SELECT id, subject_id, year, question_type, question_number, is_completed, completed_at
                FROM practice_questions
                """
            ).fetchall()
            sqt_rows = conn.execute(
                """
                SELECT subject_id, year, question_type, question_number, completed_date
                FROM syllabus_question_ticks
                WHERE is_completed = 1
                """
            ).fetchall()
            ph_rows = conn.execute(
                """
                SELECT question_id, subject_id, year, question_type, event_date
                FROM practice_history
                """
            ).fetchall()

            # Build lookup from practice_questions.id -> canonical key & track unkeyed/extra custom rows
            pq_id_to_key: dict[str, tuple[str, int, str, int]] = {}
            pq_completed_keys: set[tuple[str, int, str, int]] = set()
            pq_completed_dates: dict[tuple[str, int, str, int], str] = {}
            extra_total = 0
            extra_completed = 0
            extra_subj_total: dict[str, int] = {}
            extra_subj_done: dict[str, int] = {}
            extra_yr_total: dict[int, int] = {}
            extra_yr_done: dict[int, int] = {}

            for r in pq_rows:
                sid = str(r["subject_id"])
                yr = int(r["year"])
                qt = str(r["question_type"])
                qnum = int(r["question_number"])
                done = bool(int(r["is_completed"]))
                key = (sid, yr, qt, qnum)
                pq_id_to_key[str(r["id"])] = key
                spec = valid_specs.get((sid, qt))
                if spec and yr in spec[1] and 1 <= qnum <= spec[0]:
                    if done:
                        pq_completed_keys.add(key)
                        cat = str(r["completed_at"] or "")
                        if len(cat) >= 10 and cat[4] == "-" and cat[7] == "-":
                            pq_completed_dates[key] = cat[:10]
                else:
                    extra_total += 1
                    extra_subj_total[sid] = extra_subj_total.get(sid, 0) + 1
                    extra_yr_total[yr] = extra_yr_total.get(yr, 0) + 1
                    if done:
                        extra_completed += 1
                        extra_subj_done[sid] = extra_subj_done.get(sid, 0) + 1
                        extra_yr_done[yr] = extra_yr_done.get(yr, 0) + 1

            # Merge completed canonical syllabus questions across both trackers (zero double counting)
            merged_done_keys: set[tuple[str, int, str, int]] = set(pq_completed_keys)
            dated_key_map: dict[tuple[str, int, str, int], str] = dict(pq_completed_dates)

            for r in ph_rows:
                dt = str(r["event_date"] or "")
                if len(dt) == 10 and dt[4] == "-" and dt[7] == "-":
                    qkey = pq_id_to_key.get(str(r["question_id"]))
                    if qkey is not None:
                        spec = valid_specs.get((qkey[0], qkey[2]))
                        if spec and qkey[1] in spec[1] and 1 <= qkey[3] <= spec[0]:
                            dated_key_map[qkey] = dt

            for r in sqt_rows:
                sid = str(r["subject_id"])
                yr = int(r["year"])
                qt = str(r["question_type"])
                qnum = int(r["question_number"])
                spec = valid_specs.get((sid, qt))
                if not spec or yr not in spec[1] or not (1 <= qnum <= spec[0]):
                    continue
                key = (sid, yr, qt, qnum)
                merged_done_keys.add(key)
                dt = str(r["completed_date"] or "")
                if len(dt) == 10 and dt[4] == "-" and dt[7] == "-":
                    dated_key_map[key] = dt

            # Aggregate canonical totals per subject, bucket, year, and date
            done_by_bucket: dict[tuple[str, str], int] = {}
            done_by_subj: dict[str, int] = {}
            done_by_year: dict[int, int] = {}
            for sid, yr, qt, _qnum in merged_done_keys:
                done_by_bucket[(sid, qt)] = done_by_bucket.get((sid, qt), 0) + 1
                done_by_subj[sid] = done_by_subj.get(sid, 0) + 1
                done_by_year[yr] = done_by_year.get(yr, 0) + 1

            date_count_map: dict[str, int] = {}
            today_by_subj: dict[str, int] = {}
            for (sid, _yr, _qt, _qnum), dt in dated_key_map.items():
                date_count_map[dt] = date_count_map.get(dt, 0) + 1
                if dt == today_str:
                    today_by_subj[sid] = today_by_subj.get(sid, 0) + 1

            # Also include unkeyed practice_history dates if any custom rows were practiced
            for r in ph_rows:
                qkey = pq_id_to_key.get(str(r["question_id"]))
                if qkey is None or (valid_specs.get((qkey[0], qkey[2])) is None) or (
                    qkey[1] not in valid_specs[(qkey[0], qkey[2])][1]
                    or not (1 <= qkey[3] <= valid_specs[(qkey[0], qkey[2])][0])
                ):
                    dt = str(r["event_date"] or "")
                    if len(dt) == 10 and dt[4] == "-" and dt[7] == "-":
                        date_count_map[dt] = date_count_map.get(dt, 0) + 1
                        if dt == today_str:
                            sid = str(r["subject_id"])
                            today_by_subj[sid] = today_by_subj.get(sid, 0) + 1

            total_q = SYLLABUS_TOTAL_QUESTIONS + extra_total
            completed_q = len(merged_done_keys) + extra_completed

            # Today's daily practice checklist progress
            dp_row = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(CASE WHEN is_completed = 1 THEN 1 ELSE 0 END), 0) AS completed
                FROM daily_practice_items WHERE practice_date = ?
                """,
                (today_str,),
            ).fetchone()
            daily_target_row = conn.execute(
                "SELECT value FROM settings WHERE key = 'daily_question_target'"
            ).fetchone()
            daily_target = int(daily_target_row["value"]) if daily_target_row else 15

            today_completed = max(int(dp_row["completed"]), date_count_map.get(today_str, 0))
            today_total = max(int(dp_row["total"]), daily_target)

            # Papers completed
            papers_row = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END), 0) AS completed
                FROM papers
                """
            ).fetchone()
            papers_completed = int(papers_row["completed"])
            papers_total = int(papers_row["total"])

            # Total study hours from completed study sessions
            total_secs = int(
                conn.execute(
                    "SELECT COALESCE(SUM(duration_seconds), 0) FROM study_sessions WHERE status = 'completed'"
                ).fetchone()[0]
            )

            # A. Weekly Study Activity (questions completed Mon-Sun)
            day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            weekly_activity = [
                {
                    "date": (monday + timedelta(days=i)).isoformat(),
                    "label": day_labels[i],
                    "value": date_count_map.get((monday + timedelta(days=i)).isoformat(), 0),
                }
                for i in range(7)
            ]

            # B. Monthly Study Progress (last 30 days completed questions)
            monthly_progress = [
                {
                    "date": (month_start + timedelta(days=i)).isoformat(),
                    "label": (month_start + timedelta(days=i)).strftime("%d"),
                    "value": date_count_map.get((month_start + timedelta(days=i)).isoformat(), 0),
                }
                for i in range(30)
            ]

            # C. Subject-wise Performance (merged deduplicated totals)
            subj_rows = conn.execute(
                """
                SELECT id, name, color_hex
                FROM subjects
                WHERE is_active = 1
                ORDER BY sort_order ASC
                """
            ).fetchall()
            subject_performance = [
                {
                    "id": str(r["id"]),
                    "name": str(r["name"]),
                    "color": str(r["color_hex"] or "#2563EB"),
                    "total": syllabus_targets_by_subj.get(str(r["id"]), 0) + extra_subj_total.get(str(r["id"]), 0),
                    "completed": done_by_subj.get(str(r["id"]), 0) + extra_subj_done.get(str(r["id"]), 0),
                }
                for r in subj_rows
            ]

            # Structured Subject + Question Type analysis breakdown for Dashboard Question KPI section
            subj_analysis_order = ("subj-physics", "subj-ict", "subj-pure-math", "subj-applied-math")
            analysis_subjects: list[dict[str, Any]] = []
            for sid in subj_analysis_order:
                vis = get_subject_visual(sid)
                yrs = get_years_for_subject(sid)
                buckets = []
                s_done = 0
                s_target = 0
                for entry in DAILY_QUESTION_BANK:
                    if str(entry["subject_id"]) != sid:
                        continue
                    qt = str(entry["question_type"])
                    b_target = int(entry["target"])
                    b_done = done_by_bucket.get((sid, qt), 0)
                    b_rem = max(0, b_target - b_done)
                    s_done += b_done
                    s_target += b_target
                    buckets.append(
                        {
                            "question_type": qt,
                            "label": "Structured" if qt == "structured" else ("MCQ" if qt == "mcq" else "Short"),
                            "completed": b_done,
                            "target": b_target,
                            "remaining": b_rem,
                            "pct": round((b_done / b_target) * 100) if b_target else 0,
                        }
                    )
                s_rem = max(0, s_target - s_done)
                analysis_subjects.append(
                    {
                        "id": sid,
                        "name": vis["name"],
                        "short": vis["short"],
                        "color": vis["color"],
                        "years_label": f"{yrs[0]}–{yrs[-1]}",
                        "completed": s_done,
                        "target": s_target,
                        "remaining": s_rem,
                        "pct": round((s_done / s_target) * 100) if s_target else 0,
                        "today_count": today_by_subj.get(sid, 0),
                        "buckets": buckets,
                    }
                )

            question_analysis = {
                "total_questions": total_q,
                "completed": completed_q,
                "remaining": max(0, total_q - completed_q),
                "pct": round((completed_q / total_q) * 100) if total_q else 0,
                "today_completed": today_completed,
                "by_subject": analysis_subjects,
            }

            # E. Year-wise Past Paper Progress (2010-2026)
            yearly_progress = [
                {
                    "year": yr,
                    "label": str(yr)[2:],
                    "completed": done_by_year.get(yr, 0) + extra_yr_done.get(yr, 0),
                    "total": (74 if yr == 2010 else 128) + extra_yr_total.get(yr, 0),
                }
                for yr in range(2010, 2027)
            ]

            # F. Study Time Analytics (Daily last 7 days, Weekly last 6 weeks, Monthly last 6 months)
            time_daily_rows = conn.execute(
                """
                SELECT session_date, COALESCE(SUM(duration_seconds), 0) AS secs
                FROM study_sessions
                WHERE status = 'completed' AND session_date BETWEEN ? AND ?
                GROUP BY session_date
                """,
                (monday.isoformat(), sunday.isoformat()),
            ).fetchall()
            td_map = {str(r["session_date"]): int(r["secs"]) for r in time_daily_rows}
            study_time_daily = [
                {
                    "label": day_labels[i],
                    "date": (monday + timedelta(days=i)).isoformat(),
                    "hours": round(td_map.get((monday + timedelta(days=i)).isoformat(), 0) / 3600.0, 2),
                }
                for i in range(7)
            ]

            study_time_weekly = []
            for w in range(5, -1, -1):
                ws = monday - timedelta(days=w * 7)
                we = ws + timedelta(days=6)
                secs = int(
                    conn.execute(
                        """
                        SELECT COALESCE(SUM(duration_seconds), 0)
                        FROM study_sessions
                        WHERE status = 'completed' AND session_date BETWEEN ? AND ?
                        """,
                        (ws.isoformat(), we.isoformat()),
                    ).fetchone()[0]
                )
                study_time_weekly.append({"label": ws.strftime("%b %d"), "hours": round(secs / 3600.0, 2)})

            study_time_monthly = []
            for m_off in range(5, -1, -1):
                yr = ref.year
                mo = ref.month - m_off
                while mo <= 0:
                    mo += 12
                    yr -= 1
                prefix = f"{yr:04d}-{mo:02d}"
                secs = int(
                    conn.execute(
                        """
                        SELECT COALESCE(SUM(duration_seconds), 0)
                        FROM study_sessions
                        WHERE status = 'completed' AND session_date LIKE ?
                        """,
                        (f"{prefix}%",),
                    ).fetchone()[0]
                )
                study_time_monthly.append(
                    {"label": date(yr, mo, 1).strftime("%b"), "hours": round(secs / 3600.0, 2)}
                )

            best_daily = max(date_count_map.values()) if date_count_map else 0

        return {
            "total_questions": total_q,
            "completed_questions": completed_q,
            "today_completed": today_completed,
            "today_target": today_total,
            "daily_goal": daily_target,
            "papers_completed": papers_completed,
            "papers_total": papers_total,
            "total_study_hours": round(total_secs / 3600.0, 1),
            "question_analysis": question_analysis,
            "weekly_activity": weekly_activity,
            "monthly_progress": monthly_progress,
            "subject_performance": subject_performance,
            "yearly_progress": yearly_progress,
            "study_time_daily": study_time_daily,
            "study_time_weekly": study_time_weekly,
            "study_time_monthly": study_time_monthly,
            "active_question_dates": date_count_map,
            "best_daily_questions": best_daily,
            "weekly_questions_completed": sum(item["value"] for item in weekly_activity),
        }


class DailyQuestionBankRepository:
    """Year-wise numbered syllabus tick-box tracker (2,122 questions: ICT 2011-2026, others 2010-2026)."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _spec_for(subject_id: str, question_type: str) -> tuple[int, list[int], int]:
        from config import DAILY_QUESTION_BANK

        for entry in DAILY_QUESTION_BANK:
            if entry["subject_id"] == subject_id and entry["question_type"] == question_type:
                years = [int(y) for y in entry["years"]]  # type: ignore[union-attr]
                return int(entry["per_year"]), years, int(entry["target"])
        return 0, [], 0

    def _sync_daily_log_row(self, conn, log_date: str, subject_id: str, question_type: str) -> None:
        if not log_date or log_date == "previous":
            return
        now = utc_now_iso()
        cnt = int(
            conn.execute(
                """
                SELECT COUNT(*) FROM syllabus_question_ticks
                WHERE is_completed = 1 AND completed_date = ? AND subject_id = ? AND question_type = ?
                """,
                (log_date, subject_id, question_type),
            ).fetchone()[0]
        )
        if cnt <= 0:
            conn.execute(
                "DELETE FROM daily_question_logs WHERE log_date = ? AND subject_id = ? AND question_type = ?",
                (log_date, subject_id, question_type),
            )
            return
        existing = conn.execute(
            "SELECT id, created_at FROM daily_question_logs WHERE log_date = ? AND subject_id = ? AND question_type = ?",
            (log_date, subject_id, question_type),
        ).fetchone()
        did = str(existing["id"]) if existing else generate_id("dql")
        created_at = str(existing["created_at"]) if existing else now
        conn.execute(
            """
            INSERT INTO daily_question_logs (id, log_date, subject_id, question_type, count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(log_date, subject_id, question_type) DO UPDATE SET
                count = excluded.count,
                updated_at = excluded.updated_at
            """,
            (did, log_date, subject_id, question_type, cnt, created_at, now),
        )

    def get_overview(self, log_date: str | None = None) -> dict[str, Any]:
        from config import DAILY_QUESTION_BANK, SYLLABUS_TOTAL_QUESTIONS, get_subject_visual, get_years_for_subject

        target_date = (log_date or date.today().isoformat()).strip()
        with self.db.transaction() as conn:
            tick_rows = conn.execute(
                """
                SELECT subject_id, year, question_type, question_number, completed_date
                FROM syllabus_question_ticks
                WHERE is_completed = 1
                """
            ).fetchall()
            pq_rows = conn.execute(
                """
                SELECT id, subject_id, year, question_type, question_number, completed_at
                FROM practice_questions
                WHERE is_completed = 1
                """
            ).fetchall()
            ph_rows = conn.execute(
                """
                SELECT question_id, event_date
                FROM practice_history
                """
            ).fetchall()

        ph_date_by_qid = {
            str(r["question_id"]): str(r["event_date"])
            for r in ph_rows
            if len(str(r["event_date"] or "")) == 10
        }

        # Deduplicate completed questions across both syllabus_question_ticks & practice_questions
        merged_dates: dict[tuple[str, int, str, int], str] = {}
        for r in pq_rows:
            key = (str(r["subject_id"]), int(r["year"]), str(r["question_type"]), int(r["question_number"]))
            dt = ph_date_by_qid.get(str(r["id"]), "")
            if not dt:
                cat = str(r["completed_at"] or "")
                if len(cat) >= 10 and cat[4] == "-" and cat[7] == "-":
                    dt = cat[:10]
            merged_dates[key] = dt or "previous"

        for r in tick_rows:
            key = (str(r["subject_id"]), int(r["year"]), str(r["question_type"]), int(r["question_number"]))
            dt = str(r["completed_date"] or "")
            merged_dates[key] = dt or merged_dates.get(key, "previous")

        ticked_map: dict[tuple[str, int, str], set[int]] = {}
        date_counts: dict[tuple[str, str], int] = {}
        hist_rows_map: dict[tuple[str, str, str], int] = {}
        valid_specs = {
            (str(e["subject_id"]), str(e["question_type"])): (
                int(e["per_year"]),
                {int(y) for y in e["years"]},  # type: ignore[union-attr]
            )
            for e in DAILY_QUESTION_BANK
        }

        for (sid, yr, qt, qnum), dt in merged_dates.items():
            spec = valid_specs.get((sid, qt))
            if not spec or yr not in spec[1] or not (1 <= qnum <= spec[0]):
                continue
            ticked_map.setdefault((sid, yr, qt), set()).add(qnum)
            if dt == target_date:
                date_counts[(sid, qt)] = date_counts.get((sid, qt), 0) + 1
            if len(dt) == 10 and dt[4] == "-" and dt[7] == "-":
                hist_rows_map[(dt, sid, qt)] = hist_rows_map.get((dt, sid, qt), 0) + 1

        buckets: list[dict[str, Any]] = []
        by_subject: dict[str, dict[str, Any]] = {}
        total_completed = 0
        date_total = 0

        for entry in DAILY_QUESTION_BANK:
            sid = str(entry["subject_id"])
            qtype = str(entry["question_type"])
            per_year = int(entry["per_year"])
            years = [int(y) for y in entry["years"]]  # type: ignore[union-attr]
            target = int(entry["target"])

            year_ticks: dict[int, list[int]] = {}
            done = 0
            for yr in years:
                nums = sorted(n for n in ticked_map.get((sid, yr, qtype), set()) if 1 <= n <= per_year)
                year_ticks[yr] = nums
                done += len(nums)

            rem = max(0, target - done)
            today_cnt = date_counts.get((sid, qtype), 0)
            total_completed += done
            date_total += today_cnt
            vis = get_subject_visual(sid)
            bucket = {
                "subject_id": sid,
                "subject_name": vis["name"],
                "short": vis["short"],
                "question_type": qtype,
                "label": str(entry["label"]),
                "per_year": per_year,
                "years": years,
                "target": target,
                "completed": done,
                "remaining": rem,
                "pct": round((done / target) * 100) if target else 0,
                "date_count": today_cnt,
                "year_ticks": year_ticks,
            }
            buckets.append(bucket)
            subj_acc = by_subject.setdefault(
                sid,
                {
                    "subject_id": sid,
                    "name": vis["name"],
                    "short": vis["short"],
                    "years": get_years_for_subject(sid),
                    "completed": 0,
                    "target": 0,
                    "remaining": 0,
                    "date_count": 0,
                    "buckets": [],
                },
            )
            subj_acc["completed"] += done
            subj_acc["target"] += target
            subj_acc["remaining"] += rem
            subj_acc["date_count"] += today_cnt
            subj_acc["buckets"].append(bucket)

        for s in by_subject.values():
            s["pct"] = round((s["completed"] / s["target"]) * 100) if s["target"] else 0

        hist_by_date: dict[str, dict[str, Any]] = {}
        for (dt, sid, qt), cnt in sorted(hist_rows_map.items(), key=lambda item: item[0][0], reverse=True):
            day = hist_by_date.setdefault(
                dt,
                {
                    "date": dt,
                    "total": 0,
                    "physics_mcq": 0,
                    "physics_structured": 0,
                    "ict_mcq": 0,
                    "ict_structured": 0,
                    "pure_short": 0,
                    "applied_short": 0,
                },
            )
            day["total"] += cnt
            if sid == "subj-physics" and qt == "mcq":
                day["physics_mcq"] += cnt
            elif sid == "subj-physics" and qt == "structured":
                day["physics_structured"] += cnt
            elif sid == "subj-ict" and qt == "mcq":
                day["ict_mcq"] += cnt
            elif sid == "subj-ict" and qt == "structured":
                day["ict_structured"] += cnt
            elif sid == "subj-pure-math":
                day["pure_short"] += cnt
            elif sid == "subj-applied-math":
                day["applied_short"] += cnt

        return {
            "date": target_date,
            "total_target": SYLLABUS_TOTAL_QUESTIONS,
            "total_completed": total_completed,
            "total_remaining": max(0, SYLLABUS_TOTAL_QUESTIONS - total_completed),
            "pct": round((total_completed / SYLLABUS_TOTAL_QUESTIONS) * 100) if SYLLABUS_TOTAL_QUESTIONS else 0,
            "date_total": date_total,
            "buckets": buckets,
            "by_subject": list(by_subject.values()),
            "history": list(hist_by_date.values())[:14],
        }

    def toggle_tick(
        self,
        subject_id: str,
        year: int,
        question_type: str,
        question_number: int,
        completed: bool,
        log_date: str | None = None,
    ) -> None:
        per_year, years, _ = self._spec_for(subject_id, question_type)
        if per_year <= 0 or int(year) not in years or question_number < 1 or question_number > per_year:
            return
        dt = (log_date or date.today().isoformat()).strip()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            prev = conn.execute(
                """
                SELECT completed_date FROM syllabus_question_ticks
                WHERE subject_id = ? AND year = ? AND question_type = ? AND question_number = ?
                """,
                (subject_id, int(year), question_type, question_number),
            ).fetchone()
            prev_date = str(prev["completed_date"]) if prev else ""
            if completed:
                conn.execute(
                    """
                    INSERT INTO syllabus_question_ticks (
                        id, subject_id, year, question_type, question_number,
                        is_completed, completed_date, completed_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)
                    ON CONFLICT(subject_id, year, question_type, question_number) DO UPDATE SET
                        is_completed = 1,
                        completed_date = excluded.completed_date,
                        completed_at = excluded.completed_at,
                        updated_at = excluded.updated_at
                    """,
                    (generate_id("sqt"), subject_id, int(year), question_type, question_number, dt, now, now),
                )
                self._sync_daily_log_row(conn, dt, subject_id, question_type)
            else:
                conn.execute(
                    """
                    DELETE FROM syllabus_question_ticks
                    WHERE subject_id = ? AND year = ? AND question_type = ? AND question_number = ?
                    """,
                    (subject_id, int(year), question_type, question_number),
                )
                # Keep practice_questions & practice_history consistent when unticking
                pq_match = conn.execute(
                    """
                    SELECT id FROM practice_questions
                    WHERE subject_id = ? AND year = ? AND question_type = ? AND question_number = ?
                    """,
                    (subject_id, int(year), question_type, question_number),
                ).fetchall()
                for pq in pq_match:
                    qid = str(pq["id"])
                    conn.execute(
                        "UPDATE practice_questions SET is_completed = 0, completed_at = NULL, updated_at = ? WHERE id = ?",
                        (now, qid),
                    )
                    conn.execute("DELETE FROM practice_history WHERE question_id = ?", (qid,))
                if prev_date:
                    self._sync_daily_log_row(conn, prev_date, subject_id, question_type)

    def bulk_set_year(
        self,
        subject_id: str,
        year: int,
        question_type: str,
        completed: bool,
        log_date: str | None = None,
    ) -> None:
        per_year, years, _ = self._spec_for(subject_id, question_type)
        if per_year <= 0 or int(year) not in years:
            return
        dt = (log_date or date.today().isoformat()).strip()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            affected_dates: set[str] = {dt}
            rows = conn.execute(
                """
                SELECT question_number, completed_date FROM syllabus_question_ticks
                WHERE subject_id = ? AND year = ? AND question_type = ?
                """,
                (subject_id, int(year), question_type),
            ).fetchall()
            for r in rows:
                if r["completed_date"]:
                    affected_dates.add(str(r["completed_date"]))
            if completed:
                existing_done = {int(r["question_number"]) for r in rows}
                for num in range(1, per_year + 1):
                    if num in existing_done:
                        continue
                    conn.execute(
                        """
                        INSERT INTO syllabus_question_ticks (
                            id, subject_id, year, question_type, question_number,
                            is_completed, completed_date, completed_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)
                        ON CONFLICT(subject_id, year, question_type, question_number) DO UPDATE SET
                            is_completed = 1,
                            completed_date = excluded.completed_date,
                            completed_at = excluded.completed_at,
                            updated_at = excluded.updated_at
                        """,
                        (generate_id("sqt"), subject_id, int(year), question_type, num, dt, now, now),
                    )
            else:
                conn.execute(
                    """
                    DELETE FROM syllabus_question_ticks
                    WHERE subject_id = ? AND year = ? AND question_type = ?
                    """,
                    (subject_id, int(year), question_type),
                )
                pq_rows = conn.execute(
                    """
                    SELECT id FROM practice_questions
                    WHERE subject_id = ? AND year = ? AND question_type = ?
                    """,
                    (subject_id, int(year), question_type),
                ).fetchall()
                for pq in pq_rows:
                    qid = str(pq["id"])
                    conn.execute(
                        "UPDATE practice_questions SET is_completed = 0, completed_at = NULL, updated_at = ? WHERE id = ?",
                        (now, qid),
                    )
                    conn.execute("DELETE FROM practice_history WHERE question_id = ?", (qid,))
            for d_str in affected_dates:
                self._sync_daily_log_row(conn, d_str, subject_id, question_type)




