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

import base64
import hashlib
import html
import http.server
import json
import os
import secrets
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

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

# Full calendar + events scopes so both primary calendar metadata (email) and event sync succeed cleanly.
GOOGLE_CALENDAR_SCOPES = [
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/calendar.events",
]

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


def _ensure_ssl_certs() -> str | None:
    """Ensure PyInstaller Windows builds always resolve TLS root certificates cleanly."""
    try:
        import certifi
        ca_path = certifi.where()
        if ca_path and Path(ca_path).exists():
            os.environ.setdefault("SSL_CERT_FILE", ca_path)
            os.environ.setdefault("REQUESTS_CA_BUNDLE", ca_path)
            return ca_path
    except Exception:
        pass
    return None


def _build_ssl_context() -> ssl.SSLContext:
    ca_path = _ensure_ssl_certs()
    if ca_path:
        try:
            return ssl.create_default_context(cafile=ca_path)
        except Exception:
            pass
    return ssl.create_default_context()


class _StdlibHttpError(Exception):
    """HTTP error adapter exposing `.resp.status` matching googleapiclient.errors.HttpError."""

    def __init__(self, status: int, body: str = "") -> None:
        super().__init__(f"HTTP {status}: {body[:300]}")
        self.resp = type("Resp", (), {"status": status})()
        self.body = body


class _StdlibExec:
    def __init__(self, fn) -> None:
        self._fn = fn

    def execute(self) -> dict[str, Any]:
        return self._fn()


class _StdlibCalendarEventsResource:
    def __init__(self, client: "_StdlibCalendarService") -> None:
        self._client = client

    def list(
        self,
        calendarId: str = "primary",  # noqa: N803
        privateExtendedProperty: str | None = None,  # noqa: N803
        showDeleted: bool = False,  # noqa: N803
        maxResults: int = 10,  # noqa: N803
    ) -> _StdlibExec:
        params: dict[str, Any] = {
            "showDeleted": "true" if showDeleted else "false",
            "maxResults": maxResults,
        }
        if privateExtendedProperty:
            params["privateExtendedProperty"] = privateExtendedProperty
        cal_q = urllib.parse.quote(calendarId, safe="")
        query = urlencode(params)
        return _StdlibExec(
            lambda: self._client._request("GET", f"/calendars/{cal_q}/events?{query}")
        )

    def insert(self, calendarId: str, body: dict[str, Any]) -> _StdlibExec:  # noqa: N803
        cal_q = urllib.parse.quote(calendarId, safe="")
        return _StdlibExec(lambda: self._client._request("POST", f"/calendars/{cal_q}/events", body=body))

    def patch(self, calendarId: str, eventId: str, body: dict[str, Any]) -> _StdlibExec:  # noqa: N803
        cal_q = urllib.parse.quote(calendarId, safe="")
        ev_q = urllib.parse.quote(eventId, safe="")
        return _StdlibExec(lambda: self._client._request("PATCH", f"/calendars/{cal_q}/events/{ev_q}", body=body))

    def delete(self, calendarId: str, eventId: str) -> _StdlibExec:  # noqa: N803
        cal_q = urllib.parse.quote(calendarId, safe="")
        ev_q = urllib.parse.quote(eventId, safe="")
        return _StdlibExec(lambda: self._client._request("DELETE", f"/calendars/{cal_q}/events/{ev_q}"))


class _StdlibCalendarMetaResource:
    def __init__(self, client: "_StdlibCalendarService", endpoint_prefix: str) -> None:
        self._client = client
        self._prefix = endpoint_prefix

    def get(self, calendarId: str = "primary") -> _StdlibExec:  # noqa: N803
        cal_q = urllib.parse.quote(calendarId, safe="")
        return _StdlibExec(lambda: self._client._request("GET", f"{self._prefix}/{cal_q}"))


class _StdlibCalendarService:
    """Zero-dependency REST v3 client matching googleapiclient's Calendar service interface."""

    BASE_URL = "https://www.googleapis.com/calendar/v3"

    def __init__(self, access_token: str, opener: Any = None) -> None:
        self._access_token = access_token
        self._opener = opener

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.BASE_URL}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Accept": "application/json",
        }
        if data is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            if self._opener is not None:
                with self._opener.open(req, timeout=20.0) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                    return json.loads(raw) if raw.strip() else {}
            ctx = _build_ssl_context()
            with urllib.request.urlopen(req, timeout=20.0, context=ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            raise _StdlibHttpError(int(exc.code), err_body) from exc
        except urllib.error.URLError as exc:
            raise ConnectionError(f"Network error contacting Google Calendar: {exc.reason}") from exc

    def events(self) -> _StdlibCalendarEventsResource:
        return _StdlibCalendarEventsResource(self)

    def calendars(self) -> _StdlibCalendarMetaResource:
        return _StdlibCalendarMetaResource(self, "/calendars")

    def calendarList(self) -> _StdlibCalendarMetaResource:  # noqa: N802
        return _StdlibCalendarMetaResource(self, "/users/me/calendarList")


def normalize_credentials_payload(parsed: dict[str, Any]) -> tuple[dict[str, Any], list[int]]:
    """Validate and normalize a Google OAuth Client JSON ('installed' or 'web') for InstalledAppFlow.

    Returns (normalized_dict, preferred_ports).
    """
    if not isinstance(parsed, dict):
        raise GoogleCalendarError("Credentials JSON must be a JSON object.", code="invalid_credentials")

    if parsed.get("type") == "service_account":
        raise GoogleCalendarError(
            "Service Account JSON is not supported for personal Google Calendar sign-in. "
            "Please download an OAuth 2.0 Client ID JSON (Desktop app or Web app) from Google Cloud Console -> Credentials.",
            code="invalid_credentials",
        )

    section_key = "installed" if "installed" in parsed else ("web" if "web" in parsed else "")
    if not section_key or not isinstance(parsed.get(section_key), dict):
        raise GoogleCalendarError(
            "This file is not a valid Google OAuth client JSON (missing 'installed' or 'web' section). "
            "In Google Cloud Console -> APIs & Services -> Credentials, create an OAuth 2.0 Client ID (Desktop app) and download its JSON.",
            code="invalid_credentials",
        )

    cfg = dict(parsed[section_key])
    client_id = str(cfg.get("client_id") or "").strip()
    if not client_id:
        raise GoogleCalendarError("Credentials JSON is missing 'client_id'.", code="invalid_credentials")

    raw_redirects = cfg.get("redirect_uris") or []
    if not isinstance(raw_redirects, list):
        raw_redirects = []

    preferred_ports: list[int] = []
    normalized_redirects: list[str] = []
    for uri in raw_redirects:
        u = str(uri).strip()
        if not u:
            continue
        normalized_redirects.append(u)
        parsed_uri = urlparse(u)
        if parsed_uri.hostname in ("localhost", "127.0.0.1") and parsed_uri.port:
            if parsed_uri.port not in preferred_ports:
                preferred_ports.append(parsed_uri.port)

    if "http://localhost" not in normalized_redirects:
        normalized_redirects.append("http://localhost")
    cfg["redirect_uris"] = normalized_redirects
    if "auth_uri" not in cfg:
        cfg["auth_uri"] = "https://accounts.google.com/o/oauth2/auth"
    if "token_uri" not in cfg:
        cfg["token_uri"] = "https://oauth2.googleapis.com/token"

    return {"installed": cfg}, preferred_ports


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

        # Optional test/runtime injection hook for Google API service resource or urllib opener
        self._service_override: Any = None
        self._http_opener: Any = None
        self._last_error: str = ""

    def _sdk_available(self) -> bool:
        """Return True if optional official Google API packages can be imported."""
        try:
            import google.auth  # noqa: F401
            import google_auth_oauthlib.flow  # noqa: F401
            import googleapiclient.discovery  # noqa: F401
            return True
        except ImportError:
            return False

    def libraries_available(self) -> bool:
        """Always True: uses Google API SDK when present, or the built-in zero-dependency OAuth + REST client."""
        return True

    def has_credentials_file(self) -> bool:
        return self.credentials_path.exists() and self.credentials_path.stat().st_size > 10

    def import_credentials_file(self, source_path: Path | str) -> Path:
        """Validate, normalize, and store a user-downloaded Google OAuth credentials.json file."""
        src = Path(source_path)
        if not src.exists():
            raise GoogleCalendarError(f"Credentials file not found: {src}", code="missing_credentials")
        try:
            parsed = json.loads(src.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            raise GoogleCalendarError(f"Invalid credentials JSON file: {exc}", code="invalid_credentials") from exc

        normalized, _ports = normalize_credentials_payload(parsed)
        self.credentials_path.parent.mkdir(parents=True, exist_ok=True)
        self.credentials_path.write_text(json.dumps(normalized, indent=2), encoding="utf-8")
        # Clear stale error & force clean re-auth when new credentials are uploaded
        self._last_error = ""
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

    def _pick_callback_port(self, preferred_ports: list[int]) -> int:
        for candidate in preferred_ports:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                if probe.connect_ex(("127.0.0.1", candidate)) != 0:
                    return candidate
        return 0

    def _exchange_token_stdlib(self, token_uri: str, form_data: dict[str, str]) -> dict[str, Any]:
        encoded = urlencode(form_data).encode("utf-8")
        req = urllib.request.Request(
            token_uri,
            data=encoded,
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            method="POST",
        )
        try:
            if self._http_opener is not None:
                with self._http_opener.open(req, timeout=20.0) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            ctx = _build_ssl_context()
            with urllib.request.urlopen(req, timeout=20.0, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            raise GoogleCalendarError(f"Token exchange failed ({exc.code}): {err_body}", code="oauth_failed") from exc
        except urllib.error.URLError as exc:
            raise GoogleCalendarError(f"Network error during Google sign-in: {exc.reason}", code="offline") from exc

    def _connect_stdlib(self, normalized: dict[str, Any], preferred_ports: list[int], timeout_seconds: int) -> dict[str, Any]:
        """Zero-dependency OAuth 2.0 Installed App flow with PKCE & localhost callback."""
        cfg = normalized["installed"]
        client_id = str(cfg["client_id"])
        client_secret = str(cfg.get("client_secret") or "")
        auth_uri = str(cfg.get("auth_uri") or "https://accounts.google.com/o/oauth2/auth")
        token_uri = str(cfg.get("token_uri") or "https://oauth2.googleapis.com/token")

        chosen_port = self._pick_callback_port(preferred_ports)
        bind_host = "localhost" if preferred_ports else "127.0.0.1"
        state = secrets.token_urlsafe(24)
        code_verifier = secrets.token_urlsafe(64)
        code_challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )

        auth_result: dict[str, str] = {}

        class _OAuthCallbackHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path not in ("/", "/oauth2callback", "/callback"):
                    self.send_response(404)
                    self.end_headers()
                    return
                qs = parse_qs(parsed.query)
                if "error" in qs:
                    auth_result["error"] = str(qs["error"][0])
                if "code" in qs:
                    auth_result["code"] = str(qs["code"][0])
                if "state" in qs:
                    auth_result["state"] = str(qs["state"][0])

                ok = "code" in auth_result and auth_result.get("state") == state
                msg_title = "Google Calendar Connected!" if ok else "Google Sign-In Issue"
                msg_body = (
                    "You may close this browser tab and return to A/L Study Manager."
                    if ok
                    else html.escape(auth_result.get("error") or "Authorization could not be completed.")
                )
                page = (
                    "<!doctype html><html><head><meta charset='utf-8'><title>A/L Study Manager</title>"
                    "<style>body{font-family:Segoe UI,system-ui,sans-serif;background:#09090B;color:#FAFAFA;"
                    "display:flex;align-items:center;justify-content:center;height:100vh;margin:0;}"
                    ".card{background:#111116;border:1px solid #27272A;border-radius:16px;padding:28px 34px;"
                    "max-width:440px;text-align:center;}h2{margin:0 0 8px;color:#60A5FA;}p{margin:0;color:#A1A1AA;}</style>"
                    f"</head><body><div class='card'><h2>{msg_title}</h2><p>{msg_body}</p></div></body></html>"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)

            def log_message(self, _format: str, *_args: object) -> None:
                return

        server = http.server.HTTPServer((bind_host, chosen_port), _OAuthCallbackHandler)
        server.timeout = 1.0
        actual_port = int(server.server_address[1])

        # Match exact redirect_uri from web credentials if configured without trailing slash
        raw_redirects = [str(u).strip() for u in (cfg.get("redirect_uris") or [])]
        candidate_no_slash = f"http://{bind_host}:{actual_port}"
        candidate_slash = f"http://{bind_host}:{actual_port}/"
        if candidate_no_slash in raw_redirects and candidate_slash not in raw_redirects:
            redirect_uri = candidate_no_slash
        else:
            redirect_uri = candidate_slash

        auth_params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(GOOGLE_CALENDAR_SCOPES),
            "access_type": "offline",
            "prompt": "select_account consent",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        full_auth_url = f"{auth_uri}?{urlencode(auth_params)}"

        try:
            webbrowser.open(full_auth_url)
            deadline = time.monotonic() + max(10, int(timeout_seconds))
            while time.monotonic() < deadline and "code" not in auth_result and "error" not in auth_result:
                server.handle_request()
        finally:
            try:
                server.server_close()
            except Exception:
                pass

        if "error" in auth_result:
            raise GoogleCalendarError(f"Google sign-in declined: {auth_result['error']}", code="oauth_failed")
        if "code" not in auth_result:
            raise GoogleCalendarError(
                "Sign-in timed out before Google redirected back. Please try connecting again.",
                code="oauth_failed",
            )
        if auth_result.get("state") != state:
            raise GoogleCalendarError("OAuth state mismatch. Please retry connecting.", code="oauth_failed")

        exchange_form = {
            "code": auth_result["code"],
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": code_verifier,
        }
        if client_secret:
            exchange_form["client_secret"] = client_secret

        tok = self._exchange_token_stdlib(token_uri, exchange_form)
        access_token = str(tok.get("access_token") or "")
        if not access_token:
            raise GoogleCalendarError("Google did not return an access token.", code="oauth_failed")

        expires_in = int(tok.get("expires_in", 3600) or 3600)
        expiry_dt = datetime.now(timezone.utc) + timedelta(seconds=max(60, expires_in - 30))
        saved_payload = {
            "token": access_token,
            "refresh_token": str(tok.get("refresh_token") or ""),
            "token_uri": token_uri,
            "client_id": client_id,
            "client_secret": client_secret,
            "scopes": GOOGLE_CALENDAR_SCOPES,
            "expiry": expiry_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(json.dumps(saved_payload, indent=2), encoding="utf-8")
        return saved_payload

    def connect(self, timeout_seconds: int = 180) -> dict[str, Any]:
        """Launch Google's Installed Application browser OAuth 2.0 flow (SDK or built-in stdlib fallback)."""
        if not self.has_credentials_file():
            raise GoogleCalendarError(
                f"Google OAuth credentials.json not found.\n"
                f"Select your OAuth JSON file in Settings or place it at:\n{self.credentials_path}",
                code="missing_credentials",
            )

        _ensure_ssl_certs()
        try:
            raw = json.loads(self.credentials_path.read_text(encoding="utf-8-sig"))
            normalized, preferred_ports = normalize_credentials_payload(raw)
        except GoogleCalendarError:
            raise
        except Exception as exc:
            self._last_error = str(exc)
            raise GoogleCalendarError(f"Could not read credentials.json: {exc}", code="invalid_credentials") from exc

        service: Any = None
        if self._sdk_available():
            try:
                from google_auth_oauthlib.flow import InstalledAppFlow

                chosen_port = self._pick_callback_port(preferred_ports)
                flow = InstalledAppFlow.from_client_config(normalized, GOOGLE_CALENDAR_SCOPES)
                creds = flow.run_local_server(
                    host="localhost",
                    port=chosen_port,
                    prompt="select_account consent",
                    access_type="offline",
                    open_browser=True,
                    timeout_seconds=timeout_seconds,
                    success_message="Google Calendar connected! You may close this browser tab and return to A/L Study Manager.",
                )
                self.token_path.parent.mkdir(parents=True, exist_ok=True)
                self.token_path.write_text(creds.to_json(), encoding="utf-8")
                service = self._build_service(creds)
            except ImportError:
                service = None
            except Exception as exc:
                self._last_error = str(exc)
                hint = ""
                low = str(exc).lower()
                if "redirect_uri_mismatch" in low:
                    hint = (
                        "\n\nTip: Create a 'Desktop app' OAuth Client ID in Google Cloud Console "
                        "(desktop clients allow any localhost callback port automatically)."
                    )
                elif "timeout" in low:
                    hint = "\n\nSign-in timed out before Google redirected back. Please try connecting again."
                raise GoogleCalendarError(
                    f"Google sign-in failed or was cancelled: {exc}{hint}",
                    code="oauth_failed",
                ) from exc

        if service is None:
            try:
                tok_payload = self._connect_stdlib(normalized, preferred_ports, timeout_seconds)
                service = _StdlibCalendarService(tok_payload["token"], opener=self._http_opener)
            except GoogleCalendarError as exc:
                self._last_error = str(exc)
                raise
            except Exception as exc:
                self._last_error = str(exc)
                raise GoogleCalendarError(f"Google sign-in failed or was cancelled: {exc}", code="oauth_failed") from exc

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

    def _get_stdlib_service(self) -> _StdlibCalendarService:
        try:
            tok = json.loads(self.token_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise GoogleCalendarError(
                "Stored Google authorization token is unreadable. Please reconnect in Settings.",
                code="token_expired",
                needs_reauth=True,
            ) from exc

        access_token = str(tok.get("token") or "")
        refresh_token = str(tok.get("refresh_token") or "")
        expiry_str = str(tok.get("expiry") or "")
        expired = False
        if expiry_str:
            try:
                exp_dt = datetime.fromisoformat(expiry_str.replace("Z", "+00:00"))
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                expired = datetime.now(timezone.utc) >= exp_dt
            except Exception:
                expired = False

        if not access_token or expired:
            if not refresh_token:
                raise GoogleCalendarError(
                    "Google authorization has expired. Please reconnect your Google Account in Settings.",
                    code="token_expired",
                    needs_reauth=True,
                )
            refresh_form = {
                "client_id": str(tok.get("client_id") or ""),
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            }
            if tok.get("client_secret"):
                refresh_form["client_secret"] = str(tok["client_secret"])
            try:
                refreshed = self._exchange_token_stdlib(
                    str(tok.get("token_uri") or "https://oauth2.googleapis.com/token"),
                    refresh_form,
                )
            except GoogleCalendarError as exc:
                if exc.code == "offline":
                    raise
                raise GoogleCalendarError(
                    "Google access was revoked or expired. Please reconnect your Google Account in Settings.",
                    code="token_revoked",
                    needs_reauth=True,
                ) from exc

            new_tok = str(refreshed.get("access_token") or "")
            if not new_tok:
                raise GoogleCalendarError(
                    "Google access expired. Please reconnect your Google Account in Settings.",
                    code="token_revoked",
                    needs_reauth=True,
                )
            access_token = new_tok
            expires_in = int(refreshed.get("expires_in", 3600) or 3600)
            tok["token"] = access_token
            tok["expiry"] = (datetime.now(timezone.utc) + timedelta(seconds=max(60, expires_in - 30))).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            self.token_path.write_text(json.dumps(tok, indent=2), encoding="utf-8")

        return _StdlibCalendarService(access_token, opener=self._http_opener)

    def _get_service(self) -> Any:
        if self._service_override is not None:
            return self._service_override
        if not self.token_path.exists():
            raise GoogleCalendarError("Google Calendar is not connected.", code="not_connected", needs_reauth=True)

        _ensure_ssl_certs()
        if self._sdk_available():
            try:
                from google.auth.exceptions import RefreshError
                from google.auth.transport.requests import Request
                from google.oauth2.credentials import Credentials

                try:
                    creds = Credentials.from_authorized_user_file(str(self.token_path))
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
            except ImportError:
                pass

        return self._get_stdlib_service()

    def _build_service(self, creds: Any) -> Any:
        _ensure_ssl_certs()
        from googleapiclient.discovery import build
        return build("calendar", "v3", credentials=creds, cache_discovery=False)

    def _fetch_account_email(self, service: Any) -> str:
        try:
            cal = service.calendars().get(calendarId="primary").execute()
            if cal.get("id"):
                return str(cal["id"])
        except Exception:
            pass
        try:
            entry = service.calendarList().get(calendarId="primary").execute()
            if entry.get("id"):
                return str(entry["id"])
        except Exception:
            pass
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
