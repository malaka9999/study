"""Safe SQLite hot backup and restore service using the SQLite backup API."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from config import BACKUPS_DIR
from database.db import DatabaseManager


class BackupService:
    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def create_backup(self, destination_dir: Path | str | None = None) -> Path:
        target_dir = Path(destination_dir) if destination_dir else BACKUPS_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = target_dir / f"al_study_manager_backup_{timestamp}.db"

        src = self.db.connect()
        try:
            dst = sqlite3.connect(str(backup_path))
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        return backup_path

    def restore_backup(self, backup_file: Path | str) -> None:
        source = Path(backup_file)
        if not source.exists():
            raise FileNotFoundError(f"Backup file not found: {source}")

        # Verify backup integrity before overwriting the active database
        test_conn = sqlite3.connect(str(source))
        try:
            row = test_conn.execute("PRAGMA integrity_check;").fetchone()
            if not row or str(row[0]).lower() != "ok":
                raise ValueError("Selected backup failed SQLite integrity check.")
        finally:
            test_conn.close()

        # Save safety snapshot of current DB first
        self.create_backup()

        # Copy restored database cleanly into active DB path
        tmp_path = self.db.db_path.with_suffix(".restore_tmp")
        shutil.copy2(source, tmp_path)
        tmp_path.replace(self.db.db_path)

        # Ensure schema stays up to date after restoring an older snapshot
        self.db.initialize()
