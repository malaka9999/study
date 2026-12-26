"""GitHub Releases automatic update checker, downloader, SHA-256 verifier, and upgrade launcher.

Uses only the Python standard library — no extra packages, paid services, or API keys required
for public GitHub Releases. User data under %LOCALAPPDATA%\\ALStudyManager is never deleted.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from config import (
    APP_NAME,
    APP_VERSION,
    GITHUB_REPO_NAME,
    GITHUB_REPO_OWNER,
    UPDATE_CHECK_COOLDOWN_HOURS,
    UPDATES_DIR,
)
from database.db import DatabaseManager, utc_now_iso
from database.repositories import SettingsRepository

TRUSTED_GITHUB_HOSTS = {
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}

_SHA256_RE = re.compile(r"\b([a-fA-F0-9]{64})\b")
_VER_NUM_RE = re.compile(r"\d+")


class UpdateError(RuntimeError):
    """Raised for recoverable update check, download, or checksum verification failures."""


@dataclass(frozen=True)
class UpdateInfo:
    current_version: str
    latest_version: str
    release_tag: str
    release_name: str
    release_notes: str
    published_at: str
    html_url: str
    installer_name: str
    installer_url: str
    installer_size: int
    checksum_url: str = ""
    sha256_expected: str = ""


def normalize_version(version_str: str) -> str:
    """Strip leading 'v'/'V' and whitespace from a version string."""
    return (version_str or "").strip().lstrip("vV").strip()


def parse_version(version_str: str) -> tuple[int, ...]:
    """Parse a semantic-like version string (e.g. 'v2.1.0', '2.1', '2.1.0-rc1') into integers."""
    cleaned = normalize_version(version_str).split("-", 1)[0].split("+", 1)[0]
    nums = [int(n) for n in _VER_NUM_RE.findall(cleaned)]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str) -> bool:
    """Return True if latest strictly exceeds current version numerically."""
    a = list(parse_version(latest))
    b = list(parse_version(current))
    width = max(len(a), len(b))
    a.extend([0] * (width - len(a)))
    b.extend([0] * (width - len(b)))
    return tuple(a) > tuple(b)


def is_trusted_github_url(url: str) -> bool:
    """Ensure update metadata and installers are only fetched from HTTPS GitHub hosts."""
    if not url:
        return False
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (
        host in TRUSTED_GITHUB_HOSTS or host.endswith(".githubusercontent.com")
    )


def extract_sha256_for_asset(text: str, asset_name: str) -> str:
    """Parse a 64-hex SHA-256 digest matching asset_name from a checksum file or release notes."""
    if not text:
        return ""
    target = (asset_name or "").lower()
    lines = text.splitlines()
    # First pass: prefer lines mentioning the installer filename directly
    if target:
        for line in lines:
            if target in line.lower():
                match = _SHA256_RE.search(line)
                if match:
                    return match.group(1).lower()
    # Second pass: single-line .sha256 file or explicit SHA-256 label
    for line in lines:
        lower = line.lower()
        if "sha256" in lower or "sha-256" in lower or len(lines) == 1:
            match = _SHA256_RE.search(line)
            if match:
                return match.group(1).lower()
    return ""


def compute_sha256(file_path: Path) -> str:
    """Stream-compute SHA-256 hex digest of a file without loading it all into RAM."""
    digest = hashlib.sha256()
    with open(file_path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest().lower()


def verify_installer(
    file_path: Path,
    expected_sha256: str,
    *,
    require_pe_header: bool = True,
    min_bytes: int = 1024,
) -> tuple[bool, str]:
    """Validate installer existence, PE header ('MZ'), minimum size, and SHA-256 digest."""
    if not file_path.exists() or not file_path.is_file():
        return (False, "Downloaded installer file is missing.")
    size = file_path.stat().st_size
    if size < min_bytes:
        return (False, f"Downloaded installer appears incomplete ({size} bytes).")
    if require_pe_header:
        with open(file_path, "rb") as fh:
            magic = fh.read(2)
        if magic != b"MZ":
            return (False, "Downloaded file is not a valid Windows executable installer.")
    expected = (expected_sha256 or "").strip().lower()
    if not _SHA256_RE.fullmatch(expected):
        return (False, "Release does not include a valid SHA-256 checksum for this installer.")
    actual = compute_sha256(file_path)
    if actual != expected:
        return (False, f"SHA-256 checksum mismatch.\nExpected: {expected}\nActual:   {actual}")
    return (True, actual)


def build_upgrade_command(installer_path: Path) -> list[str]:
    """Build safe Inno Setup upgrade arguments that preserve user data and relaunch the app."""
    return [
        str(installer_path),
        "/SILENT",
        "/CLOSEAPPLICATIONS",
        "/NOCANCEL",
        "/RELAUNCH=1",
    ]


class _TrustedRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects pointing outside trusted HTTPS GitHub hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_trusted_github_url(newurl):
            raise UpdateError(f"Blocked untrusted redirect URL: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class UpdateService:
    """Manages GitHub Releases update checks, downloads, verification, and safe upgrades."""

    def __init__(
        self,
        db: DatabaseManager,
        *,
        current_version: str = APP_VERSION,
        updates_dir: Path | None = None,
        opener: urllib.request.OpenerDirector | None = None,
    ) -> None:
        self.db = db
        self.settings = SettingsRepository(db)
        self.current_version = normalize_version(current_version)
        self.updates_dir = Path(updates_dir) if updates_dir else UPDATES_DIR
        self.updates_dir.mkdir(parents=True, exist_ok=True)
        self._opener = opener or urllib.request.build_opener(_TrustedRedirectHandler())

    def close(self) -> None:
        """Release HTTP opener resources and close any remaining SQLite connections on the manager."""
        opener_close = getattr(self._opener, "close", None)
        if callable(opener_close):
            try:
                opener_close()
            except Exception:
                pass
        db_close = getattr(self.db, "close", None)
        if callable(db_close):
            db_close()

    def __enter__(self) -> UpdateService:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def get_repo_config(self) -> tuple[str, str]:
        owner = (self.settings.get("github_repo_owner", GITHUB_REPO_OWNER) or "").strip() or GITHUB_REPO_OWNER
        repo = (self.settings.get("github_repo_name", GITHUB_REPO_NAME) or "").strip() or GITHUB_REPO_NAME
        return (owner, repo)

    def set_repo_config(self, owner: str, repo: str, auto_check: bool) -> None:
        self.settings.set("github_repo_owner", owner.strip())
        self.settings.set("github_repo_name", repo.strip())
        self.settings.set("update_auto_check", "true" if auto_check else "false")

    def is_auto_check_enabled(self) -> bool:
        return self.settings.get("update_auto_check", "true").lower() == "true"

    def dismiss_version(self, version: str) -> None:
        self.settings.set("update_dismissed_version", normalize_version(version))

    def _within_cooldown(self) -> bool:
        last_str = (self.settings.get("update_last_checked_at", "") or "").strip()
        if not last_str:
            return False
        try:
            last_dt = datetime.fromisoformat(last_str.replace("Z", "+00:00"))
            elapsed_hours = (datetime.now(timezone.utc) - last_dt).total_seconds() / 3600.0
            return 0 <= elapsed_hours < UPDATE_CHECK_COOLDOWN_HOURS
        except Exception:
            return False

    def _request_bytes(self, url: str, timeout: float = 12.0, accept: str = "*/*") -> bytes:
        if not is_trusted_github_url(url):
            raise UpdateError(f"Refusing to contact untrusted URL: {url}")
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": f"ALStudyManager/{self.current_version}",
                "Accept": accept,
            },
        )
        with self._opener.open(req, timeout=timeout) as resp:
            return resp.read()

    def check_for_update(self, *, force: bool = False) -> tuple[UpdateInfo | None, str]:
        """Query GitHub Releases for a newer published Windows installer.

        Returns (UpdateInfo | None, human_readable_status). Never raises on network failures.
        """
        if not force and not self.is_auto_check_enabled():
            return (None, "Automatic update checks are disabled.")

        owner, repo = self.get_repo_config()
        if not owner or not repo:
            return (None, "Configure your GitHub repository owner and name in Settings to enable updates.")

        if not force and self._within_cooldown():
            return (None, "Update check skipped (recently checked).")

        api_url = f"https://api.github.com/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}/releases/latest"
        try:
            raw = self._request_bytes(api_url, timeout=12.0, accept="application/vnd.github+json")
            data = json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return (None, "No published GitHub release found yet.")
            if exc.code == 403:
                return (None, "GitHub rate limit reached. Try checking again later.")
            return (None, f"Unable to check for updates (HTTP {exc.code}).")
        except (urllib.error.URLError, TimeoutError, OSError):
            return (None, "No internet connection. Continuing with the current version.")
        except (ValueError, json.JSONDecodeError, UpdateError) as exc:
            return (None, f"Invalid update response: {exc}")

        self.settings.set("update_last_checked_at", utc_now_iso())

        if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
            return (None, f"You are up to date (v{self.current_version}).")

        tag = str(data.get("tag_name") or "").strip()
        latest_ver = normalize_version(tag)
        if not latest_ver:
            return (None, "Latest GitHub release is missing a version tag.")

        if not is_newer_version(latest_ver, self.current_version):
            return (None, f"You are running the latest version (v{self.current_version}).")

        dismissed = normalize_version(self.settings.get("update_dismissed_version", ""))
        if not force and dismissed and dismissed == latest_ver:
            return (None, f"Update v{latest_ver} was deferred by user.")

        assets = data.get("assets") or []
        expected_setup_lower = f"alstudymanager-setup-{latest_ver.lower()}.exe"
        installer_asset = None
        installer_priority = -1
        for asset in assets:
            name = str(asset.get("name") or "")
            lower = name.lower()
            if not lower.endswith(".exe"):
                continue
            if lower == expected_setup_lower:
                priority = 3
            elif lower.startswith("alstudymanager-setup-"):
                priority = 2
            elif "setup" in lower:
                priority = 1
            else:
                priority = -1
            if priority > installer_priority:
                installer_asset = asset
                installer_priority = priority

        if installer_asset is None:
            return (None, f"Version v{latest_ver} is available, but no Windows Setup.exe asset was found.")

        inst_name = str(installer_asset.get("name") or f"ALStudyManager-Setup-{latest_ver}.exe")
        inst_url = str(installer_asset.get("browser_download_url") or "")
        if not is_trusted_github_url(inst_url):
            return (None, "Update installer URL is not a trusted GitHub HTTPS link.")

        # Prefer companion .exe.sha256 asset specifically matching the installer name
        specific_sha_url = ""
        fallback_sha_url = ""
        for asset in assets:
            name = str(asset.get("name") or "")
            lower = name.lower()
            url = str(asset.get("browser_download_url") or "")
            if not is_trusted_github_url(url):
                continue
            if lower == f"{inst_name.lower()}.sha256":
                specific_sha_url = url
            elif lower == "sha256sums.txt" and not fallback_sha_url:
                fallback_sha_url = url
        checksum_url = specific_sha_url or fallback_sha_url

        release_notes = str(data.get("body") or "").strip()
        expected_sha = ""
        if checksum_url:
            try:
                sha_text = self._request_bytes(checksum_url, timeout=10.0).decode("utf-8", errors="replace")
                expected_sha = extract_sha256_for_asset(sha_text, inst_name)
            except Exception:
                expected_sha = ""
        if not expected_sha:
            expected_sha = extract_sha256_for_asset(release_notes, inst_name)

        info = UpdateInfo(
            current_version=self.current_version,
            latest_version=latest_ver,
            release_tag=tag,
            release_name=str(data.get("name") or f"{APP_NAME} v{latest_ver}"),
            release_notes=release_notes or "Bug fixes, stability improvements, and updates.",
            published_at=str(data.get("published_at") or ""),
            html_url=str(data.get("html_url") or f"https://github.com/{owner}/{repo}/releases/latest"),
            installer_name=Path(inst_name).name,
            installer_url=inst_url,
            installer_size=int(installer_asset.get("size") or 0),
            checksum_url=checksum_url,
            sha256_expected=expected_sha,
        )
        return (info, f"Update available: v{latest_ver} (installed: v{self.current_version}).")

    def download_installer(
        self,
        info: UpdateInfo,
        progress_cb: Callable[[int, int], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> Path:
        """Download the Windows installer atomically to %LOCALAPPDATA%\\ALStudyManager\\updates."""
        if not is_trusted_github_url(info.installer_url):
            raise UpdateError("Installer download URL is not a trusted GitHub HTTPS link.")

        safe_name = Path(info.installer_name).name
        if not safe_name.lower().endswith(".exe"):
            raise UpdateError("Unexpected installer filename.")

        self.updates_dir.mkdir(parents=True, exist_ok=True)
        dest_path = self.updates_dir / safe_name
        part_path = self.updates_dir / f"{safe_name}.part"

        if part_path.exists():
            part_path.unlink()

        req = urllib.request.Request(
            info.installer_url,
            headers={"User-Agent": f"ALStudyManager/{self.current_version}"},
        )
        downloaded = 0
        try:
            with self._opener.open(req, timeout=30.0) as resp:
                total = int(resp.headers.get("Content-Length") or info.installer_size or 0)
                with open(part_path, "wb") as out:
                    while True:
                        if cancel_check and cancel_check():
                            raise UpdateError("Download cancelled.")
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out.write(chunk)
                        downloaded += len(chunk)
                        if progress_cb:
                            progress_cb(downloaded, total)
        except Exception as exc:
            if part_path.exists():
                try:
                    part_path.unlink()
                except OSError:
                    pass
            if isinstance(exc, UpdateError):
                raise
            raise UpdateError(f"Download failed: {exc}") from exc

        if dest_path.exists():
            dest_path.unlink()
        part_path.replace(dest_path)
        return dest_path

    def launch_installer(self, installer_path: Path) -> None:
        """Launch the verified Inno Setup installer detached so the app can exit cleanly."""
        if not installer_path.exists():
            raise UpdateError("Verified installer file could not be found.")
        cmd = build_upgrade_command(installer_path)
        creationflags = 0
        if sys.platform == "win32":
            creationflags = (
                getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            )
        subprocess.Popen(
            cmd,
            cwd=str(installer_path.parent),
            close_fds=True,
            creationflags=creationflags,
        )
