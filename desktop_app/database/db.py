"""Thread-safe SQLite database manager with WAL mode, pre-migration backups, and sync queues."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from config import (
    BACKUPS_DIR,
    DB_PATH,
    DEFAULT_EXAM_DATE,
    DEFAULT_HOME_WIDGETS,
    DEFAULT_LANGUAGE,
    DEFAULT_SUBJECTS,
    DEFAULT_THEME,
    GITHUB_REPO_NAME,
    GITHUB_REPO_OWNER,
)
from database.schema import COLUMN_MIGRATIONS, SCHEMA_STATEMENTS, SCHEMA_VERSION


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def generate_id(prefix: str) -> str:
    """Generate a collision-resistant unique identifier."""
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


class _ManagedConnection(sqlite3.Connection):
    """SQLite connection subclass that unregisters itself from DatabaseManager on close."""

    _on_close_cb: Callable[[sqlite3.Connection], None] | None = None

    def close(self) -> None:
        cb = getattr(self, "_on_close_cb", None)
        self._on_close_cb = None
        try:
            super().close()
        finally:
            if cb is not None:
                cb(self)


class DatabaseManager:
    """Manages SQLite connections, safe migrations, transactions, and sync queueing."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.last_migration_backup: Path | None = None
        self._conn_lock = threading.Lock()
        self._open_connections: set[sqlite3.Connection] = set()
        self.initialize()

    def _unregister_connection(self, conn: sqlite3.Connection) -> None:
        with self._conn_lock:
            self._open_connections.discard(conn)

    @property
    def open_connection_count(self) -> int:
        with self._conn_lock:
            return len(self._open_connections)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, factory=_ManagedConnection)
        conn._on_close_cb = self._unregister_connection
        with self._conn_lock:
            self._open_connections.add(conn)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        except Exception:
            conn.close()
            raise
        return conn

    def close(self) -> None:
        """Close any remaining open SQLite connections tracked by this DatabaseManager."""
        with self._conn_lock:
            remaining = list(self._open_connections)
            self._open_connections.clear()
        for conn in remaining:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def __enter__(self) -> DatabaseManager:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _table_columns(self, conn: sqlite3.Connection, table_name: str) -> set[str]:
        rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return {str(r["name"]) for r in rows}

    def _backup_before_migration(self) -> None:
        """Create a consistent SQLite backup before applying additive migrations to an existing DB."""
        if not self.db_path.exists() or self.db_path.stat().st_size == 0:
            return
        backup_dir = self.db_path.parent / "backups" if self.db_path != DB_PATH else BACKUPS_DIR
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = backup_dir / f"pre_migration_v{SCHEMA_VERSION}_{stamp}.db"
        src = sqlite3.connect(str(self.db_path), timeout=15.0)
        try:
            dst = sqlite3.connect(str(backup_path), timeout=15.0)
            try:
                src.backup(dst)
                self.last_migration_backup = backup_path
            finally:
                dst.close()
        finally:
            src.close()

    def _needs_migration(self, conn: sqlite3.Connection) -> bool:
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = 'schema_version'").fetchone()
            current_ver = int(row["value"]) if row else 1
            if current_ver < SCHEMA_VERSION:
                return True
        except sqlite3.OperationalError:
            return False

        for table, cols in COLUMN_MIGRATIONS.items():
            existing = self._table_columns(conn, table)
            if existing and any(col_name not in existing for col_name, _ in cols):
                return True
        return False

    def initialize(self) -> None:
        """Create/migrate all tables, indexes, default subjects, and default settings safely."""
        # Check if an existing database requires migration and take a safety backup first.
        if self.db_path.exists() and self.db_path.stat().st_size > 0:
            probe = self.connect()
            try:
                needs_mig = self._needs_migration(probe)
            finally:
                probe.close()
            if needs_mig:
                self._backup_before_migration()

        with self.transaction() as conn:
            # Upgrade v5 syllabus_question_ticks (missing year column) cleanly before applying v6 statements
            sqt_cols = self._table_columns(conn, "syllabus_question_ticks")
            if sqt_cols and "year" not in sqt_cols:
                conn.execute("DROP TABLE IF EXISTS syllabus_question_ticks;")

            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)

            # Safe additive column migrations for pre-existing v1 tables.
            for table, cols in COLUMN_MIGRATIONS.items():
                existing = self._table_columns(conn, table)
                if not existing:
                    continue
                for col_name, col_def in cols:
                    if col_name not in existing:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def};")

            # Seed default subjects only when table is empty
            subject_count = conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0]
            now = utc_now_iso()
            if subject_count == 0:
                for subj in DEFAULT_SUBJECTS:
                    conn.execute(
                        """
                        INSERT INTO subjects (id, name, parent_group, color_hex, sort_order, is_active, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                        """,
                        (
                            subj["id"],
                            subj["name"],
                            subj["parent_group"],
                            subj["color_hex"],
                            subj["sort_order"],
                            now,
                            now,
                        ),
                    )

            # Upgrade legacy default monochrome subject colors to distinct subject-wise colors
            legacy_blue = {"#2563EB", "#1D4ED8", "#3B82F6"}
            for subj in DEFAULT_SUBJECTS:
                row = conn.execute("SELECT color_hex FROM subjects WHERE id = ?", (subj["id"],)).fetchone()
                if row and str(row["color_hex"]).upper() in legacy_blue and subj["color_hex"].upper() != str(row["color_hex"]).upper():
                    conn.execute(
                        "UPDATE subjects SET color_hex = ?, updated_at = ? WHERE id = ?",
                        (subj["color_hex"], now, subj["id"]),
                    )

            defaults = {
                "schema_version": str(SCHEMA_VERSION),
                "exam_date": DEFAULT_EXAM_DATE,
                "language": DEFAULT_LANGUAGE,
                "theme": DEFAULT_THEME,
                "last_csv_dir": "",
                "notifications_enabled": "true",
                "default_class_reminder_minutes": "15",
                "default_reminder_minutes": "15",
                "minimize_to_tray": "true",
                "firebase_sync_enabled": "false",
                "firebase_user_id": "",
                "google_auto_sync": "true",
                "google_connected_email": "",
                "google_last_sync_at": "",
                "google_calendar_id": "primary",
                "update_auto_check": "true",
                "github_repo_owner": GITHUB_REPO_OWNER,
                "github_repo_name": GITHUB_REPO_NAME,
                "update_dismissed_version": "",
                "update_last_checked_at": "",
                "daily_question_target": "15",
                "daily_dist_pure": "3",
                "daily_dist_applied": "3",
                "daily_dist_physics": "5",
                "daily_dist_ict": "4",
                "weekly_question_goal": "90",
                "personal_best_daily": "0",
                "home_widgets": json.dumps(DEFAULT_HOME_WIDGETS),
            }
            for key, value in defaults.items():
                conn.execute(
                    """
                    INSERT OR IGNORE INTO settings (key, value, updated_at)
                    VALUES (?, ?, ?)
                    """,
                    (key, value, now),
                )

            # Safely migrate legacy unconfigured GitHub updater defaults without touching custom user overrides
            row_owner = conn.execute("SELECT value FROM settings WHERE key = 'github_repo_owner'").fetchone()
            row_repo = conn.execute("SELECT value FROM settings WHERE key = 'github_repo_name'").fetchone()
            cur_owner = str(row_owner["value"]).strip() if row_owner and row_owner["value"] is not None else ""
            cur_repo = str(row_repo["value"]).strip() if row_repo and row_repo["value"] is not None else ""
            if not cur_owner and GITHUB_REPO_OWNER:
                conn.execute(
                    "UPDATE settings SET value = ?, updated_at = ? WHERE key = 'github_repo_owner'",
                    (GITHUB_REPO_OWNER, now),
                )
                if cur_repo in ("", "AL-Study-Manager") and GITHUB_REPO_NAME:
                    conn.execute(
                        "UPDATE settings SET value = ?, updated_at = ? WHERE key = 'github_repo_name'",
                        (GITHUB_REPO_NAME, now),
                    )
            elif not cur_repo and GITHUB_REPO_NAME:
                conn.execute(
                    "UPDATE settings SET value = ?, updated_at = ? WHERE key = 'github_repo_name'",
                    (GITHUB_REPO_NAME, now),
                )

            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES ('schema_version', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (str(SCHEMA_VERSION), now),
            )

            tpl_count = conn.execute("SELECT COUNT(*) FROM task_templates").fetchone()[0]
            if tpl_count == 0:
                subj_rows = conn.execute("SELECT id, name FROM subjects").fetchall()
                existing_ids = {str(r["id"]) for r in subj_rows}
                existing_by_name = {str(r["name"]).strip().lower(): str(r["id"]) for r in subj_rows}

                def _resolve_subject(preferred_id: str, fallback_name: str) -> str | None:
                    if preferred_id in existing_ids:
                        return preferred_id
                    return existing_by_name.get(fallback_name.strip().lower())

                default_templates = [
                    ("tpl-pure-past", "subj-pure-math", "Pure Mathematics", "Pure Maths Past Paper Practice", "Solve one structured question", "High", 1),
                    ("tpl-applied-drill", "subj-applied-math", "Applied Mathematics", "Applied Maths Statics / Dynamics Drill", "Complete 3 mechanics problems", "High", 2),
                    ("tpl-physics-mcq", "subj-physics", "Physics", "Physics MCQ Set (25 Questions)", "Timed practice and mark corrections", "Medium", 3),
                    ("tpl-ict-sql", "subj-ict", "ICT", "ICT Database / Networking Revision", "Practice SQL queries or ER diagram", "Medium", 4),
                    ("tpl-short-notes", "subj-physics", "Physics", "Short Notes & Formula Review", "Quick evening memory recall", "Low", 5),
                ]
                for tid, sid, sname, title, desc, priority, sort_order in default_templates:
                    conn.execute(
                        """
                        INSERT INTO task_templates (
                            id, subject_id, title, description, priority,
                            reminder_time, sort_order, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, '', ?, ?, ?)
                        """,
                        (tid, _resolve_subject(sid, sname), title, desc, priority, sort_order, now, now),
                    )

    def enqueue_sync(
        self,
        conn: sqlite3.Connection,
        entity_type: str,
        entity_id: str,
        operation: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Record a local mutation in sync_queue for future Firestore synchronization."""
        now = utc_now_iso()
        queue_id = generate_id("sync")
        conn.execute(
            """
            INSERT INTO sync_queue (id, entity_type, entity_id, operation, payload_json, status, retry_count, last_error, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'pending', 0, '', ?, ?)
            """,
            (
                queue_id,
                entity_type,
                entity_id,
                operation,
                json.dumps(payload or {}, ensure_ascii=False),
                now,
                now,
            ),
        )

    def check_integrity(self) -> tuple[bool, str]:
        """Run SQLite PRAGMA integrity_check."""
        conn = self.connect()
        try:
            row = conn.execute("PRAGMA integrity_check;").fetchone()
            message = str(row[0]) if row else "unknown"
            return (message.lower() == "ok", message)
        finally:
            conn.close()
