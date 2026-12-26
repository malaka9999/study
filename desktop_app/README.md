# A/L Study Manager v2.0 (Windows Desktop — PySide6 + SQLite + Google Calendar)

An offline-first Windows desktop study planner built specifically for Sri Lankan G.C.E. A/L students (**Combined Mathematics: Pure & Applied, Physics, ICT**). Features a clean White & Blue rounded interface matching your reference Dashboard & Calendar designs, a genuine Day/Week/Month Calendar, Fullscreen Focus Timer, Daily Tasks with one-click presets, Weekly Study Tracker, Past & Teacher Papers Library, Sinhala/English CSV Data Management, and **real Google Calendar OAuth 2.0 integration** for Android phone reminders.

---

## 1. Quick Start (Run from Source on Windows)

```bat
cd desktop_app
pip install -r requirements.txt
python main.py
```

The app works **100% offline** immediately using local SQLite storage (`%LOCALAPPDATA%\ALStudyManager\al_study_manager.db` when packaged, or `desktop_app/data/al_study_manager.db` in dev).

---

## 2. Build the Windows Installer (`Setup.exe`) & Standalone `.exe`

### Option A — Automatic Cloud Build via GitHub Actions (Recommended, zero local setup)
1. Push this project folder to a GitHub repository (or click **GitHub** in AI Studio).
2. Open the **Actions** tab → select **Build Windows Installer (EXE & Setup.exe)** → click **Run workflow** (it also runs automatically on every push).
3. GitHub's `windows-latest` runner installs Python 3.11 + dependencies, runs all unit tests, packages `ALStudyManager.exe` with PyInstaller, runs `--smoke-test` against the built EXE, and compiles **`ALStudyManager-Setup-2.0.0.exe`** using Inno Setup 6.
4. Download **`ALStudyManager-Windows-Installer`** (contains `Setup.exe`) or **`ALStudyManager-Windows-Portable`** from the workflow run's **Artifacts** section!
5. Push a version tag (e.g., `git tag v2.0.0 && git push --tags`) to automatically publish a GitHub Release with `Setup.exe` attached.

### Option B — Build Locally on Windows
Double-click **`build_windows.bat`** (Python 3.11+ required; Inno Setup 6 optional to also generate `Setup.exe`):

```bat
pip install -r requirements.txt
python -m unittest discover -s tests -v
pyinstaller --clean --noconfirm build_exe.spec
dist\ALStudyManager\ALStudyManager.exe --smoke-test
```

Outputs:
- Standalone EXE: **`dist\ALStudyManager\ALStudyManager.exe`**
- Windows Installer (with Desktop & Start Menu shortcuts): **`dist_installer\ALStudyManager-Setup-2.0.0.exe`**

*Includes bundled app icon (`assets/icon.ico`), CSV templates (`templates/`), and Light/Dark themes. All user data (SQLite DB, papers, backups, Google OAuth `token.json` & `credentials.json`) is stored safely inside **`%LOCALAPPDATA%\ALStudyManager\`** so upgrades and uninstalls never erase student records.*

---

## 3. Step-by-Step Google Cloud Console Setup (Desktop OAuth 2.0)

To connect your personal Google Account and sync classes & study reminders to your Android phone:

1. Go to **[Google Cloud Console](https://console.cloud.google.com/)** and create or select a project.
2. Open **APIs & Services → Library**, search for **Google Calendar API**, and click **Enable**.
3. Open **Google Auth Platform / OAuth consent screen**:
   - Choose **External** (or Internal if using Workspace).
   - Fill in App Name (`A/L Study Manager`) and your support email.
   - Add scope: **`https://www.googleapis.com/auth/calendar.events.owned`** (least-privilege scope).
   - Under **Audience / Test users**, add your personal Gmail address while the app is in Testing mode.
4. Open **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Desktop app** (critical — NOT Web application).
   - Download the generated **`client_secret_...json`** file.
5. **Where to place the credentials file:**
   - Either open **Settings → Google Calendar Integration → Select credentials.json** inside A/L Study Manager (recommended), **OR** rename and copy it manually to:
     - **Packaged EXE:** `%LOCALAPPDATA%\ALStudyManager\google\credentials.json`
     - **Running from source:** `desktop_app\data\google\credentials.json`
6. Click **Connect Google Calendar** in Settings. Your browser will open Google's official sign-in screen. After approval, the app stores your refreshable token locally at:
   - `%LOCALAPPDATA%\ALStudyManager\google\token.json`

---

## 4. Receiving Study & Class Reminders on Your Android Phone

This app uses the official **Google Calendar mobile app** instead of a separate custom Android notification service:

1. Install **Google Calendar** from Google Play on your Android phone.
2. Sign in with the **same Google Account** you connected in A/L Study Manager Settings.
3. Enable notifications in **Android Settings → Apps → Google Calendar → Notifications** and inside the Google Calendar app settings.
4. Create or schedule your classes/study events in A/L Study Manager with your preferred reminder time (**5 min, 10 min, 15 min, 30 min, 1 hour, or 1 day before**) and click **Sync Now** (or enable Auto Sync).
5. Events must synchronize successfully while online before Google Calendar delivers alerts to your phone.

---

## 5. Offline Reliability & Duplicate Prevention

- Every change saves to SQLite immediately and queues safely in `google_calendar_sync_queue` when offline.
- Each local event uses a unique `alStudyManagerId` stored in Google Calendar's `privateExtendedProperty`, preventing duplicate events even across restarts or retries.
- Existing v1 SQLite databases are automatically backed up (`data/backups/pre_migration_v2_*.db`) before any additive columns/tables are added.
- Deleting a Google-synced event always asks for explicit confirmation first.
- All automated checks can be run anytime with: `python -m unittest discover -s tests -v`.

---

## 6. Automatic Updates via GitHub Releases

A/L Study Manager includes a built-in, zero-cost automatic update system powered by **public GitHub Releases** (using only Python's standard library — no API keys or paid update servers needed).

### A. One-Time Repository Setup
1. Set your GitHub username and repository name in **`config.py`** (`GITHUB_REPO_OWNER` and `GITHUB_REPO_NAME`), **or** enter them directly inside the running app under **Settings → Software Updates (GitHub Releases)** and click **Save Update Settings**.
2. Startup checks silently skip if no repository owner is configured yet, so users never see unwanted errors.

### B. How to Publish a New Version (Developer Workflow)
1. **Bump the version number** in **`config.py`**:
   ```python
   APP_VERSION = "2.1.0"
   ```
   *(Optional: keep `installer/ALStudyManager.iss` default aligned, though GitHub Actions automatically passes `/DMyAppVersion=<tag>` during release builds.)*
2. **Commit and push a version tag** starting with `v`:
   ```bash
   git add config.py
   git commit -m "Release v2.1.0"
   git push origin main
   git tag v2.1.0
   git push origin v2.1.0
   ```
3. **GitHub Actions automatically**:
   - Runs all unit tests on `windows-latest`.
   - Builds `ALStudyManager.exe` with PyInstaller and executes `--smoke-test`.
   - Compiles **`ALStudyManager-Setup-2.1.0.exe`** with Inno Setup 6 and builds **`ALStudyManager-Windows-Portable-2.1.0.zip`**.
   - Generates real **SHA-256 checksums** (`ALStudyManager-Setup-2.1.0.exe.sha256`, `.zip.sha256`, and `SHA256SUMS.txt`).
   - Publishes the GitHub Release with auto-generated release notes, safe upgrade notice, installers, and checksum files attached.

### C. How Students Receive & Install Updates
1. On startup (and anytime via **Settings → Check for Updates** or the **System Tray → Check for Updates** menu), the app checks the latest published GitHub Release in the background (with a 12-hour cooldown so it never interrupts studying).
2. If a newer version exists, an **Update Available** dialog displays the current version, latest version, and release notes with **Update Now** and **Later** buttons. Clicking **Later** defers that specific version so the user is not repeatedly prompted.
3. Clicking **Update Now** downloads the Windows installer to `%LOCALAPPDATA%\ALStudyManager\updates\` with a live progress bar and **Cancel** button.
4. Before launching anything, the app strictly validates:
   - HTTPS GitHub origin (untrusted redirects are blocked).
   - Valid Windows executable (`MZ`) header and file size.
   - Exact **SHA-256 checksum** match against the release's `.sha256` file / `SHA256SUMS.txt` (or release notes fallback).
5. Once verified, A/L Study Manager safely saves any active Focus Timer session, closes the app and tray icon, launches the Inno Setup installer in silent upgrade mode (`/SILENT /CLOSEAPPLICATIONS /NOCANCEL /RELAUNCH=1`), preserves **`%LOCALAPPDATA%\ALStudyManager\`** (SQLite database, tasks, papers, backups, Google Calendar links), and automatically relaunches the updated version.
6. If the user is offline, GitHub is unreachable, a checksum fails, or a download is cancelled, the app shows a clear non-blocking message (for manual checks) and lets the user keep using the current version safely.
