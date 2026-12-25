"""Real Google Calendar API v3 integration for Windows desktop (Installed App OAuth 2.0).

Uses official Google libraries:
- google-api-python-client
- google-auth
- google-auth-oauthlib
- google-auth-httplib2

Security guarantees:
- Never hardcodes client secrets or tokens.
- Never marks the app as connected until real OAuth authorization succeeds.
- Stores user-specific token.json strictly inside %LOCALAPPDATA%/ALStudyManager/google/
  (excluded from PyInstaller EXE packages).
- Uses least-privilege scope: https://www.googleapis.com/auth/calendar.events.owned
- Works completely offline by queueing changes in SQLite google_calendar_sync_queue.
"""

from __future__ import annotations

import json
import shutil
import socket
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from config import GOOGLE_CREDENTIALS_PATH, GOOGLE_TOKEN_PATH
from database.db import DatabaseManager, utc_now_iso
from database.repositories import (
    CalendarEventRepository,
    ClassRepository,
    GoogleSyncQueueRepository,
    SettingsRepository,
    SubjectRepository,
    TimetableRepository,
)

# Least-privilege scope: create, view, update, and delete events on calendars the user owns.
GOOGLE_CALENDAR_SCOPES = ["https://www.googleapis.com/auth/calendar.events.owned"]

WEEKDAY_TO_BYDAY = {
    "Monday": "MO",
    "Tuesday": "TU",
    "Wednesday": "WE",
    "Thursday": "TH",
    "Friday": "FR",
    "Saturday": "SA",
    "Sunday": "SU",
}


class GoogleCalendarError(Exception):
    """Typed error raised by Google Calendar authentication or synchronization."""

    def __init__(self, message: str, *, code: str = "error", needs_reauth: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.needs_reauth = needs_reauth


def _local_timezone_name() -> str:
    tz = datetime.now().astimezone().tzinfo
    name = getattr(tz, "key", None)
    if name:
        return str(name)
    return "Asia/Colombo"


def _next_date_for_weekday(day_name: str, reference: date | None = None) -> date:
    ref = reference or date.today()
    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    if day_name not in weekdays:
        return ref
    target_idx = weekdays.index(day_name)
    delta = (target_idx - ref.weekday()) % 7
    return ref + timedelta(days=delta)


class GoogleCalendarService:
    """Handles OAuth 2.0 Installed App auth, deduplicated event sync, and offline retries."""

    def __init__(
        self,
        db: DatabaseManager,
        credentials_path: Path | str | None = None,
        token_path: Path | str | None = None,
    ) -> None:
        self.db = db
        self.credentials_path = Path(credentials_path) if credentials_path else GOOGLE_CREDENTIALS_PATH
        self.token_path = Path(token_path) if token_path else GOOGLE_TOKEN_PATH
        self.settings_repo = SettingsRepository(db)
        self.events_repo = CalendarEventRepository(db)
        self.classes_repo = ClassRepository(db)
        self.timetable_repo = TimetableRepository(db)
        self.subjects_repo = SubjectRepository(db)
        self.queue_repo = GoogleSyncQueueRepository(db)

        # Optional test/runtime injection hook for Google API service resource
        self._service_override: Any = None
        self._last_error: str = ""

    def libraries_available(self) -> bool:
        """Return True if google-api-python-client and google-auth-oauthlib are installed."""
        try:
            import google.auth  # noqa: F401
            import google_auth_oauthlib.flow  # noqa: F401
            import googleapiclient.discovery  # noqa: F401
            return True
        except ImportError:
            return False

    def has_credentials_file(self) -> bool:
        return self.credentials_path.exists() and self.credentials_path.stat().st_size > 10

    def import_credentials_file(self, source_path: Path | str) -> Path:
        """Validate and copy a user-downloaded Google Desktop OAuth credentials.json file."""
        src = Path(source_path)
        if not src.exists():
            raise GoogleCalendarError(f"Credentials file not found: {src}", code="missing_credentials")
        try:
            parsed = json.loads(src.read_text(encoding="utf-8"))
        except Exception as exc:
            raise GoogleCalendarError(f"Invalid credentials JSON file: {exc}", code="invalid_credentials") from exc

        if "installed" not in parsed:
            raise GoogleCalendarError(
                "This file is not a Desktop App OAuth client JSON (missing 'installed' section). "
                "Create an OAuth Client ID with Application type = 'Desktop app' in Google Cloud Console.",
                code="invalid_credentials",
            )
        self.credentials_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, self.credentials_path)
        return self.credentials_path

    def is_connected(self) -> bool:
        """Only returns True when a real authorized token exists (or service override is injected)."""
        if self._service_override is not None:
            return True
        return self.token_path.exists() and self.token_path.stat().st_size > 10

    def get_status(self) -> dict[str, Any]:
        return {
            "libraries_installed": self.libraries_available(),
            "has_credentials": self.has_credentials_file(),
            "credentials_path": str(self.credentials_path),
            "connected": self.is_connected(),
            "email": self.settings_repo.get("google_connected_email", "") if self.is_connected() else "",
            "last_sync_at": self.settings_repo.get("google_last_sync_at", ""),
            "pending_count": self.queue_repo.count_pending(),
            "auto_sync": self.settings_repo.get("google_auto_sync", "true").lower() == "true",
            "default_reminder_minutes": int(self.settings_repo.get("default_reminder_minutes", "15") or 15),
            "last_error": self._last_error,
        }

    def connect(self) -> dict[str, Any]:
        """Launch Google's official Installed Application browser OAuth 2.0 flow."""
        if not self.libraries_available():
            raise GoogleCalendarError(
                "Google API libraries are not installed. Run: pip install -r requirements.txt",
                code="missing_libraries",
            )
        if not self.has_credentials_file():
            raise GoogleCalendarError(
                f"Google OAuth credentials.json not found.\n"
                f"Place your Desktop App OAuth JSON file at:\n{self.credentials_path}",
                code="missing_credentials",
            )

        from google_auth_oauthlib.flow import InstalledAppFlow

        try:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(self.credentials_path),
                GOOGLE_CALENDAR_SCOPES,
            )
            creds = flow.run_local_server(
                port=0,
                prompt="select_account",
                open_browser=True,
                success_message="Google Calendar connected! You may close this browser tab and return to A/L Study Manager.",
            )
        except Exception as exc:
            self._last_error = str(exc)
            raise GoogleCalendarError(f"Google sign-in failed or was cancelled: {exc}", code="oauth_failed") from exc

        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(creds.to_json(), encoding="utf-8")

        service = self._build_service(creds)
        email = self._fetch_account_email(service)
        self.settings_repo.set("google_connected_email", email)
        self._last_error = ""
        return {"connected": True, "email": email}

    def disconnect(self) -> None:
        """Delete local OAuth token without removing any local SQLite study records."""
        if self.token_path.exists():
            try:
                self.token_path.unlink()
            except OSError:
                pass
        self._service_override = None
        self.settings_repo.set("google_connected_email", "")
        self._last_error = ""

    def _get_service(self) -> Any:
        if self._service_override is not None:
            return self._service_override
        if not self.libraries_available():
            raise GoogleCalendarError("Google API libraries are not installed.", code="missing_libraries")
        if not self.token_path.exists():
            raise GoogleCalendarError("Google Calendar is not connected.", code="not_connected", needs_reauth=True)

        from google.auth.exceptions import RefreshError
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        try:
            creds = Credentials.from_authorized_user_file(str(self.token_path), GOOGLE_CALENDAR_SCOPES)
            if not creds.valid:
                if creds.expired and creds.refresh_token:
                    creds.refresh(Request())
                    self.token_path.write_text(creds.to_json(), encoding="utf-8")
                else:
                    raise GoogleCalendarError(
                        "Google authorization has expired. Please reconnect your Google Account in Settings.",
                        code="token_expired",
                        needs_reauth=True,
                    )
        except RefreshError as exc:
            self._last_error = str(exc)
            raise GoogleCalendarError(
                "Google access was revoked or expired. Please reconnect your Google Account in Settings.",
                code="token_revoked",
                needs_reauth=True,
            ) from exc

        return self._build_service(creds)

    def _build_service(self, creds: Any) -> Any:
        from googleapiclient.discovery import build
        return build("calendar", "v3", credentials=creds, cache_discovery=False)

    def _fetch_account_email(self, service: Any) -> str:
        try:
            cal = service.calendars().get(calendarId="primary").execute()
            return str(cal.get("id") or "")
        except Exception:
            return ""

    def _subject_name_map(self) -> dict[str, str]:
        return {s["id"]: s["name"] for s in self.subjects_repo.list_all(active_only=False)}

    def build_event_payload(self, event: dict[str, Any], subject_name: str = "") -> dict[str, Any]:
        """Build a Google Calendar API v3 event resource with reminders and deduplication key."""
        tz_name = _local_timezone_name()
        title = str(event.get("title") or "Study Event").strip()
        summary = f"{title} ({subject_name})" if subject_name and subject_name != "General" else title

        lines = []
        if subject_name:
            lines.append(f"Subject: {subject_name}")
        etype = str(event.get("event_type") or "study")
        lines.append(f"Category: {etype.capitalize()}")
        meeting_url = str(event.get("meeting_url") or "").strip()
        if meeting_url:
            lines.append(f"Meeting URL: {meeting_url}")
        desc = str(event.get("description") or "").strip()
        if desc:
            lines.extend(["", desc])

        event_date = str(event.get("event_date") or date.today().isoformat())
        start_time = str(event.get("start_time") or "09:00")
        end_time = str(event.get("end_time") or "10:00")
        reminder_minutes = int(event.get("reminder_minutes", 15) or 0)

        payload: dict[str, Any] = {
            "summary": summary,
            "description": "\n".join(lines),
            "location": meeting_url or "",
            "start": {"dateTime": f"{event_date}T{start_time}:00", "timeZone": tz_name},
            "end": {"dateTime": f"{event_date}T{end_time}:00", "timeZone": tz_name},
            "reminders": (
                {
                    "useDefault": False,
                    "overrides": [{"method": "popup", "minutes": reminder_minutes}],
                }
                if reminder_minutes > 0
                else {"useDefault": True}
            ),
            "extendedProperties": {
                "private": {
                    "alStudyManagerId": str(event["id"]),
                    "alEventType": etype,
                    "alSourceKind": str(event.get("source_kind") or "manual"),
                }
            },
        }
        rrule = str(event.get("recurrence_rule") or "").strip()
        if rrule:
            payload["recurrence"] = [rrule if rrule.startswith("RRULE:") else f"RRULE:{rrule}"]
        return payload

    def _classify_api_error(self, exc: Exception) -> GoogleCalendarError:
        """Convert HttpError/socket exceptions into clear actionable GoogleCalendarError."""
        if isinstance(exc, GoogleCalendarError):
            return exc
        if isinstance(exc, (socket.timeout, ConnectionError, OSError)):
            return GoogleCalendarError("No internet connection. Changes are safely queued locally.", code="offline")

        status = getattr(getattr(exc, "resp", None), "status", None)
        if status == 401:
            return GoogleCalendarError(
                "Google authorization expired or revoked. Please reconnect in Settings.",
                code="unauthorized",
                needs_reauth=True,
            )
        if status in (403, 429):
            return GoogleCalendarError(
                "Google Calendar API quota or rate limit reached. Changes remain queued for retry.",
                code="rate_limit",
            )
        return GoogleCalendarError(f"Google Calendar API error: {exc}", code="api_error")

    def _find_remote_by_local_id(self, service: Any, calendar_id: str, local_id: str) -> str | None:
        resp = (
            service.events()
            .list(
                calendarId=calendar_id,
                privateExtendedProperty=f"alStudyManagerId={local_id}",
                showDeleted=False,
                maxResults=5,
            )
            .execute()
        )
        for item in resp.get("items", []):
            if item.get("status") != "cancelled" and item.get("id"):
                return str(item["id"])
        return None

    def _upsert_remote(self, service: Any, event: dict[str, Any], subject_name: str) -> str:
        calendar_id = str(event.get("google_calendar_id") or "primary")
        payload = self.build_event_payload(event, subject_name)
        google_event_id = str(event.get("google_event_id") or "").strip()

        # Deduplication guard: search by stable privateExtendedProperty if we don't have a stored ID.
        if not google_event_id:
            google_event_id = self._find_remote_by_local_id(service, calendar_id, str(event["id"])) or ""

        if google_event_id:
            try:
                updated = (
                    service.events()
                    .patch(calendarId=calendar_id, eventId=google_event_id, body=payload)
                    .execute()
                )
                return str(updated["id"])
            except Exception as exc:
                status = getattr(getattr(exc, "resp", None), "status", None)
                if status not in (404, 410):
                    raise
                # Remote event was deleted manually — recreate cleanly below.

        created = service.events().insert(calendarId=calendar_id, body=payload).execute()
        return str(created["id"])

    def _delete_remote(self, service: Any, calendar_id: str, google_event_id: str) -> None:
        if not google_event_id:
            return
        try:
            service.events().delete(calendarId=calendar_id, eventId=google_event_id).execute()
        except Exception as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status in (404, 410):
                return  # Already deleted remotely
            raise

    def queue_event_upsert(self, event: dict[str, Any]) -> None:
        self.events_repo.mark_sync_status(event["id"], "pending")
        self.queue_repo.enqueue(
            entity_type="calendar_events",
            entity_id=event["id"],
            operation="upsert",
            google_event_id=str(event.get("google_event_id") or ""),
            payload={"id": event["id"], "title": event.get("title", "")},
        )

    def queue_event_delete(self, event: dict[str, Any]) -> None:
        gid = str(event.get("google_event_id") or "").strip()
        if not gid:
            return
        self.queue_repo.enqueue(
            entity_type="calendar_events",
            entity_id=event["id"],
            operation="delete",
            google_event_id=gid,
            payload={"id": event["id"], "calendar_id": event.get("google_calendar_id") or "primary"},
        )

    def materialize_recurring_schedule_events(self) -> list[dict[str, Any]]:
        """Create/update local calendar_events entries for weekly classes & timetable slots without duplicating."""
        created_or_updated: list[dict[str, Any]] = []
        default_rem = int(self.settings_repo.get("default_reminder_minutes", "15") or 15)

        for cls in self.classes_repo.list_all():
            byday = WEEKDAY_TO_BYDAY.get(str(cls["day_of_week"]))
            if not byday:
                continue
            existing = self.events_repo.get_by_source("class", cls["id"])
            next_day = _next_date_for_weekday(str(cls["day_of_week"]))
            payload = {
                "id": existing["id"] if existing else f"evt-cls-{cls['id']}",
                "title": cls["class_name"],
                "event_type": "class",
                "subject_id": cls.get("subject_id"),
                "event_date": existing["event_date"] if existing else next_day.isoformat(),
                "start_time": cls["start_time"],
                "end_time": cls["end_time"],
                "description": f"Teacher: {cls.get('teacher_name', '')}".strip(),
                "meeting_url": cls.get("meeting_url", ""),
                "recurrence_rule": f"RRULE:FREQ=WEEKLY;BYDAY={byday}",
                "reminder_minutes": int(cls.get("reminder_minutes", default_rem)),
                "source_kind": "class",
                "source_id": cls["id"],
                "google_event_id": existing["google_event_id"] if existing else "",
                "sync_status": existing["sync_status"] if existing else "pending",
            }
            changed = (
                not existing
                or existing["title"] != payload["title"]
                or existing["start_time"] != payload["start_time"]
                or existing["end_time"] != payload["end_time"]
                or existing["meeting_url"] != payload["meeting_url"]
                or int(existing["reminder_minutes"]) != int(payload["reminder_minutes"])
                or existing["recurrence_rule"] != payload["recurrence_rule"]
            )
            saved = self.events_repo.upsert(payload)
            if changed:
                self.queue_event_upsert(saved)
            created_or_updated.append(saved)

        for slot in self.timetable_repo.list_all():
            byday = WEEKDAY_TO_BYDAY.get(str(slot["day_of_week"]))
            if not byday:
                continue
            existing = self.events_repo.get_by_source("timetable", slot["id"])
            next_day = _next_date_for_weekday(str(slot["day_of_week"]))
            payload = {
                "id": existing["id"] if existing else f"evt-tt-{slot['id']}",
                "title": slot["title"],
                "event_type": "revision",
                "subject_id": slot.get("subject_id"),
                "event_date": existing["event_date"] if existing else next_day.isoformat(),
                "start_time": slot["start_time"],
                "end_time": slot["end_time"],
                "description": slot.get("notes", ""),
                "meeting_url": "",
                "recurrence_rule": f"RRULE:FREQ=WEEKLY;BYDAY={byday}",
                "reminder_minutes": int(slot.get("reminder_minutes", default_rem)),
                "source_kind": "timetable",
                "source_id": slot["id"],
                "google_event_id": existing["google_event_id"] if existing else "",
                "sync_status": existing["sync_status"] if existing else "pending",
            }
            changed = (
                not existing
                or existing["title"] != payload["title"]
                or existing["start_time"] != payload["start_time"]
                or existing["end_time"] != payload["end_time"]
                or existing["recurrence_rule"] != payload["recurrence_rule"]
            )
            saved = self.events_repo.upsert(payload)
            if changed:
                self.queue_event_upsert(saved)
            created_or_updated.append(saved)

        return created_or_updated

    def sync_pending(self, max_retries: int = 2) -> dict[str, Any]:
        """Process the offline sync queue safely with deduplication and quota retry handling."""
        result: dict[str, Any] = {
            "synced": 0,
            "failed": 0,
            "needs_reauth": False,
            "errors": [],
        }

        try:
            service = self._get_service()
        except GoogleCalendarError as exc:
            self._last_error = str(exc)
            result["needs_reauth"] = exc.needs_reauth
            result["errors"].append(str(exc))
            return result

        subjects = self._subject_name_map()
        pending = self.queue_repo.list_pending()

        for item in pending:
            qid = item["id"]
            op = item["operation"]
            entity_id = item["entity_id"]
            attempt = 0
            while True:
                try:
                    if op == "delete":
                        payload = json.loads(item.get("payload_json") or "{}")
                        cal_id = str(payload.get("calendar_id") or "primary")
                        self._delete_remote(service, cal_id, str(item.get("google_event_id") or ""))
                        self.queue_repo.mark_synced(qid)
                        result["synced"] += 1
                        break

                    event = self.events_repo.get_by_id(entity_id)
                    if not event:
                        # Local event was removed before sync ran — safely resolve queue item.
                        self.queue_repo.mark_synced(qid)
                        break

                    subject_name = subjects.get(str(event.get("subject_id") or ""), "")
                    gid = self._upsert_remote(service, event, subject_name)
                    self.events_repo.mark_synced(entity_id, gid, str(event.get("google_calendar_id") or "primary"))
                    self.queue_repo.mark_synced(qid)
                    result["synced"] += 1
                    break
                except Exception as exc:
                    gerr = self._classify_api_error(exc)
                    if gerr.code == "rate_limit" and attempt < max_retries:
                        attempt += 1
                        time.sleep(0.5 * attempt)
                        continue
                    self.queue_repo.mark_failed(qid, str(gerr))
                    if op == "upsert":
                        self.events_repo.mark_sync_status(entity_id, "error")
                    result["failed"] += 1
                    result["errors"].append(str(gerr))
                    if gerr.needs_reauth:
                        result["needs_reauth"] = True
                        self._last_error = str(gerr)
                        return result
                    break

        if result["failed"] == 0:
            self._last_error = ""
            self.settings_repo.set("google_last_sync_at", utc_now_iso())
            self.queue_repo.clear_synced()
        elif result["errors"]:
            self._last_error = result["errors"][0]

        return result
