"""SQLite schema definition for A/L Study Manager (v2 with Calendar & Google Sync).

All existing tables and columns are preserved intact so older databases migrate safely
without losing records, IDs, or relationships.
"""

from __future__ import annotations

SCHEMA_VERSION = 2

SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS subjects (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        parent_group TEXT NOT NULL DEFAULT '',
        color_hex TEXT NOT NULL DEFAULT '#2563EB',
        sort_order INTEGER NOT NULL DEFAULT 0,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS tasks (
        id TEXT PRIMARY KEY,
        subject_id TEXT,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        task_date TEXT NOT NULL,
        priority TEXT NOT NULL DEFAULT 'Medium' CHECK(priority IN ('Low', 'Medium', 'High')),
        is_completed INTEGER NOT NULL DEFAULT 0,
        completed_at TEXT,
        reminder_time TEXT DEFAULT '',
        google_event_id TEXT DEFAULT '',
        google_calendar_id TEXT DEFAULT 'primary',
        sync_status TEXT NOT NULL DEFAULT 'local',
        last_synced_at TEXT DEFAULT '',
        reminder_minutes INTEGER NOT NULL DEFAULT 15,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS classes (
        id TEXT PRIMARY KEY,
        class_name TEXT NOT NULL,
        subject_id TEXT,
        teacher_name TEXT NOT NULL DEFAULT '',
        day_of_week TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        meeting_url TEXT NOT NULL DEFAULT '',
        reminder_minutes INTEGER NOT NULL DEFAULT 15,
        is_active INTEGER NOT NULL DEFAULT 1,
        google_event_id TEXT DEFAULT '',
        google_calendar_id TEXT DEFAULT 'primary',
        sync_status TEXT NOT NULL DEFAULT 'local',
        last_synced_at TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS timetable (
        id TEXT PRIMARY KEY,
        day_of_week TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        subject_id TEXT,
        title TEXT NOT NULL,
        notes TEXT NOT NULL DEFAULT '',
        google_event_id TEXT DEFAULT '',
        google_calendar_id TEXT DEFAULT 'primary',
        sync_status TEXT NOT NULL DEFAULT 'local',
        last_synced_at TEXT DEFAULT '',
        reminder_minutes INTEGER NOT NULL DEFAULT 15,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS calendar_events (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        event_type TEXT NOT NULL DEFAULT 'study' CHECK(event_type IN ('class', 'study', 'revision', 'task', 'other')),
        subject_id TEXT,
        event_date TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        meeting_url TEXT NOT NULL DEFAULT '',
        recurrence_rule TEXT NOT NULL DEFAULT '',
        reminder_minutes INTEGER NOT NULL DEFAULT 15,
        source_kind TEXT NOT NULL DEFAULT 'manual',
        source_id TEXT DEFAULT '',
        google_event_id TEXT DEFAULT '',
        google_calendar_id TEXT DEFAULT 'primary',
        sync_status TEXT NOT NULL DEFAULT 'local' CHECK(sync_status IN ('local', 'pending', 'synced', 'error')),
        last_synced_at TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS google_calendar_sync_queue (
        id TEXT PRIMARY KEY,
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        operation TEXT NOT NULL CHECK(operation IN ('upsert', 'delete')),
        google_event_id TEXT DEFAULT '',
        payload_json TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'synced', 'failed')),
        retry_count INTEGER NOT NULL DEFAULT 0,
        last_error TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS papers (
        id TEXT PRIMARY KEY,
        category TEXT NOT NULL CHECK(category IN ('past', 'teacher')),
        subject_id TEXT,
        paper_name TEXT NOT NULL,
        year INTEGER,
        paper_number TEXT NOT NULL DEFAULT '',
        teacher_name TEXT NOT NULL DEFAULT '',
        date_received TEXT DEFAULT '',
        pdf_path TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'Not Started' CHECK(status IN ('Not Started', 'In Progress', 'Completed')),
        marks_obtained REAL,
        notes TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS study_sessions (
        id TEXT PRIMARY KEY,
        subject_id TEXT,
        session_date TEXT NOT NULL,
        started_at TEXT NOT NULL,
        ended_at TEXT,
        duration_seconds INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'completed' CHECK(status IN ('active', 'paused', 'completed', 'interrupted')),
        notes TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS reminders (
        id TEXT PRIMARY KEY,
        reminder_type TEXT NOT NULL CHECK(reminder_type IN ('task', 'class', 'revision', 'custom')),
        reference_id TEXT DEFAULT '',
        title TEXT NOT NULL,
        message TEXT NOT NULL DEFAULT '',
        trigger_at TEXT NOT NULL,
        is_notified INTEGER NOT NULL DEFAULT 0,
        is_enabled INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS sync_queue (
        id TEXT PRIMARY KEY,
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        operation TEXT NOT NULL CHECK(operation IN ('upsert', 'delete')),
        payload_json TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'synced', 'failed')),
        retry_count INTEGER NOT NULL DEFAULT 0,
        last_error TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS task_templates (
        id TEXT PRIMARY KEY,
        subject_id TEXT,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        priority TEXT NOT NULL DEFAULT 'Medium' CHECK(priority IN ('Low', 'Medium', 'High')),
        reminder_time TEXT DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE SET NULL
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_tasks_date ON tasks(task_date);",
    "CREATE INDEX IF NOT EXISTS idx_sessions_date ON study_sessions(session_date);",
    "CREATE INDEX IF NOT EXISTS idx_papers_category ON papers(category);",
    "CREATE INDEX IF NOT EXISTS idx_classes_day ON classes(day_of_week);",
    "CREATE INDEX IF NOT EXISTS idx_calendar_events_date ON calendar_events(event_date);",
    "CREATE INDEX IF NOT EXISTS idx_calendar_events_google_id ON calendar_events(google_event_id);",
    "CREATE INDEX IF NOT EXISTS idx_calendar_events_source ON calendar_events(source_kind, source_id);",
    "CREATE INDEX IF NOT EXISTS idx_gcal_queue_status ON google_calendar_sync_queue(status, created_at);",
    "CREATE INDEX IF NOT EXISTS idx_reminders_trigger ON reminders(trigger_at, is_notified, is_enabled);",
    "CREATE INDEX IF NOT EXISTS idx_sync_queue_status ON sync_queue(status, created_at);",
)

# Additive columns applied to existing v1 SQLite databases without dropping or overwriting rows.
COLUMN_MIGRATIONS: dict[str, tuple[tuple[str, str], ...]] = {
    "tasks": (
        ("google_event_id", "TEXT DEFAULT ''"),
        ("google_calendar_id", "TEXT DEFAULT 'primary'"),
        ("sync_status", "TEXT NOT NULL DEFAULT 'local'"),
        ("last_synced_at", "TEXT DEFAULT ''"),
        ("reminder_minutes", "INTEGER NOT NULL DEFAULT 15"),
    ),
    "classes": (
        ("google_event_id", "TEXT DEFAULT ''"),
        ("google_calendar_id", "TEXT DEFAULT 'primary'"),
        ("sync_status", "TEXT NOT NULL DEFAULT 'local'"),
        ("last_synced_at", "TEXT DEFAULT ''"),
    ),
    "timetable": (
        ("google_event_id", "TEXT DEFAULT ''"),
        ("google_calendar_id", "TEXT DEFAULT 'primary'"),
        ("sync_status", "TEXT NOT NULL DEFAULT 'local'"),
        ("last_synced_at", "TEXT DEFAULT ''"),
        ("reminder_minutes", "INTEGER NOT NULL DEFAULT 15"),
    ),
}
