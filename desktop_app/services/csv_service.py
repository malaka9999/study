"""Comprehensive CSV Import & Export service with UTF-8 BOM (Sinhala safe).

Supports:
- Import: daily_tasks, online_classes, past_papers, teacher_papers, study_timetable
- Export: daily_tasks, online_classes, past_papers, teacher_papers,
          study_sessions, weekly_study_hours, all_records
- Two-phase workflow: preview_import() validates every row, detects duplicates
  and existing IDs, then apply_import() safely writes using Add New or Update mode.
- Never deletes existing records during import.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from config import DAYS_OF_WEEK, PAPER_STATUSES, TASK_PRIORITIES
from database.db import DatabaseManager, generate_id
from database.repositories import (
    ClassRepository,
    PaperRepository,
    QuestionRepository,
    StudySessionRepository,
    SubjectRepository,
    TaskRepository,
    TimetableRepository,
)

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}$")


ENTITY_SCHEMAS: dict[str, dict[str, Any]] = {
    "daily_tasks": {
        "label": "Daily Tasks",
        "columns": [
            "id",
            "title",
            "subject",
            "task_date",
            "priority",
            "is_completed",
            "description",
            "reminder_time",
        ],
        "required": ["title", "task_date"],
        "sample_rows": [
            {
                "id": "task-sample01",
                "title": "Differentiation practice set 04",
                "subject": "Pure Mathematics",
                "task_date": "2026-12-25",
                "priority": "High",
                "is_completed": "0",
                "description": "Complete questions 1-15 (ගැටළු 1-15 විසඳන්න)",
                "reminder_time": "17:00",
            },
            {
                "id": "",
                "title": "Mechanics revision notes",
                "subject": "Physics",
                "task_date": "2026-12-26",
                "priority": "Medium",
                "is_completed": "0",
                "description": "Review Newton's laws past paper MCQs",
                "reminder_time": "08:30",
            },
        ],
    },
    "online_classes": {
        "label": "Online Classes",
        "columns": [
            "id",
            "class_name",
            "subject",
            "teacher_name",
            "day_of_week",
            "start_time",
            "end_time",
            "meeting_url",
            "reminder_minutes",
        ],
        "required": ["class_name", "day_of_week", "start_time", "end_time"],
        "sample_rows": [
            {
                "id": "cls-sample01",
                "class_name": "Combined Maths Theory",
                "subject": "Pure Mathematics",
                "teacher_name": "Mr. Perera",
                "day_of_week": "Saturday",
                "start_time": "08:00",
                "end_time": "11:00",
                "meeting_url": "https://zoom.us/j/1234567890",
                "reminder_minutes": "15",
            }
        ],
    },
    "past_papers": {
        "label": "Past Papers",
        "columns": [
            "id",
            "subject",
            "year",
            "paper_name",
            "paper_number",
            "pdf_path",
            "status",
            "marks_obtained",
            "notes",
        ],
        "required": ["paper_name", "year"],
        "sample_rows": [
            {
                "id": "pap-past-2023-p1",
                "subject": "Physics",
                "year": "2023",
                "paper_name": "G.C.E. A/L Physics Past Paper",
                "paper_number": "Paper I (MCQ)",
                "pdf_path": "",
                "status": "Completed",
                "marks_obtained": "44",
                "notes": "Review optics Q32-Q35 (දෘෂ්ටි විද්‍යාව)",
            }
        ],
    },
    "teacher_papers": {
        "label": "Teacher Papers",
        "columns": [
            "id",
            "subject",
            "teacher_name",
            "paper_name",
            "date_received",
            "pdf_path",
            "status",
            "marks_obtained",
            "notes",
        ],
        "required": ["paper_name", "teacher_name"],
        "sample_rows": [
            {
                "id": "pap-tch-sample01",
                "subject": "ICT",
                "teacher_name": "Ms. Jayawardena",
                "paper_name": "Database Normalization Mock Paper",
                "date_received": "2026-12-20",
                "pdf_path": "",
                "status": "In Progress",
                "marks_obtained": "",
                "notes": "Finish ER diagram section",
            }
        ],
    },
    "study_timetable": {
        "label": "Study Timetable",
        "columns": [
            "id",
            "day_of_week",
            "start_time",
            "end_time",
            "subject",
            "title",
            "notes",
        ],
        "required": ["day_of_week", "start_time", "end_time", "title"],
        "sample_rows": [
            {
                "id": "tt-sample01",
                "day_of_week": "Monday",
                "start_time": "05:30",
                "end_time": "07:00",
                "subject": "Applied Mathematics",
                "title": "Statics morning drill",
                "notes": "2 structured questions",
            }
        ],
    },
    "practice_questions": {
        "label": "Past Paper Practice Questions",
        "columns": [
            "id",
            "subject",
            "year",
            "question_type",
            "question_number",
            "title",
            "question_text",
            "option_a",
            "option_b",
            "option_c",
            "option_d",
            "correct_answer",
            "explanation",
            "is_completed",
            "notes",
        ],
        "required": ["subject", "year", "question_type", "question_number"],
        "sample_rows": [
            {
                "id": "",
                "subject": "Physics",
                "year": "2024",
                "question_type": "mcq",
                "question_number": "1",
                "title": "Question 1 (replace with your own text)",
                "question_text": "",
                "option_a": "",
                "option_b": "",
                "option_c": "",
                "option_d": "",
                "correct_answer": "",
                "explanation": "",
                "is_completed": "0",
                "notes": "Add your own past-paper question details here",
            }
        ],
    },
}


@dataclass
class PreviewRow:
    row_number: int
    data: dict[str, str]
    action: str  # "new" | "update" | "duplicate" | "error"
    errors: list[str] = field(default_factory=list)
    existing_id: str = ""


@dataclass
class ImportPreview:
    entity_type: str
    file_path: str
    columns_found: list[str]
    missing_columns: list[str]
    rows: list[PreviewRow] = field(default_factory=list)

    @property
    def valid_count(self) -> int:
        return sum(1 for r in self.rows if r.action in ("new", "update"))

    @property
    def error_count(self) -> int:
        return sum(1 for r in self.rows if r.action == "error")

    @property
    def duplicate_count(self) -> int:
        return sum(1 for r in self.rows if r.action in ("duplicate", "update"))


@dataclass
class ImportSummary:
    entity_type: str
    inserted: int = 0
    updated: int = 0
    skipped_duplicates: int = 0
    skipped_errors: int = 0


def _valid_iso_date(value: str) -> bool:
    if not ISO_DATE_RE.match(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def _valid_time(value: str) -> bool:
    if not TIME_RE.match(value):
        return False
    try:
        datetime.strptime(value, "%H:%M")
        return True
    except ValueError:
        return False


class CsvService:
    """Validates, previews, imports, and exports CSV files with UTF-8 BOM encoding."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.subjects = SubjectRepository(db)
        self.tasks = TaskRepository(db)
        self.classes = ClassRepository(db)
        self.timetable = TimetableRepository(db)
        self.papers = PaperRepository(db)
        self.questions = QuestionRepository(db)
        self.sessions = StudySessionRepository(db)

    def _resolve_subject_id(self, name_or_id: str, create_if_missing: bool = False) -> str | None:
        clean = (name_or_id or "").strip()
        if not clean:
            return None
        by_id = self.subjects.get_by_id(clean)
        if by_id:
            return by_id["id"]
        by_name = self.subjects.get_by_name(clean)
        if by_name:
            return by_name["id"]
        if create_if_missing:
            created = self.subjects.create(clean)
            return created["id"]
        return None

    def _record_exists(self, entity_type: str, record_id: str) -> bool:
        if not record_id:
            return False
        if entity_type == "daily_tasks":
            return self.tasks.get_by_id(record_id) is not None
        if entity_type == "online_classes":
            return self.classes.get_by_id(record_id) is not None
        if entity_type in ("past_papers", "teacher_papers"):
            return self.papers.get_by_id(record_id) is not None
        if entity_type == "study_timetable":
            return self.timetable.get_by_id(record_id) is not None
        if entity_type == "practice_questions":
            return self.questions.get_by_id(record_id) is not None
        return False

    def preview_import(self, entity_type: str, file_path: Path | str) -> ImportPreview:
        if entity_type not in ENTITY_SCHEMAS:
            raise ValueError(f"Unsupported CSV import type: {entity_type}")

        schema = ENTITY_SCHEMAS[entity_type]
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"CSV file not found: {path}")

        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            headers = [h.strip() for h in (reader.fieldnames or []) if h]
            missing = [col for col in schema["required"] if col not in headers]
            preview = ImportPreview(
                entity_type=entity_type,
                file_path=str(path),
                columns_found=headers,
                missing_columns=missing,
            )

            seen_ids: set[str] = set()
            for row_num, raw_row in enumerate(reader, start=2):
                cleaned = {
                    k.strip(): (v or "").strip()
                    for k, v in raw_row.items()
                    if k is not None
                }
                if not any(cleaned.values()):
                    continue

                errors = self._validate_row(entity_type, cleaned, seen_ids)
                record_id = cleaned.get("id", "")
                if record_id:
                    seen_ids.add(record_id)

                existing_id = ""
                if record_id and self._record_exists(entity_type, record_id):
                    existing_id = record_id
                elif entity_type == "practice_questions" and not errors:
                    sid = self._resolve_subject_id(cleaned.get("subject", ""), create_if_missing=False)
                    if sid:
                        hit = self.questions.get_by_key(
                            sid,
                            int(cleaned.get("year") or 0),
                            cleaned.get("question_type", "").lower(),
                            int(cleaned.get("question_number") or 0),
                        )
                        if hit:
                            existing_id = str(hit["id"])

                if errors:
                    preview.rows.append(
                        PreviewRow(row_number=row_num, data=cleaned, action="error", errors=errors)
                    )
                elif existing_id:
                    preview.rows.append(
                        PreviewRow(
                            row_number=row_num,
                            data=cleaned,
                            action="update",
                            existing_id=existing_id,
                        )
                    )
                else:
                    preview.rows.append(
                        PreviewRow(row_number=row_num, data=cleaned, action="new")
                    )

        return preview

    def _validate_row(
        self, entity_type: str, row: dict[str, str], seen_ids: set[str]
    ) -> list[str]:
        errors: list[str] = []
        schema = ENTITY_SCHEMAS[entity_type]
        for req in schema["required"]:
            if not row.get(req):
                errors.append(f"Missing required field '{req}'")

        record_id = row.get("id", "")
        if record_id and record_id in seen_ids:
            errors.append(f"Duplicate ID '{record_id}' inside CSV file")

        if entity_type == "daily_tasks":
            if row.get("task_date") and not _valid_iso_date(row["task_date"]):
                errors.append("task_date must use YYYY-MM-DD")
            if row.get("priority") and row["priority"] not in TASK_PRIORITIES:
                errors.append(f"priority must be one of: {', '.join(TASK_PRIORITIES)}")
            if row.get("reminder_time") and not _valid_time(row["reminder_time"]):
                errors.append("reminder_time must use HH:MM (24-hour)")

        elif entity_type == "online_classes":
            if row.get("day_of_week") and row["day_of_week"] not in DAYS_OF_WEEK:
                errors.append("day_of_week must be a full weekday name (e.g., Monday)")
            if row.get("start_time") and not _valid_time(row["start_time"]):
                errors.append("start_time must use HH:MM")
            if row.get("end_time") and not _valid_time(row["end_time"]):
                errors.append("end_time must use HH:MM")
            if row.get("reminder_minutes"):
                try:
                    val = int(row["reminder_minutes"])
                    if val < 0:
                        errors.append("reminder_minutes cannot be negative")
                except ValueError:
                    errors.append("reminder_minutes must be a whole number")

        elif entity_type in ("past_papers", "teacher_papers"):
            if entity_type == "past_papers" and row.get("year"):
                try:
                    yr = int(row["year"])
                    if yr < 1970 or yr > 2100:
                        errors.append("year must be between 1970 and 2100")
                except ValueError:
                    errors.append("year must be a 4-digit integer")
            if entity_type == "teacher_papers" and row.get("date_received"):
                if not _valid_iso_date(row["date_received"]):
                    errors.append("date_received must use YYYY-MM-DD")
            if row.get("status") and row["status"] not in PAPER_STATUSES:
                errors.append(f"status must be one of: {', '.join(PAPER_STATUSES)}")
            if row.get("marks_obtained"):
                try:
                    marks = float(row["marks_obtained"])
                    if marks < 0 or marks > 100:
                        errors.append("marks_obtained must be between 0 and 100")
                except ValueError:
                    errors.append("marks_obtained must be a number")

        elif entity_type == "study_timetable":
            if row.get("day_of_week") and row["day_of_week"] not in DAYS_OF_WEEK:
                errors.append("day_of_week must be a full weekday name (e.g., Monday)")
            if row.get("start_time") and not _valid_time(row["start_time"]):
                errors.append("start_time must use HH:MM")
            if row.get("end_time") and not _valid_time(row["end_time"]):
                errors.append("end_time must use HH:MM")

        elif entity_type == "practice_questions":
            if row.get("year"):
                try:
                    yr = int(row["year"])
                    if yr < 2010 or yr > 2026:
                        errors.append("year must be between 2010 and 2026")
                except ValueError:
                    errors.append("year must be a 4-digit integer")
            if row.get("question_type") and row["question_type"].lower() not in ("short", "mcq", "structured"):
                errors.append("question_type must be short, mcq, or structured")
            if row.get("question_number"):
                try:
                    qn = int(row["question_number"])
                    if qn < 1 or qn > 200:
                        errors.append("question_number must be between 1 and 200")
                except ValueError:
                    errors.append("question_number must be an integer")
            if row.get("correct_answer") and row["question_type"].lower() == "mcq":
                if row["correct_answer"].upper() not in ("A", "B", "C", "D"):
                    errors.append("correct_answer for MCQ must be A, B, C, or D")

        return errors

    def apply_import(self, preview: ImportPreview, mode: str = "update") -> ImportSummary:
        """Apply validated preview rows safely without ever deleting existing records.

        mode:
          - "add_only": inserts new records and skips IDs that already exist.
          - "update": inserts new records and updates records whose ID matches.
        """
        if preview.missing_columns:
            raise ValueError(
                f"Cannot import. Missing required columns: {', '.join(preview.missing_columns)}"
            )
        if mode not in ("add_only", "update"):
            raise ValueError("Import mode must be 'add_only' or 'update'.")

        summary = ImportSummary(entity_type=preview.entity_type)

        for prow in preview.rows:
            if prow.action == "error":
                summary.skipped_errors += 1
                continue

            exists = prow.action == "update"
            if exists and mode == "add_only":
                summary.skipped_duplicates += 1
                continue

            row = prow.data
            subject_id = self._resolve_subject_id(row.get("subject", ""), create_if_missing=True)
            record_id = row.get("id") or ""

            if preview.entity_type == "daily_tasks":
                self.tasks.upsert(
                    {
                        "id": record_id or generate_id("task"),
                        "title": row.get("title", ""),
                        "subject_id": subject_id,
                        "task_date": row.get("task_date", date.today().isoformat()),
                        "priority": row.get("priority") or "Medium",
                        "is_completed": row.get("is_completed", "0"),
                        "description": row.get("description", ""),
                        "reminder_time": row.get("reminder_time", ""),
                    }
                )
            elif preview.entity_type == "online_classes":
                self.classes.upsert(
                    {
                        "id": record_id or generate_id("cls"),
                        "class_name": row.get("class_name", ""),
                        "subject_id": subject_id,
                        "teacher_name": row.get("teacher_name", ""),
                        "day_of_week": row.get("day_of_week", "Monday"),
                        "start_time": row.get("start_time", "08:00"),
                        "end_time": row.get("end_time", "10:00"),
                        "meeting_url": row.get("meeting_url", ""),
                        "reminder_minutes": row.get("reminder_minutes") or 15,
                    }
                )
            elif preview.entity_type == "past_papers":
                self.papers.upsert(
                    {
                        "id": record_id or generate_id("pap"),
                        "category": "past",
                        "subject_id": subject_id,
                        "year": row.get("year") or None,
                        "paper_name": row.get("paper_name", ""),
                        "paper_number": row.get("paper_number", ""),
                        "pdf_path": row.get("pdf_path", ""),
                        "status": row.get("status") or "Not Started",
                        "marks_obtained": row.get("marks_obtained") or None,
                        "notes": row.get("notes", ""),
                    }
                )
            elif preview.entity_type == "teacher_papers":
                self.papers.upsert(
                    {
                        "id": record_id or generate_id("pap"),
                        "category": "teacher",
                        "subject_id": subject_id,
                        "teacher_name": row.get("teacher_name", ""),
                        "paper_name": row.get("paper_name", ""),
                        "date_received": row.get("date_received", ""),
                        "pdf_path": row.get("pdf_path", ""),
                        "status": row.get("status") or "Not Started",
                        "marks_obtained": row.get("marks_obtained") or None,
                        "notes": row.get("notes", ""),
                    }
                )
            elif preview.entity_type == "study_timetable":
                self.timetable.upsert(
                    {
                        "id": record_id or generate_id("tt"),
                        "day_of_week": row.get("day_of_week", "Monday"),
                        "start_time": row.get("start_time", "06:00"),
                        "end_time": row.get("end_time", "08:00"),
                        "subject_id": subject_id,
                        "title": row.get("title", ""),
                        "notes": row.get("notes", ""),
                    }
                )
            elif preview.entity_type == "practice_questions":
                self.questions.upsert(
                    {
                        "id": prow.existing_id or record_id or "",
                        "subject_id": subject_id,
                        "year": int(row.get("year") or 2024),
                        "question_type": row.get("question_type", "short").lower(),
                        "question_number": int(row.get("question_number") or 1),
                        "title": row.get("title", ""),
                        "question_text": row.get("question_text", ""),
                        "option_a": row.get("option_a", ""),
                        "option_b": row.get("option_b", ""),
                        "option_c": row.get("option_c", ""),
                        "option_d": row.get("option_d", ""),
                        "correct_answer": row.get("correct_answer", ""),
                        "explanation": row.get("explanation", ""),
                        "is_completed": row.get("is_completed", "0"),
                        "notes": row.get("notes", ""),
                    }
                )

            if exists:
                summary.updated += 1
            else:
                summary.inserted += 1

        return summary

    def write_sample_template(self, entity_type: str, target_path: Path | str) -> Path:
        if entity_type not in ENTITY_SCHEMAS:
            raise ValueError(f"Unsupported template type: {entity_type}")
        schema = ENTITY_SCHEMAS[entity_type]
        path = Path(target_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=schema["columns"])
            writer.writeheader()
            for row in schema["sample_rows"]:
                writer.writerow(row)
        return path

    def export_data(
        self,
        export_type: str,
        target_path: Path | str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> int:
        """Export application records to UTF-8 with BOM CSV for full Excel + Sinhala support."""
        path = Path(target_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        rows: list[dict[str, Any]] = []
        fieldnames: list[str] = []

        if export_type == "daily_tasks":
            fieldnames = ENTITY_SCHEMAS["daily_tasks"]["columns"]
            for t in self.tasks.list_tasks("all"):
                if start_date and t["task_date"] < start_date:
                    continue
                if end_date and t["task_date"] > end_date:
                    continue
                rows.append(
                    {
                        "id": t["id"],
                        "title": t["title"],
                        "subject": t.get("subject_name", ""),
                        "task_date": t["task_date"],
                        "priority": t["priority"],
                        "is_completed": t["is_completed"],
                        "description": t["description"],
                        "reminder_time": t.get("reminder_time", ""),
                    }
                )
        elif export_type == "online_classes":
            fieldnames = ENTITY_SCHEMAS["online_classes"]["columns"]
            for c in self.classes.list_all():
                rows.append(
                    {
                        "id": c["id"],
                        "class_name": c["class_name"],
                        "subject": c.get("subject_name", ""),
                        "teacher_name": c["teacher_name"],
                        "day_of_week": c["day_of_week"],
                        "start_time": c["start_time"],
                        "end_time": c["end_time"],
                        "meeting_url": c["meeting_url"],
                        "reminder_minutes": c["reminder_minutes"],
                    }
                )
        elif export_type == "past_papers":
            fieldnames = ENTITY_SCHEMAS["past_papers"]["columns"]
            for p in self.papers.list_papers("past"):
                rows.append(
                    {
                        "id": p["id"],
                        "subject": p.get("subject_name", ""),
                        "year": p.get("year") or "",
                        "paper_name": p["paper_name"],
                        "paper_number": p["paper_number"],
                        "pdf_path": p["pdf_path"],
                        "status": p["status"],
                        "marks_obtained": "" if p.get("marks_obtained") is None else p["marks_obtained"],
                        "notes": p["notes"],
                    }
                )
        elif export_type == "teacher_papers":
            fieldnames = ENTITY_SCHEMAS["teacher_papers"]["columns"]
            for p in self.papers.list_papers("teacher"):
                if start_date and p.get("date_received") and p["date_received"] < start_date:
                    continue
                if end_date and p.get("date_received") and p["date_received"] > end_date:
                    continue
                rows.append(
                    {
                        "id": p["id"],
                        "subject": p.get("subject_name", ""),
                        "teacher_name": p["teacher_name"],
                        "paper_name": p["paper_name"],
                        "date_received": p.get("date_received", ""),
                        "pdf_path": p["pdf_path"],
                        "status": p["status"],
                        "marks_obtained": "" if p.get("marks_obtained") is None else p["marks_obtained"],
                        "notes": p["notes"],
                    }
                )
        elif export_type == "study_sessions":
            fieldnames = ["id", "session_date", "subject", "started_at", "ended_at", "duration_seconds", "duration_hours", "notes"]
            s_date = start_date or "1970-01-01"
            e_date = end_date or "2999-12-31"
            for ss in self.sessions.list_between(s_date, e_date):
                secs = int(ss["duration_seconds"] or 0)
                rows.append(
                    {
                        "id": ss["id"],
                        "session_date": ss["session_date"],
                        "subject": ss.get("subject_name", ""),
                        "started_at": ss["started_at"],
                        "ended_at": ss.get("ended_at", ""),
                        "duration_seconds": secs,
                        "duration_hours": f"{secs / 3600:.2f}",
                        "notes": ss.get("notes", ""),
                    }
                )
        elif export_type == "weekly_study_hours":
            fieldnames = ["week_start", "week_end", "subject", "hours", "seconds"]
            ref = date.fromisoformat(start_date) if start_date else date.today()
            summary = self.sessions.get_weekly_summary(ref)
            for subject, secs in summary["by_subject"].items():
                rows.append(
                    {
                        "week_start": summary["week_start"],
                        "week_end": summary["week_end"],
                        "subject": subject,
                        "hours": f"{secs / 3600:.2f}",
                        "seconds": secs,
                    }
                )
            rows.append(
                {
                    "week_start": summary["week_start"],
                    "week_end": summary["week_end"],
                    "subject": "TOTAL",
                    "hours": f"{summary['total_seconds'] / 3600:.2f}",
                    "seconds": summary["total_seconds"],
                }
            )
        elif export_type == "all_records":
            fieldnames = ["record_type", "id", "title_or_name", "subject", "date_or_day", "status_or_priority", "extra"]
            for t in self.tasks.list_tasks("all"):
                rows.append(
                    {
                        "record_type": "task",
                        "id": t["id"],
                        "title_or_name": t["title"],
                        "subject": t.get("subject_name", ""),
                        "date_or_day": t["task_date"],
                        "status_or_priority": f"{t['priority']} / {'Done' if t['is_completed'] else 'Open'}",
                        "extra": t["description"],
                    }
                )
            for c in self.classes.list_all():
                rows.append(
                    {
                        "record_type": "class",
                        "id": c["id"],
                        "title_or_name": c["class_name"],
                        "subject": c.get("subject_name", ""),
                        "date_or_day": f"{c['day_of_week']} {c['start_time']}-{c['end_time']}",
                        "status_or_priority": c["teacher_name"],
                        "extra": c["meeting_url"],
                    }
                )
            for cat in ("past", "teacher"):
                for p in self.papers.list_papers(cat):
                    rows.append(
                        {
                            "record_type": f"{cat}_paper",
                            "id": p["id"],
                            "title_or_name": p["paper_name"],
                            "subject": p.get("subject_name", ""),
                            "date_or_day": str(p.get("year") or p.get("date_received") or ""),
                            "status_or_priority": p["status"],
                            "extra": p["notes"],
                        }
                    )
            for tt in self.timetable.list_all():
                rows.append(
                    {
                        "record_type": "timetable",
                        "id": tt["id"],
                        "title_or_name": tt["title"],
                        "subject": tt.get("subject_name", ""),
                        "date_or_day": f"{tt['day_of_week']} {tt['start_time']}-{tt['end_time']}",
                        "status_or_priority": "Scheduled",
                        "extra": tt["notes"],
                    }
                )
        elif export_type == "practice_questions":
            fieldnames = ENTITY_SCHEMAS["practice_questions"]["columns"]
            for q in self.questions.list_questions():
                rows.append(
                    {
                        "id": q["id"],
                        "subject": q.get("subject_name", ""),
                        "year": q["year"],
                        "question_type": q["question_type"],
                        "question_number": q["question_number"],
                        "title": q.get("title", ""),
                        "question_text": q.get("question_text", ""),
                        "option_a": q.get("option_a", ""),
                        "option_b": q.get("option_b", ""),
                        "option_c": q.get("option_c", ""),
                        "option_d": q.get("option_d", ""),
                        "correct_answer": q.get("correct_answer", ""),
                        "explanation": q.get("explanation", ""),
                        "is_completed": q.get("is_completed", 0),
                        "notes": q.get("notes", ""),
                    }
                )
        else:
            raise ValueError(f"Unsupported CSV export type: {export_type}")

        with path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames, quoting=csv.QUOTE_MINIMAL)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
        return len(rows)

    @staticmethod
    def csv_string_with_bom(columns: list[str], rows: list[dict[str, Any]]) -> str:
        """Return a UTF-8 BOM CSV string suitable for Excel and Sinhala text."""
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
        return "\ufeff" + buf.getvalue()
