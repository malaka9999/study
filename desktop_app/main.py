"""Entry point for A/L Study Manager (Windows Desktop Application)."""

from __future__ import annotations

import json
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from config import APP_NAME, APP_VERSION, DB_PATH, DEFAULT_THEME, ICON_PATH, TEMPLATES_DIR
from database.db import DatabaseManager
from database.repositories import SettingsRepository, SubjectRepository
from ui.main_window import MainWindow
from ui.styles import get_stylesheet


def _run_smoke_test() -> int:
    """Headless verification invoked by Windows CI after building the frozen EXE."""
    from pathlib import Path

    out_path = None
    if "--smoke-test-out" in sys.argv:
        idx = sys.argv.index("--smoke-test-out")
        if idx + 1 < len(sys.argv):
            out_path = Path(sys.argv[idx + 1])

    db = DatabaseManager()
    try:
        from services.google_calendar_service import GoogleCalendarService

        ok, integrity = db.check_integrity()
        subjects = SubjectRepository(db).list_all()
        templates_ok = TEMPLATES_DIR.exists() and any(TEMPLATES_DIR.glob("*.csv"))
        gcal_ready = GoogleCalendarService(db).libraries_available()
        payload = {
            "app": APP_NAME,
            "version": APP_VERSION,
            "frozen": bool(getattr(sys, "frozen", False)),
            "db_path": str(DB_PATH),
            "integrity_ok": ok,
            "integrity_msg": integrity,
            "subject_count": len(subjects),
            "templates_bundled": templates_ok,
            "icon_bundled": ICON_PATH.exists(),
            "google_calendar_ready": gcal_ready,
        }
        text = json.dumps(payload, indent=2)
        if out_path is not None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(text, encoding="utf-8")
        else:
            try:
                print(text)
            except Exception:
                pass
        return 0 if (ok and len(subjects) >= 4 and templates_ok and gcal_ready) else 1
    finally:
        db.close()


def main() -> int:
    if "--smoke-test" in sys.argv:
        return _run_smoke_test()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(False)

    if ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(ICON_PATH)))

    db = DatabaseManager()
    saved_theme = SettingsRepository(db).get("theme", DEFAULT_THEME)
    app.setStyleSheet(get_stylesheet(saved_theme))

    window = MainWindow(db)
    if ICON_PATH.exists():
        window.setWindowIcon(QIcon(str(ICON_PATH)))
    window.showMaximized()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
