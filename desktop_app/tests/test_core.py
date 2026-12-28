"""Unit tests verifying SQLite schema, Sinhala UTF-8 BOM CSV workflow, backups, and sync queue."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.db import DatabaseManager
from database.repositories import (
    ClassRepository,
    PaperRepository,
    StudySessionRepository,
    SubjectRepository,
    SyncQueueRepository,
    TaskRepository,
)
from services.backup_service import BackupService
from services.csv_service import CsvService
from services.notification_service import NotificationService


class TestALStudyManagerCore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.db = DatabaseManager(self.db_path)
        self.subjects = SubjectRepository(self.db)
        self.tasks = TaskRepository(self.db)
        self.sessions = StudySessionRepository(self.db)
        self.classes = ClassRepository(self.db)
        self.papers = PaperRepository(self.db)
        self.csv = CsvService(self.db)
        self.sync_queue = SyncQueueRepository(self.db)

    def tearDown(self) -> None:
        if hasattr(self, "db") and self.db is not None:
            self.db.close()
        self.tmp.cleanup()

    def test_default_subjects_seeded(self) -> None:
        names = [s["name"] for s in self.subjects.list_all()]
        self.assertEqual(names, ["Pure Mathematics", "Applied Mathematics", "Physics", "ICT"])

    def test_sinhala_csv_export_preview_and_update_workflow(self) -> None:
        t = self.tasks.upsert(
            {
                "id": "task-si-01",
                "title": "විභාග ප්‍රශ්න පත්‍රය 2024",
                "subject_id": "subj-pure-math",
                "task_date": "2026-12-25",
                "priority": "High",
                "description": "Integration & differentiation revision",
            }
        )
        export_path = Path(self.tmp.name) / "tasks.csv"
        exported = self.csv.export_data("daily_tasks", export_path)
        self.assertEqual(exported, 1)

        # Verify UTF-8 BOM signature
        raw_bytes = export_path.read_bytes()
        self.assertTrue(raw_bytes.startswith(b"\xef\xbb\xbf"))

        # Edit existing row + add new row + add invalid row
        text = raw_bytes.decode("utf-8-sig")
        modified = (
            text.replace("Integration & differentiation revision", "Updated Sinhala සටහන")
            + "task-new-02,Physics MCQ Set,Physics,2026-12-26,Medium,0,Mechanics,09:00\n"
            + "task-bad,,Physics,not-a-date,Urgent,0,Invalid row,99:99\n"
        )
        export_path.write_text(modified, encoding="utf-8-sig")

        preview = self.csv.preview_import("daily_tasks", export_path)
        self.assertEqual(preview.error_count, 1)
        self.assertEqual(preview.valid_count, 2)

        # Add-only mode must skip existing ID
        summary_add = self.csv.apply_import(preview, mode="add_only")
        self.assertEqual(summary_add.inserted, 1)
        self.assertEqual(summary_add.skipped_duplicates, 1)
        self.assertEqual(self.tasks.get_by_id(t["id"])["description"], "Integration & differentiation revision")

        # Update mode must update existing ID without deleting unrelated task-new-02
        summary_upd = self.csv.apply_import(preview, mode="update")
        self.assertEqual(summary_upd.updated, 1)
        self.assertEqual(self.tasks.get_by_id(t["id"])["description"], "Updated Sinhala සටහන")
        self.assertIsNotNone(self.tasks.get_by_id("task-new-02"))

    def test_weekly_tracker_and_interrupted_recovery(self) -> None:
        s1 = self.sessions.start_session("subj-pure-math")
        self.sessions.checkpoint_session(s1["id"], 3600, "active")
        recovered = self.sessions.recover_interrupted_sessions()
        self.assertEqual(recovered, 1)
        summary = self.sessions.get_weekly_summary()
        self.assertEqual(summary["total_seconds"], 3600)
        self.assertEqual(summary["by_subject"]["Pure Mathematics"], 3600)

    def test_backup_restore_and_sync_queue(self) -> None:
        self.papers.upsert(
            {
                "id": "pap-2022-p1",
                "category": "past",
                "subject_id": "subj-ict",
                "paper_name": "A/L ICT Past Paper",
                "year": 2022,
                "paper_number": "Paper I",
                "status": "Completed",
                "marks_obtained": 86,
            }
        )
        self.assertGreater(self.sync_queue.count_pending(), 0)
        backup_svc = BackupService(self.db)
        backup_file = backup_svc.create_backup(Path(self.tmp.name) / "backups")
        self.assertTrue(backup_file.exists())

        self.papers.delete("pap-2022-p1")
        self.assertIsNone(self.papers.get_by_id("pap-2022-p1"))

        backup_svc.restore_backup(backup_file)
        self.assertIsNotNone(self.papers.get_by_id("pap-2022-p1"))

    def test_local_notifications_dispatch(self) -> None:
        self.tasks.upsert(
            {
                "title": "Revision Drill",
                "task_date": "2026-12-25",
                "reminder_time": "14:00",
            }
        )
        fired: list[tuple[str, str]] = []
        svc = NotificationService(self.db, lambda t, m: fired.append((t, m)))
        count = svc.check_and_dispatch(datetime(2026, 12, 25, 14, 0, 0))
        self.assertEqual(count, 1)
        self.assertEqual(len(fired), 1)
        # Second call within the same minute must not duplicate notification
        self.assertEqual(svc.check_and_dispatch(datetime(2026, 12, 25, 14, 0, 30)), 0)

    def test_quick_task_templates_one_click_add(self) -> None:
        from database.repositories import TaskTemplateRepository

        tpl_repo = TaskTemplateRepository(self.db)
        templates = tpl_repo.list_all()
        self.assertGreaterEqual(len(templates), 4)
        created = tpl_repo.add_to_today(templates[0]["id"], self.tasks, target_date="2026-12-25")
        self.assertEqual(created["title"], templates[0]["title"])
        self.assertEqual(created["task_date"], "2026-12-25")

    def test_pdf_folder_scanner_detects_and_flags_ambiguous(self) -> None:
        from services.pdf_service import scan_pdf_folder

        root = Path(self.tmp.name) / "papers_scan"
        (root / "Past Papers" / "Physics").mkdir(parents=True)
        (root / "Teacher Papers" / "ICT").mkdir(parents=True)
        (root / "Misc").mkdir(parents=True)

        (root / "Past Papers" / "Physics" / "AL_Physics_2023_Paper_1.pdf").write_bytes(b"%PDF")
        (root / "Teacher Papers" / "ICT" / "Mock_SQL_Paper.pdf").write_bytes(b"%PDF")
        (root / "Misc" / "scan_001.pdf").write_bytes(b"%PDF")

        found = scan_pdf_folder(root, self.subjects.list_all())
        self.assertEqual(len(found), 3)

        by_name = {Path(item.relative_path).name: item for item in found}
        phy = by_name["AL_Physics_2023_Paper_1.pdf"]
        self.assertFalse(phy.is_ambiguous)
        self.assertEqual(phy.category, "past")
        self.assertEqual(phy.subject_name, "Physics")
        self.assertEqual(phy.year, 2023)
        self.assertEqual(phy.paper_number, "Paper I")

        ict = by_name["Mock_SQL_Paper.pdf"]
        self.assertFalse(ict.is_ambiguous)
        self.assertEqual(ict.category, "teacher")
        self.assertEqual(ict.subject_name, "ICT")

        misc = by_name["scan_001.pdf"]
        self.assertTrue(misc.is_ambiguous)

    def test_v1_to_v2_migration_preserves_data_and_creates_backup(self) -> None:
        import sqlite3

        old_db = Path(self.tmp.name) / "legacy_v1.db"
        conn = sqlite3.connect(str(old_db))
        try:
            conn.executescript(
                """
                CREATE TABLE subjects (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, parent_group TEXT DEFAULT '', color_hex TEXT DEFAULT '#2563EB', sort_order INTEGER DEFAULT 0, is_active INTEGER DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE tasks (id TEXT PRIMARY KEY, subject_id TEXT, title TEXT NOT NULL, description TEXT DEFAULT '', task_date TEXT NOT NULL, priority TEXT DEFAULT 'Medium', is_completed INTEGER DEFAULT 0, completed_at TEXT, reminder_time TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE classes (id TEXT PRIMARY KEY, class_name TEXT NOT NULL, subject_id TEXT, teacher_name TEXT DEFAULT '', day_of_week TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, meeting_url TEXT DEFAULT '', reminder_minutes INTEGER DEFAULT 15, is_active INTEGER DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE timetable (id TEXT PRIMARY KEY, day_of_week TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, subject_id TEXT, title TEXT NOT NULL, notes TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL);
                INSERT INTO subjects VALUES ('s1', 'Pure Mathematics', 'Combined Mathematics', '#2563EB', 1, 1, '2026-01-01', '2026-01-01');
                INSERT INTO tasks VALUES ('t1', 's1', 'Legacy Task', 'Keep me', '2026-02-01', 'High', 0, NULL, '', '2026-01-01', '2026-01-01');
                """
            )
            conn.commit()
        finally:
            conn.close()

        with DatabaseManager(old_db) as migrated:
            self.assertIsNotNone(migrated.last_migration_backup)
            self.assertTrue(migrated.last_migration_backup.exists())

            task = TaskRepository(migrated).get_by_id("t1")
            self.assertIsNotNone(task)
            self.assertEqual(task["title"], "Legacy Task")
            self.assertIn("google_event_id", task)
            self.assertIn("sync_status", task)

    def test_calendar_crud_and_recurrence_materialization(self) -> None:
        from database.repositories import CalendarEventRepository
        from services.google_calendar_service import GoogleCalendarService

        cal_repo = CalendarEventRepository(self.db)
        ev = cal_repo.upsert(
            {
                "title": "Physics Revision",
                "event_type": "revision",
                "subject_id": "subj-physics",
                "event_date": "2026-12-26",
                "start_time": "16:00",
                "end_time": "18:00",
                "reminder_minutes": 30,
            }
        )
        self.assertEqual(ev["reminder_minutes"], 30)
        cal_repo.upsert({**ev, "title": "Physics Mechanics Revision"})
        self.assertEqual(cal_repo.get_by_id(ev["id"])["title"], "Physics Mechanics Revision")

        self.classes.upsert(
            {
                "id": "cls-sat-01",
                "class_name": "Combined Maths Theory",
                "subject_id": "subj-pure-math",
                "day_of_week": "Saturday",
                "start_time": "08:00",
                "end_time": "11:00",
                "meeting_url": "https://zoom.us/j/12345",
                "reminder_minutes": 15,
            }
        )
        gsvc = GoogleCalendarService(
            self.db,
            credentials_path=Path(self.tmp.name) / "creds.json",
            token_path=Path(self.tmp.name) / "token.json",
        )
        gsvc.materialize_recurring_schedule_events()
        gsvc.materialize_recurring_schedule_events()  # Must not duplicate!
        all_events = cal_repo.list_all()
        cls_events = [e for e in all_events if e["source_kind"] == "class"]
        self.assertEqual(len(cls_events), 1)
        self.assertIn("BYDAY=SA", cls_events[0]["recurrence_rule"])

    def test_google_sync_deduplication_offline_queue_and_errors(self) -> None:
        from database.repositories import CalendarEventRepository, GoogleSyncQueueRepository
        from services.google_calendar_service import GoogleCalendarError, GoogleCalendarService

        class FakeExec:
            def __init__(self, fn):
                self._fn = fn

            def execute(self):
                return self._fn()

        class FakeEventsResource:
            def __init__(self):
                self.store: dict[str, dict] = {}
                self.next_id = 1
                self.fail_status: int | None = None

            def _maybe_fail(self):
                if self.fail_status is not None:
                    err = Exception(f"HTTP {self.fail_status}")
                    err.resp = type("Resp", (), {"status": self.fail_status})()
                    raise err

            def list(self, calendarId, privateExtendedProperty=None, showDeleted=False, maxResults=5):  # noqa: N803
                def run():
                    self._maybe_fail()
                    items = []
                    if privateExtendedProperty and "=" in privateExtendedProperty:
                        k, v = privateExtendedProperty.split("=", 1)
                        for item in self.store.values():
                            if item.get("extendedProperties", {}).get("private", {}).get(k) == v:
                                items.append(item)
                    return {"items": items}

                return FakeExec(run)

            def insert(self, calendarId, body):  # noqa: N803
                def run():
                    self._maybe_fail()
                    gid = f"g-{self.next_id}"
                    self.next_id += 1
                    rec = {**body, "id": gid, "status": "confirmed"}
                    self.store[gid] = rec
                    return rec

                return FakeExec(run)

            def patch(self, calendarId, eventId, body):  # noqa: N803
                def run():
                    self._maybe_fail()
                    rec = {**body, "id": eventId, "status": "confirmed"}
                    self.store[eventId] = rec
                    return rec

                return FakeExec(run)

            def delete(self, calendarId, eventId):  # noqa: N803
                def run():
                    self._maybe_fail()
                    self.store.pop(eventId, None)
                    return {}

                return FakeExec(run)

        fake_events = FakeEventsResource()
        fake_service = type("FakeService", (), {"events": lambda _self: fake_events})()

        cal_repo = CalendarEventRepository(self.db)
        queue_repo = GoogleSyncQueueRepository(self.db)
        gsvc = GoogleCalendarService(
            self.db,
            credentials_path=Path(self.tmp.name) / "creds.json",
            token_path=Path(self.tmp.name) / "token.json",
        )
        # Verify missing credentials raises clean error (never fakes connection!)
        with self.assertRaises(GoogleCalendarError):
            gsvc.import_credentials_file(Path(self.tmp.name) / "missing.json")
        self.assertFalse(gsvc.is_connected())

        ev = cal_repo.upsert(
            {
                "id": "evt-sync-01",
                "title": "ICT Revision",
                "event_type": "revision",
                "subject_id": "subj-ict",
                "event_date": "2026-12-27",
                "start_time": "18:00",
                "end_time": "19:30",
                "meeting_url": "https://meet.google.com/abc",
                "reminder_minutes": 10,
            }
        )
        gsvc.queue_event_upsert(ev)
        self.assertEqual(queue_repo.count_pending(), 1)

        # Inject fake transport and sync once
        gsvc._service_override = fake_service
        res1 = gsvc.sync_pending()
        self.assertEqual(res1["synced"], 1)
        self.assertEqual(len(fake_events.store), 1)
        self.assertEqual(fake_events.store["g-1"]["reminders"]["overrides"][0]["minutes"], 10)

        # Edit and re-sync — must PATCH existing event (NO duplicate!)
        updated = cal_repo.upsert({**ev, "title": "ICT SQL Revision", "google_event_id": ""})
        gsvc.queue_event_upsert(updated)
        res2 = gsvc.sync_pending()
        self.assertEqual(res2["synced"], 1)
        self.assertEqual(len(fake_events.store), 1)
        self.assertIn("ICT SQL Revision", fake_events.store["g-1"]["summary"])

        # Simulate 401 token revoked
        ev2 = cal_repo.upsert(
            {
                "id": "evt-sync-02",
                "title": "Applied Maths",
                "event_type": "study",
                "event_date": "2026-12-28",
                "start_time": "08:00",
                "end_time": "09:00",
            }
        )
        gsvc.queue_event_upsert(ev2)
        fake_events.fail_status = 401
        res_401 = gsvc.sync_pending()
        self.assertTrue(res_401["needs_reauth"])
        self.assertEqual(res_401["failed"], 1)
        # Local record must still exist intact!
        self.assertIsNotNone(cal_repo.get_by_id("evt-sync-02"))

        # Delete event after clearing failure
        fake_events.fail_status = None
        synced_ev = cal_repo.get_by_id("evt-sync-01")
        gsvc.queue_event_delete(synced_ev)
        cal_repo.delete("evt-sync-01")
        res_del = gsvc.sync_pending()
        self.assertGreaterEqual(res_del["synced"], 1)
        self.assertNotIn("g-1", fake_events.store)

    def test_translations_and_packaging_config(self) -> None:
        from i18n.translations import TRANSLATIONS

        required_keys = {
            "nav_dashboard",
            "nav_calendar",
            "nav_tasks",
            "nav_tracker",
            "nav_classes",
            "nav_papers",
            "nav_settings",
            "google_calendar",
            "connect_google",
            "disconnect_google",
            "sync_now",
            "this_week",
        }
        for lang in ("en", "si"):
            self.assertTrue(required_keys.issubset(set(TRANSLATIONS[lang].keys())))
            for k in required_keys:
                self.assertTrue(bool(TRANSLATIONS[lang][k].strip()))

        req_txt = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("google-api-python-client", req_txt)
        self.assertIn("google-auth-oauthlib", req_txt)

        spec_txt = (ROOT / "build_exe.spec").read_text(encoding="utf-8")
        self.assertIn("googleapiclient.discovery", spec_txt)
        self.assertIn('"assets"', spec_txt)
        self.assertIn("icon.ico", spec_txt)
        self.assertNotIn('("token.json"', spec_txt)
        self.assertNotIn('("credentials.json"', spec_txt)

    def test_dark_theme_icon_and_installer_artifacts(self) -> None:
        from config import DARK_PALETTE, LIGHT_PALETTE, get_palette
        from database.repositories import SettingsRepository
        from i18n.translations import TRANSLATIONS

        # Theme persistence in SQLite
        settings = SettingsRepository(self.db)
        self.assertEqual(settings.get("theme"), "light")
        settings.set("theme", "dark")
        self.assertEqual(settings.get("theme"), "dark")

        # Matching palette keys and distinct dark background
        self.assertEqual(set(LIGHT_PALETTE.keys()), set(DARK_PALETTE.keys()))
        self.assertNotEqual(get_palette("light")["bg_main"], get_palette("dark")["bg_main"])

        # Translations include theme labels
        for lang in ("en", "si"):
            for k in ("theme", "theme_light", "theme_dark"):
                self.assertIn(k, TRANSLATIONS[lang])
                self.assertTrue(bool(TRANSLATIONS[lang][k].strip()))

        # Valid Windows ICO header and PNG header
        ico = (ROOT / "assets" / "icon.ico").read_bytes()
        png = (ROOT / "assets" / "icon.png").read_bytes()
        self.assertEqual(ico[:4], b"\x00\x00\x01\x00")
        self.assertGreater(len(ico), 1000)
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")

        # Inno Setup installer script checks
        iss = (ROOT / "installer" / "ALStudyManager.iss").read_text(encoding="utf-8")
        self.assertIn("OutputBaseFilename=ALStudyManager-Setup-{#MyAppVersion}", iss)
        self.assertIn("{autodesktop}", iss)
        self.assertIn("{autoprograms}", iss)
        self.assertIn("icon.ico", iss)

        # GitHub Actions Windows build workflow checks
        wf = (ROOT / ".github" / "workflows" / "build-windows-installer.yml").read_text(encoding="utf-8")
        self.assertIn("windows-latest", wf)
        self.assertIn("pyinstaller --clean --noconfirm build_exe.spec", wf)
        self.assertIn("--smoke-test", wf)
        self.assertIn("ALStudyManager.iss", wf)

    def test_update_service_version_checksum_and_packaging(self) -> None:
        import hashlib
        import io
        import json
        import urllib.error
        from services.update_service import (
            UpdateError,
            UpdateService,
            build_upgrade_command,
            extract_sha256_for_asset,
            is_newer_version,
            is_trusted_github_url,
            parse_version,
            verify_installer,
        )

        # Version comparison
        self.assertEqual(parse_version("v2.1.0"), (2, 1, 0))
        self.assertTrue(is_newer_version("v2.1.0", "2.0.0"))
        self.assertTrue(is_newer_version("2.0.1", "2.0"))
        self.assertFalse(is_newer_version("2.0.0", "2.0.0"))
        self.assertFalse(is_newer_version("v1.9.9", "2.0.0"))

        # Trusted HTTPS GitHub host enforcement
        self.assertTrue(is_trusted_github_url("https://api.github.com/repos/u/r/releases/latest"))
        self.assertTrue(is_trusted_github_url("https://github.com/u/r/releases/download/v2.1.0/Setup.exe"))
        self.assertTrue(is_trusted_github_url("https://objects.githubusercontent.com/file"))
        self.assertFalse(is_trusted_github_url("http://github.com/u/r/releases/download/v2.1.0/Setup.exe"))
        self.assertFalse(is_trusted_github_url("https://evil.example.com/Setup.exe"))

        # Fake installer payload with PE header ('MZ')
        fake_payload = b"MZ" + (b"\x90" * 2048)
        good_sha = hashlib.sha256(fake_payload).hexdigest()
        bad_sha = "0" * 64

        # Checksum extraction from .sha256 and SHA256SUMS.txt
        self.assertEqual(
            extract_sha256_for_asset(f"{good_sha}  ALStudyManager-Setup-2.1.0.exe\n", "ALStudyManager-Setup-2.1.0.exe"),
            good_sha,
        )
        sums_txt = f"{bad_sha}  other.zip\n{good_sha}  ALStudyManager-Setup-2.1.0.exe\n"
        self.assertEqual(extract_sha256_for_asset(sums_txt, "ALStudyManager-Setup-2.1.0.exe"), good_sha)
        self.assertEqual(
            extract_sha256_for_asset(f"SHA-256: {good_sha}", "ALStudyManager-Setup-2.1.0.exe"),
            good_sha,
        )

        # verify_installer checks PE header, size, missing checksum, and SHA-256 match/mismatch
        inst_path = Path(self.tmp.name) / "ALStudyManager-Setup-2.1.0.exe"
        inst_path.write_bytes(fake_payload)
        ok, msg = verify_installer(inst_path, good_sha)
        self.assertTrue(ok)
        self.assertEqual(msg, good_sha)
        ok, msg = verify_installer(inst_path, bad_sha)
        self.assertFalse(ok)
        self.assertIn("mismatch", msg.lower())
        ok, msg = verify_installer(inst_path, "")
        self.assertFalse(ok)
        self.assertIn("checksum", msg.lower())

        non_pe = Path(self.tmp.name) / "bad.exe"
        non_pe.write_bytes(b"<html>not an exe</html>" + (b"x" * 2048))
        ok, msg = verify_installer(non_pe, hashlib.sha256(non_pe.read_bytes()).hexdigest())
        self.assertFalse(ok)
        self.assertIn("windows executable", msg.lower())

        # Upgrade command includes silent close & relaunch without deleting data
        cmd = build_upgrade_command(inst_path)
        self.assertEqual(cmd[0], str(inst_path))
        self.assertIn("/SILENT", cmd)
        self.assertIn("/CLOSEAPPLICATIONS", cmd)
        self.assertIn("/RELAUNCH=1", cmd)

        # Mock HTTP opener for UpdateService
        class FakeResp(io.BytesIO):
            def __init__(self, data: bytes):
                super().__init__(data)
                self.headers = {"Content-Length": str(len(data))}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        class FakeOpener:
            def __init__(self):
                self.responses: dict[str, bytes | Exception] = {}

            def open(self, req, timeout=12.0):
                url = req.full_url if hasattr(req, "full_url") else str(req)
                val = self.responses[url]
                if isinstance(val, Exception):
                    raise val
                return FakeResp(val)

        from config import APP_VERSION, GITHUB_REPO_NAME, GITHUB_REPO_OWNER
        self.assertEqual(APP_VERSION, "2.0.0")
        self.assertEqual(GITHUB_REPO_OWNER, "malaka9999")
        self.assertEqual(GITHUB_REPO_NAME, "study")

        opener = FakeOpener()
        with UpdateService(
            self.db,
            current_version="2.0.0",
            updates_dir=Path(self.tmp.name) / "updates",
            opener=opener,
        ) as svc:
            # Default configuration points directly to https://api.github.com/repos/malaka9999/study/releases/latest
            self.assertEqual(svc.get_repo_config(), ("malaka9999", "study"))
            api_url = "https://api.github.com/repos/malaka9999/study/releases/latest"
            setup_url = "https://github.com/malaka9999/study/releases/download/v2.1.0/ALStudyManager-Setup-2.1.0.exe"
            sha_url = f"{setup_url}.sha256"

            # Legacy unconfigured DB defaults migrate safely to malaka9999/study while preserving study data
            with self.db.transaction() as conn:
                conn.execute("UPDATE settings SET value = '' WHERE key = 'github_repo_owner'")
                conn.execute("UPDATE settings SET value = 'AL-Study-Manager' WHERE key = 'github_repo_name'")
            with DatabaseManager(self.db.db_path) as migrated_db:
                with UpdateService(migrated_db, updates_dir=Path(self.tmp.name) / "updates", opener=opener) as migrated_svc:
                    self.assertEqual(migrated_svc.get_repo_config(), ("malaka9999", "study"))
                    with migrated_db.transaction() as conn:
                        subject_rows = conn.execute("SELECT id FROM subjects").fetchall()
                    self.assertGreaterEqual(len(subject_rows), 4)
                self.assertEqual(migrated_db.open_connection_count, 0)

            release_payload = {
                "tag_name": "v2.1.0",
                "name": "A/L Study Manager v2.1.0",
                "body": "Performance upgrades and bug fixes.",
                "published_at": "2026-12-25T10:00:00Z",
                "html_url": "https://github.com/malaka9999/study/releases/tag/v2.1.0",
                "draft": False,
                "prerelease": False,
                "assets": [
                    {
                        "name": "other-setup-helper.exe",
                        "browser_download_url": "https://github.com/malaka9999/study/releases/download/v2.1.0/other-setup-helper.exe",
                        "size": 1024,
                    },
                    {
                        "name": "ALStudyManager-Setup-2.1.0.exe",
                        "browser_download_url": setup_url,
                        "size": len(fake_payload),
                    },
                    {
                        "name": "ALStudyManager-Setup-2.1.0.exe.sha256",
                        "browser_download_url": sha_url,
                        "size": 96,
                    },
                ],
            }
            opener.responses[api_url] = json.dumps(release_payload).encode("utf-8")
            opener.responses[sha_url] = f"{good_sha}  ALStudyManager-Setup-2.1.0.exe\n".encode("ascii")
            opener.responses[setup_url] = fake_payload

            # Finds newer version + selects exact ALStudyManager-Setup-2.1.0.exe + companion SHA-256
            info, status = svc.check_for_update(force=True)
            self.assertIsNotNone(info)
            self.assertEqual(info.latest_version, "2.1.0")
            self.assertEqual(info.installer_name, "ALStudyManager-Setup-2.1.0.exe")
            self.assertEqual(info.sha256_expected, good_sha)
            self.assertIn("2.1.0", status)

            # Download with progress tracking + atomic file write + verification
            seen_progress: list[tuple[int, int]] = []
            downloaded = svc.download_installer(info, progress_cb=lambda d, t: seen_progress.append((d, t)))
            self.assertTrue(downloaded.exists())
            self.assertGreater(len(seen_progress), 0)
            self.assertEqual(seen_progress[-1][0], len(fake_payload))
            ok, _ = verify_installer(downloaded, info.sha256_expected)
            self.assertTrue(ok)

            # Cancel mid-download cleans up .part file
            with self.assertRaises(UpdateError):
                svc.download_installer(info, cancel_check=lambda: True)
            self.assertFalse((svc.updates_dir / f"{info.installer_name}.part").exists())

            # Dismissed version is skipped on non-forced startup check, shown on force=True
            svc.dismiss_version("2.1.0")
            svc.settings.set("update_last_checked_at", "")  # bypass cooldown
            info_skipped, _ = svc.check_for_update(force=False)
            self.assertIsNone(info_skipped)
            info_forced, _ = svc.check_for_update(force=True)
            self.assertIsNotNone(info_forced)

            # Fallback to release body SHA-256 when companion asset missing
            release_no_sha_asset = {
                **release_payload,
                "assets": [release_payload["assets"][0]],
                "body": f"Release notes\nSHA-256: {good_sha}\n",
            }
            opener.responses[api_url] = json.dumps(release_no_sha_asset).encode("utf-8")
            info_body_sha, _ = svc.check_for_update(force=True)
            self.assertIsNotNone(info_body_sha)
            self.assertEqual(info_body_sha.sha256_expected, good_sha)

            # Up-to-date release returns None
            opener.responses[api_url] = json.dumps({**release_payload, "tag_name": "v2.0.0"}).encode("utf-8")
            info_same, status_same = svc.check_for_update(force=True)
            self.assertIsNone(info_same)
            self.assertIn("latest", status_same.lower())

            # HTTP 404, 403, and offline URLError degrade gracefully
            opener.responses[api_url] = urllib.error.HTTPError(api_url, 404, "Not Found", {}, None)
            info_404, msg_404 = svc.check_for_update(force=True)
            self.assertIsNone(info_404)
            self.assertIn("no published", msg_404.lower())

            opener.responses[api_url] = urllib.error.HTTPError(api_url, 403, "Rate limit", {}, None)
            info_403, msg_403 = svc.check_for_update(force=True)
            self.assertIsNone(info_403)
            self.assertIn("rate limit", msg_403.lower())

            opener.responses[api_url] = urllib.error.URLError("offline")
            info_off, msg_off = svc.check_for_update(force=True)
            self.assertIsNone(info_off)
            self.assertIn("internet", msg_off.lower())

        self.assertEqual(self.db.open_connection_count, 0)

        # Translations include updater labels
        from i18n.translations import TRANSLATIONS
        for lang in ("en", "si"):
            for k in ("updates_title", "update_available", "update_now", "update_later", "check_updates"):
                self.assertIn(k, TRANSLATIONS[lang])
                self.assertTrue(bool(TRANSLATIONS[lang][k].strip()))

        # Inno Setup upgrade flags and CI checksum publishing
        iss = (ROOT / "installer" / "ALStudyManager.iss").read_text(encoding="utf-8")
        self.assertIn("#ifndef MyAppVersion", iss)
        self.assertIn("UsePreviousAppDir=yes", iss)
        self.assertIn("ShouldRelaunch", iss)
        self.assertIn("RELAUNCH", iss)

        wf = (ROOT / ".github" / "workflows" / "build-windows-installer.yml").read_text(encoding="utf-8")
        self.assertIn("/DMyAppVersion=$ver", wf)
        self.assertIn("Get-FileHash -Path $setupPath -Algorithm SHA256", wf)
        self.assertIn("SHA256SUMS.txt", wf)
        self.assertIn("RELEASE_NOTES.md", wf)

    def test_v3_practice_questions_daily_checklist_gamification_and_analytics(self) -> None:
        from datetime import date, timedelta
        from config import DEFAULT_SLOT_COUNTS, PAST_PAPER_YEARS, get_subject_visual
        from database.repositories import AnalyticsRepository, DailyPracticeRepository, QuestionRepository
        from services.gamification_service import GamificationService, compute_streaks

        # Verify subject-wise colors distinct across all 4 subjects
        colors = {
            get_subject_visual(sid)["color"]
            for sid in ("subj-pure-math", "subj-applied-math", "subj-physics", "subj-ict")
        }
        self.assertEqual(len(colors), 4)
        self.assertEqual(PAST_PAPER_YEARS[0], 2010)
        self.assertEqual(PAST_PAPER_YEARS[-1], 2026)

        q_repo = QuestionRepository(self.db)
        d_repo = DailyPracticeRepository(self.db)
        a_repo = AnalyticsRepository(self.db)
        gam = GamificationService(self.db)

        # Ensure year slots: Pure 10 short, Applied 10 short, Physics 50 MCQ, ICT 50 MCQ
        self.assertEqual(q_repo.ensure_year_slots("subj-pure-math", 2024, "short", DEFAULT_SLOT_COUNTS[("subj-pure-math", "short")]), 10)
        self.assertEqual(q_repo.ensure_year_slots("subj-pure-math", 2023, "short", 10), 10)
        self.assertEqual(q_repo.ensure_year_slots("subj-applied-math", 2024, "short", 10), 10)
        self.assertEqual(q_repo.ensure_year_slots("subj-physics", 2024, "mcq", 50), 50)
        self.assertEqual(q_repo.ensure_year_slots("subj-ict", 2024, "mcq", 50), 50)
        # Re-initializing must not create duplicates
        self.assertEqual(q_repo.ensure_year_slots("subj-pure-math", 2024, "short", 10), 0)

        # Verify slots are blank (zero fake exam questions)
        pure_2024 = q_repo.list_questions(subject_id="subj-pure-math", year=2024, question_type="short")
        self.assertEqual(len(pure_2024), 10)
        self.assertEqual(pure_2024[0]["question_text"], "")

        # Smart daily checklist defaults to 15 (3 Pure, 3 Applied, 5 Physics, 4 ICT)
        self.assertEqual(d_repo.get_target(), 15)
        self.assertEqual(sum(d_repo.get_distribution().values()), 15)
        today = date.today().isoformat()
        added = d_repo.generate_smart_checklist(today)
        self.assertEqual(added, 15)
        # Generating again must not duplicate items already queued for the same day
        self.assertEqual(d_repo.generate_smart_checklist(today), 0)

        items = d_repo.list_for_date(today)
        self.assertEqual(len(items), 15)
        # Pure Maths picks across both 2024 and 2023 (round-robin!)
        pure_years = {i["year"] for i in items if i["subject_id"] == "subj-pure-math"}
        self.assertEqual(pure_years, {2024, 2023})

        # Complete 10 questions and verify real streak + "First 10 Questions" badge unlock ONLY
        for it in items[:10]:
            d_repo.set_item_completed(it["item_id"], True)
        # Uncheck one and re-check to ensure toggle works cleanly
        d_repo.set_item_completed(items[0]["item_id"], False)
        self.assertEqual(q_repo.count_summary()["completed"], 9)
        d_repo.set_item_completed(items[0]["item_id"], True)
        self.assertEqual(q_repo.count_summary()["completed"], 10)

        # MCQ choice selection persists
        phy_item = next(i for i in items if i["subject_id"] == "subj-physics")
        q_repo.set_selected_answer(phy_item["id"], "c")
        self.assertEqual(q_repo.get_by_id(phy_item["id"])["selected_answer"], "C")

        # Analytics returns real data for all 6 charts (with full 2,122 syllabus baseline preserved)
        metrics = a_repo.get_dashboard_metrics()
        self.assertEqual(metrics["total_questions"], 2122)
        self.assertEqual(metrics["completed_questions"], 10)
        self.assertEqual(len(metrics["weekly_activity"]), 7)
        self.assertEqual(len(metrics["monthly_progress"]), 30)
        self.assertEqual(len(metrics["yearly_progress"]), 17)  # 2010..2026 inclusive
        self.assertEqual(len(metrics["study_time_daily"]), 7)
        self.assertEqual(len(metrics["study_time_weekly"]), 6)
        self.assertEqual(len(metrics["study_time_monthly"]), 6)

        res = gam.evaluate(metrics)
        self.assertEqual(res["current_streak"], 1)
        by_id = {b["id"]: b for b in res["badges"]}
        self.assertTrue(by_id["first_10"]["unlocked"])
        self.assertFalse(by_id["completed_50"]["unlocked"])
        self.assertFalse(by_id["streak_7"]["unlocked"])

        # Pure streak calculation test
        d0 = date(2026, 12, 25)
        s_dates = {(d0 - timedelta(days=k)).isoformat() for k in range(7)}
        cur_s, best_s = compute_streaks(s_dates, reference_date=d0)
        self.assertEqual((cur_s, best_s), (7, 7))

        # Practice questions CSV export/import deduplication by composite key
        csv_path = Path(self.tmp.name) / "pq.csv"
        self.csv.write_sample_template("practice_questions", csv_path)
        prev = self.csv.preview_import("practice_questions", csv_path)
        self.assertEqual(prev.error_count, 0)
        self.assertEqual(prev.rows[0].action, "update")  # matches Physics 2024 MCQ #1 slot!
        summary = self.csv.apply_import(prev, mode="update")
        self.assertEqual(summary.updated, 1)
        self.assertEqual(q_repo.count_summary()["total"], 130)  # no duplicate created!

        # PaperRepository year filter
        self.papers.upsert({"category": "past", "subject_id": "subj-physics", "paper_name": "P2020", "year": 2020})
        self.papers.upsert({"category": "past", "subject_id": "subj-physics", "paper_name": "P2024", "year": 2024})
        self.assertEqual(len(self.papers.list_papers("past", year=2024)), 1)
        self.assertEqual(len(self.papers.list_papers("past", year=2020)), 1)

        # Canonical slot counts: MCQ=50, Structured=4 (Physics & ICT only), Short=10 (Pure & Applied)
        from config import QUESTION_TYPES_BY_SUBJECT, get_slot_count
        self.assertEqual([k for k, _ in QUESTION_TYPES_BY_SUBJECT["subj-pure-math"]], ["short"])
        self.assertEqual([k for k, _ in QUESTION_TYPES_BY_SUBJECT["subj-applied-math"]], ["short"])
        self.assertEqual([k for k, _ in QUESTION_TYPES_BY_SUBJECT["subj-physics"]], ["mcq", "structured"])
        self.assertEqual([k for k, _ in QUESTION_TYPES_BY_SUBJECT["subj-ict"]], ["mcq", "structured"])
        self.assertEqual(get_slot_count("subj-physics", "mcq"), 50)
        self.assertEqual(get_slot_count("subj-ict", "mcq"), 50)
        self.assertEqual(get_slot_count("subj-pure-math", "short"), 10)
        self.assertEqual(get_slot_count("subj-applied-math", "short"), 10)
        self.assertEqual(get_slot_count("subj-physics", "structured"), 4)
        self.assertEqual(get_slot_count("subj-ict", "structured"), 4)

        # Instant one-click box toggle (auto-creates slot if missing) + year summary map
        q_repo.toggle_number_slot("subj-physics", 2022, "structured", 2, True, event_date=today)
        ysum = q_repo.get_year_summary_map("subj-physics", "structured")
        self.assertEqual(ysum[2022], (1, 4))

        # Bulk tick & clear on 2021 Structured (4 boxes)
        q_repo.bulk_set_completed("subj-ict", 2021, "structured", 4, True, event_date=today)
        self.assertEqual(q_repo.get_year_summary_map("subj-ict", "structured")[2021], (4, 4))
        q_repo.bulk_set_completed("subj-ict", 2021, "structured", 4, False, event_date=today)
        self.assertEqual(q_repo.get_year_summary_map("subj-ict", "structured")[2021], (0, 4))

        # Practice Analysis shows exact completed/remaining numbers per year & subject
        analysis = q_repo.get_practice_analysis(focus_date=today)
        phy_2022_s = next(
            r for r in analysis["by_paper_year"]
            if r["subject_id"] == "subj-physics" and r["year"] == 2022 and r["question_type"] == "structured"
        )
        self.assertEqual(phy_2022_s["completed_numbers"], [2])
        self.assertEqual(phy_2022_s["remaining_numbers"], [1, 3, 4])
        self.assertEqual(phy_2022_s["pct"], 25)

    def test_v4_youtube_player_google_json_colors_dark_mode_and_home_widgets(self) -> None:
        import importlib.util
        import json

        from config import DARK_PALETTE, DEFAULT_HOME_WIDGETS, HOME_WIDGET_CATALOG, get_subject_visual
        from database.repositories import SettingsRepository
        from services.google_calendar_service import (
            GoogleCalendarError,
            GoogleCalendarService,
            normalize_credentials_payload,
        )

        # 1. Pure dark palette (black / neutral zinc, not bluish-navy)
        self.assertEqual(DARK_PALETTE["bg_main"], "#000000")
        self.assertEqual(DARK_PALETTE["shell"], "#050507")
        self.assertEqual(DARK_PALETTE["card"], "#0B0B0E")
        self.assertEqual(DARK_PALETTE["soft_card"], "#121216")

        # 2. 4 distinct subject colors for the 4 A/L subjects
        subj_colors = {
            sid: get_subject_visual(sid, theme="dark")["color"]
            for sid in ("subj-pure-math", "subj-applied-math", "subj-physics", "subj-ict")
        }
        self.assertEqual(len(set(subj_colors.values())), 4)
        self.assertEqual(subj_colors["subj-pure-math"], "#2563EB")
        self.assertEqual(subj_colors["subj-applied-math"], "#8B5CF6")
        self.assertEqual(subj_colors["subj-physics"], "#14B8A6")
        self.assertEqual(subj_colors["subj-ict"], "#F59E0B")

        # 3. Class recording_url persisted cleanly in SQLite schema v4
        saved_cls = self.classes.upsert(
            {
                "id": "cls-rec-01",
                "class_name": "Physics Mechanics Recording",
                "subject_id": "subj-physics",
                "teacher_name": "Mr. Perera",
                "day_of_week": "Saturday",
                "start_time": "08:00",
                "end_time": "10:00",
                "meeting_url": "https://zoom.us/j/123",
                "recording_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "reminder_minutes": 15,
            }
        )
        self.assertEqual(saved_cls["recording_url"], "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        loaded_cls = self.classes.get_by_id("cls-rec-01")
        self.assertIsNotNone(loaded_cls)
        self.assertEqual(loaded_cls["recording_url"], "https://www.youtube.com/watch?v=dQw4w9WgXcQ")

        # 4. Google OAuth credentials normalization accepts both 'installed' and 'web' JSONs
        installed_norm, ports_inst = normalize_credentials_payload(
            {
                "installed": {
                    "client_id": "12345.apps.googleusercontent.com",
                    "client_secret": "sec-abc",
                    "redirect_uris": ["http://localhost"],
                }
            }
        )
        self.assertIn("installed", installed_norm)
        self.assertEqual(ports_inst, [])

        web_norm, ports_web = normalize_credentials_payload(
            {
                "web": {
                    "client_id": "99999.apps.googleusercontent.com",
                    "client_secret": "sec-web",
                    "redirect_uris": ["http://localhost:8080/callback"],
                }
            }
        )
        self.assertIn("installed", web_norm)
        self.assertEqual(web_norm["installed"]["client_id"], "99999.apps.googleusercontent.com")
        self.assertEqual(ports_web, [8080])

        with self.assertRaises(GoogleCalendarError):
            normalize_credentials_payload({"type": "service_account", "client_email": "bot@example.iam.gserviceaccount.com"})

        cred_dest = Path(self.tmp.name) / "google" / "credentials.json"
        tok_dest = Path(self.tmp.name) / "google" / "token.json"
        web_json_src = Path(self.tmp.name) / "client_secret_web.json"
        web_json_src.write_text(
            json.dumps(
                {
                    "web": {
                        "client_id": "7777.apps.googleusercontent.com",
                        "client_secret": "sec-777",
                        "redirect_uris": ["http://127.0.0.1:8765"],
                    }
                }
            ),
            encoding="utf-8",
        )
        g_svc = GoogleCalendarService(self.db, credentials_path=cred_dest, token_path=tok_dest)
        g_svc.import_credentials_file(web_json_src)
        stored_cred = json.loads(cred_dest.read_text(encoding="utf-8"))
        self.assertIn("installed", stored_cred)
        self.assertEqual(stored_cred["installed"]["client_id"], "7777.apps.googleusercontent.com")

        # 5. Home widget settings defaults & persistence
        settings_repo = SettingsRepository(self.db)
        all_settings = settings_repo.all()
        self.assertEqual(json.loads(all_settings["home_widgets"]), DEFAULT_HOME_WIDGETS)
        self.assertIn("exam_countdown", [w["id"] for w in HOME_WIDGET_CATALOG])
        custom_widgets = ["exam_countdown", "kpi_cards"]
        settings_repo.set("home_widgets", json.dumps(custom_widgets))
        self.assertEqual(json.loads(settings_repo.get("home_widgets", "[]")), custom_widgets)

        # 6. UI YouTube player & widget parser checks when PySide6 is present
        if importlib.util.find_spec("PySide6") is not None:
            from ui.dashboard_view import parse_home_widget_ids
            from ui.youtube_player import (
                build_focus_player_html,
                build_youtube_focus_injection_script,
                extract_youtube_video_id,
            )

            self.assertEqual(extract_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ"), "dQw4w9WgXcQ")
            self.assertEqual(extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ"), "dQw4w9WgXcQ")
            self.assertEqual(extract_youtube_video_id("https://www.youtube.com/live/dQw4w9WgXcQ?si=1"), "dQw4w9WgXcQ")
            html_doc = build_focus_player_html("dQw4w9WgXcQ", "Calculus Lecture", dark=True)
            self.assertIn("rel: 0", html_doc)
            self.assertIn('host: "https://www.youtube.com"', html_doc)
            self.assertIn("window.togglePlay", html_doc)
            self.assertIn("window.setQuality", html_doc)
            self.assertIn("window.setSpeed", html_doc)
            self.assertIn("window.skipBy", html_doc)
            self.assertIn("window.toggleFullscreen", html_doc)
            self.assertIn("end-shield", html_doc)
            focus_js = build_youtube_focus_injection_script()
            self.assertIn("__alFocusSkip", focus_js)
            self.assertIn("__alFocusSpeed", focus_js)
            self.assertIn("__alFocusQuality", focus_js)
            self.assertIn("#al-end-shield", focus_js)
            self.assertEqual(parse_home_widget_ids(json.dumps(["exam_countdown", "unknown_id", "kpi_cards"])), ["exam_countdown", "kpi_cards"])

    def test_v5_daily_question_bank_and_dashboard_sync(self) -> None:
        from datetime import date, timedelta

        from config import DAILY_QUESTION_BANK, SUBJECT_PAPER_YEARS, SYLLABUS_TOTAL_QUESTIONS
        from database.repositories import AnalyticsRepository, DailyQuestionBankRepository
        from services.gamification_service import GamificationService

        # Exact syllabus target totals:
        # Physics 2010-2026: 17*50 + 17*4 = 850 + 68 = 918
        # ICT 2011-2026:     16*50 + 16*4 = 800 + 64 = 864
        # Pure 2010-2026:    17*10 = 170
        # Applied 2010-2026: 17*10 = 170 -> Total = 2,122
        self.assertEqual(SUBJECT_PAPER_YEARS["subj-ict"][0], 2011)
        self.assertEqual(SUBJECT_PAPER_YEARS["subj-ict"][-1], 2026)
        self.assertEqual(len(SUBJECT_PAPER_YEARS["subj-ict"]), 16)
        self.assertEqual(SUBJECT_PAPER_YEARS["subj-physics"][0], 2010)
        self.assertEqual(len(SUBJECT_PAPER_YEARS["subj-physics"]), 17)
        self.assertEqual(SYLLABUS_TOTAL_QUESTIONS, 2122)

        targets = {(e["subject_id"], e["question_type"]): int(e["target"]) for e in DAILY_QUESTION_BANK}
        self.assertEqual(targets[("subj-physics", "mcq")], 850)
        self.assertEqual(targets[("subj-physics", "structured")], 68)
        self.assertEqual(targets[("subj-ict", "mcq")], 800)
        self.assertEqual(targets[("subj-ict", "structured")], 64)
        self.assertEqual(targets[("subj-pure-math", "short")], 170)
        self.assertEqual(targets[("subj-applied-math", "short")], 170)

        bank = DailyQuestionBankRepository(self.db)
        analytics = AnalyticsRepository(self.db)
        gam = GamificationService(self.db)

        today = date.today().isoformat()
        yesterday = (date.today() - timedelta(days=1)).isoformat()

        # Baseline fresh Dashboard shows 2,122 total questions, 0 completed
        m0 = analytics.get_dashboard_metrics(reference_date=date.today())
        self.assertEqual(m0["total_questions"], 2122)
        self.assertEqual(m0["completed_questions"], 0)

        # ICT 2010 does not exist -> ignored safely
        bank.toggle_tick("subj-ict", 2010, "mcq", 1, True, log_date=today)
        # Valid ticks across years
        bank.toggle_tick("subj-physics", 2024, "mcq", 1, True, log_date=today)
        bank.toggle_tick("subj-physics", 2024, "mcq", 2, True, log_date=today)
        bank.toggle_tick("subj-physics", 2024, "mcq", 2, False, log_date=today)  # untick
        bank.bulk_set_year("subj-ict", 2023, "structured", True, log_date=today)  # +4
        bank.bulk_set_year("subj-pure-math", 2022, "short", True, log_date=yesterday)  # +10
        bank.toggle_tick("subj-applied-math", 2010, "short", 5, True, log_date=today)  # +1

        ov_today = bank.get_overview(today)
        self.assertEqual(ov_today["total_completed"], 1 + 4 + 10 + 1)
        self.assertEqual(ov_today["total_remaining"], 2122 - 16)
        self.assertEqual(ov_today["date_total"], 6)

        # Dashboard analytics + yearly progress + streaks sync live
        m1 = analytics.get_dashboard_metrics(reference_date=date.today())
        self.assertEqual(m1["total_questions"], 2122)
        self.assertEqual(m1["completed_questions"], 16)
        self.assertEqual(m1["today_completed"], 6)
        self.assertEqual(m1["active_question_dates"][today], 6)
        self.assertEqual(m1["active_question_dates"][yesterday], 10)
        subj_done = {s["id"]: s["completed"] for s in m1["subject_performance"]}
        self.assertEqual(subj_done["subj-physics"], 1)
        self.assertEqual(subj_done["subj-ict"], 4)
        self.assertEqual(subj_done["subj-pure-math"], 10)
        self.assertEqual(subj_done["subj-applied-math"], 1)
        yr_done = {y["year"]: y["completed"] for y in m1["yearly_progress"]}
        self.assertEqual(yr_done[2024], 1)
        self.assertEqual(yr_done[2023], 4)
        self.assertEqual(yr_done[2022], 10)
        self.assertEqual(yr_done[2010], 1)

        gam_res = gam.evaluate(m1)
        self.assertEqual(gam_res["current_streak"], 2)

        # Verify question_analysis per-subject & per-type breakdown
        qa = m1["question_analysis"]
        self.assertEqual(qa["total_questions"], 2122)
        self.assertEqual(qa["completed"], 16)
        self.assertEqual(qa["remaining"], 2106)
        qa_by_id = {s["id"]: s for s in qa["by_subject"]}
        self.assertEqual(qa_by_id["subj-physics"]["completed"], 1)
        self.assertEqual(qa_by_id["subj-physics"]["target"], 918)
        self.assertEqual(qa_by_id["subj-physics"]["remaining"], 917)
        self.assertEqual(qa_by_id["subj-ict"]["completed"], 4)
        self.assertEqual(qa_by_id["subj-ict"]["target"], 864)

        # Verify merged deduplication across practice_questions & syllabus_question_ticks
        from database.repositories import QuestionRepository

        q_repo = QuestionRepository(self.db)
        # Same question (#1 in Physics 2024 MCQ) must NOT double-count
        q_repo.toggle_number_slot("subj-physics", 2024, "mcq", 1, True, event_date=today)
        m_dup = analytics.get_dashboard_metrics(reference_date=date.today())
        self.assertEqual(m_dup["completed_questions"], 16)
        self.assertEqual(m_dup["today_completed"], 6)

        # New question (#3 in Physics 2024 MCQ) from Papers Practice adds +1 cleanly to both Dashboard & Daily Questions
        q_repo.toggle_number_slot("subj-physics", 2024, "mcq", 3, True, event_date=today)
        m_merged = analytics.get_dashboard_metrics(reference_date=date.today())
        self.assertEqual(m_merged["completed_questions"], 17)
        self.assertEqual(m_merged["today_completed"], 7)
        self.assertEqual(m_merged["question_analysis"]["remaining"], 2122 - 17)
        ov_merged = bank.get_overview(today)
        self.assertEqual(ov_merged["total_completed"], 17)

        # Unticking #3 from Daily Questions clears practice_questions completion too
        bank.toggle_tick("subj-physics", 2024, "mcq", 3, False, log_date=today)
        m_after_untick = analytics.get_dashboard_metrics(reference_date=date.today())
        self.assertEqual(m_after_untick["completed_questions"], 16)
        self.assertEqual(q_repo.count_summary()["completed"], 1)

    def test_google_calendar_stdlib_fallback_and_bundling(self) -> None:
        import io
        import json
        import time
        import urllib.error
        from datetime import date
        from unittest.mock import patch

        from database.repositories import CalendarEventRepository
        from services import google_calendar_service as gcs

        cal_repo = CalendarEventRepository(self.db)
        cred_path = Path(self.tmp.name) / "google_fallback" / "credentials.json"
        tok_path = Path(self.tmp.name) / "google_fallback" / "token.json"
        cred_path.parent.mkdir(parents=True, exist_ok=True)
        cred_path.write_text(
            json.dumps(
                {
                    "installed": {
                        "client_id": "test-client-id.apps.googleusercontent.com",
                        "client_secret": "test-client-secret",
                        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                        "token_uri": "https://oauth2.googleapis.com/token",
                        "redirect_uris": ["http://localhost"],
                    }
                }
            ),
            encoding="utf-8",
        )
        tok_path.write_text(
            json.dumps(
                {
                    "token": "expired-access-token",
                    "refresh_token": "valid-refresh-token",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "client_id": "test-client-id.apps.googleusercontent.com",
                    "client_secret": "test-client-secret",
                    "scopes": gcs.GOOGLE_CALENDAR_SCOPES,
                    "expiry": "2020-01-01T00:00:00Z",
                }
            ),
            encoding="utf-8",
        )

        # Even if Google SDK libraries are absent (e.g. stripped in frozen env), service remains usable
        with patch.object(gcs.GoogleCalendarService, "_sdk_available", return_value=False):
            svc = gcs.GoogleCalendarService(self.db, credentials_path=cred_path, token_path=tok_path)
            self.assertTrue(svc.libraries_available())
            self.assertTrue(svc.is_connected())

            calls: list[tuple[str, str]] = []

            class _FakeResp:
                def __init__(self, payload: dict) -> None:
                    self._raw = json.dumps(payload).encode("utf-8")

                def read(self) -> bytes:
                    return self._raw

                def __enter__(self):
                    return self

                def __exit__(self, *_args):
                    return False

            def fake_urlopen(req, context=None, timeout=25):
                method = req.get_method()
                url = req.full_url
                calls.append((method, url))
                if "oauth2.googleapis.com/token" in url:
                    return _FakeResp({"access_token": "fresh-access-token", "expires_in": 3600})
                if method == "GET" and "/users/me/calendarList/primary" in url:
                    return _FakeResp({"id": "student@example.com"})
                if method == "GET" and "/calendars/primary/events" in url:
                    return _FakeResp({"items": []})
                if method == "POST" and "/calendars/primary/events" in url:
                    return _FakeResp({"id": "g-evt-999"})
                if method == "DELETE":
                    raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b"not found"))
                return _FakeResp({})

            ev = cal_repo.upsert(
                {
                    "id": "cal-stdlib-1",
                    "title": "Pure Math Integration",
                    "event_type": "study",
                    "subject_id": "subj-pure-math",
                    "event_date": date.today().isoformat(),
                    "start_time": "10:00",
                    "end_time": "11:30",
                    "description": "Practice",
                }
            )
            svc.queue_event_upsert(ev)
            with patch.object(gcs.urllib.request, "urlopen", side_effect=fake_urlopen):
                cal_api = svc._get_stdlib_service()
                email = svc._fetch_account_email(cal_api)
                self.assertEqual(email, "student@example.com")
                synced = svc.sync_pending()
                self.assertEqual(synced["synced"], 1)
                self.assertEqual(synced["failed"], 0)

                # Verify refresh wrote fresh token into token.json
                updated_tok = json.loads(tok_path.read_text(encoding="utf-8"))
                self.assertEqual(updated_tok["token"], "fresh-access-token")

                # Verify 404 error adapter maps cleanly via _StdlibHttpError
                with self.assertRaises(gcs._StdlibHttpError) as ctx:
                    cal_api.events().delete(calendarId="primary", eventId="missing-evt").execute()
                self.assertEqual(ctx.exception.resp.status, 404)

            updated_ev = cal_repo.get_by_id(ev["id"])
            self.assertEqual(updated_ev["google_event_id"], "g-evt-999")
            self.assertTrue(any("POST" == m and "/calendars/primary/events" in u for m, u in calls))

        # Verify build_exe.spec uses collect_all for Google libraries and youtube/dashboard fixes are intact
        spec_text = (ROOT / "build_exe.spec").read_text(encoding="utf-8")
        self.assertIn("collect_all(pkg)", spec_text)
        for pkg in ("googleapiclient", "google.auth", "google_auth_oauthlib", "certifi"):
            self.assertIn(f'"{pkg}"', spec_text)

        yt_text = (ROOT / "ui" / "youtube_player.py").read_text(encoding="utf-8")
        self.assertIn("fullScreenRequested", yt_text)
        self.assertIn("_FullscreenStageWindow", yt_text)

        dash_text = (ROOT / "ui" / "dashboard_view.py").read_text(encoding="utf-8")
        self.assertIn("quick_task_input", dash_text)
        self.assertIn("tasks_done_badge", dash_text)


if __name__ == "__main__":
    unittest.main()
