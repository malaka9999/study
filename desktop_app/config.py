"""Application paths, constants, and default configuration."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "A/L Study Manager"
APP_VERSION = "2.0.0"
APP_AUTHOR = "A/L Study Manager Desktop"

# GitHub Releases auto-update defaults (override anytime inside Settings -> Software Updates)
GITHUB_REPO_OWNER = ""
GITHUB_REPO_NAME = "AL-Study-Manager"
UPDATE_CHECK_COOLDOWN_HOURS = 12


def get_app_data_dir() -> Path:
    """Return a writable data directory that works for both source and PyInstaller EXE."""
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            base = Path(local_app_data) / "ALStudyManager"
        else:
            base = Path(sys.executable).resolve().parent / "data"
    else:
        base = Path(__file__).resolve().parent / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_resource_dir() -> Path:
    """Return the read-only bundled resource root for both source and PyInstaller EXE."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


RESOURCE_DIR = get_resource_dir()
ASSETS_DIR = RESOURCE_DIR / "assets"
TEMPLATES_DIR = RESOURCE_DIR / "templates"
ICON_PATH = ASSETS_DIR / "icon.ico"

DATA_DIR = get_app_data_dir()
DB_PATH = DATA_DIR / "al_study_manager.db"
PAPERS_DIR = DATA_DIR / "papers"
BACKUPS_DIR = DATA_DIR / "backups"
EXPORTS_DIR = DATA_DIR / "exports"
LOGS_DIR = DATA_DIR / "logs"
GOOGLE_DIR = DATA_DIR / "google"
UPDATES_DIR = DATA_DIR / "updates"

GOOGLE_CREDENTIALS_PATH = GOOGLE_DIR / "credentials.json"
GOOGLE_TOKEN_PATH = GOOGLE_DIR / "token.json"

for _directory in (PAPERS_DIR, BACKUPS_DIR, EXPORTS_DIR, LOGS_DIR, GOOGLE_DIR, UPDATES_DIR):
    _directory.mkdir(parents=True, exist_ok=True)

DEFAULT_EXAM_DATE = "2027-08-02"
DEFAULT_LANGUAGE = "en"
DEFAULT_THEME = "light"

DEFAULT_SUBJECTS = [
    {"id": "subj-pure-math", "name": "Pure Mathematics", "parent_group": "Combined Mathematics", "color_hex": "#2563EB", "sort_order": 1},
    {"id": "subj-applied-math", "name": "Applied Mathematics", "parent_group": "Combined Mathematics", "color_hex": "#1D4ED8", "sort_order": 2},
    {"id": "subj-physics", "name": "Physics", "parent_group": "", "color_hex": "#3B82F6", "sort_order": 3},
    {"id": "subj-ict", "name": "ICT", "parent_group": "", "color_hex": "#2563EB", "sort_order": 4},
]

DAYS_OF_WEEK = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

TASK_PRIORITIES = ["Low", "Medium", "High"]
PAPER_CATEGORIES = ["past", "teacher"]
PAPER_STATUSES = ["Not Started", "In Progress", "Completed"]

CALENDAR_EVENT_TYPES = [
    ("class", "Online Class"),
    ("study", "Study Session"),
    ("revision", "Revision"),
    ("task", "Daily Task"),
    ("other", "Other Activity"),
]

REMINDER_CHOICES = [
    (0, "No reminder"),
    (5, "5 minutes before"),
    (10, "10 minutes before"),
    (15, "15 minutes before"),
    (30, "30 minutes before"),
    (60, "1 hour before"),
    (1440, "1 day before"),
]

# Calm academic Light (White & Blue) and Dark (Deep Navy & Blue) palettes
LIGHT_PALETTE = {
    "bg_main": "#F5F8FF",
    "shell": "#FFFFFF",
    "card": "#FFFFFF",
    "soft_card": "#F5F8FF",
    "sidebar": "#EAF2FF",
    "sidebar_hover": "#DBEAFE",
    "primary": "#2563EB",
    "primary_hover": "#1D4ED8",
    "light_blue": "#EFF6FF",
    "text_main": "#1E293B",
    "text_muted": "#64748B",
    "border": "#DBEAFE",
    "gridline": "#EFF6FF",
    "input_bg": "#FFFFFF",
}

DARK_PALETTE = {
    "bg_main": "#0B1220",
    "shell": "#0F172A",
    "card": "#131F35",
    "soft_card": "#17253F",
    "sidebar": "#111C33",
    "sidebar_hover": "#1E3254",
    "primary": "#2563EB",
    "primary_hover": "#3B82F6",
    "light_blue": "#1B2C4A",
    "text_main": "#F1F5F9",
    "text_muted": "#94A3B8",
    "border": "#243754",
    "gridline": "#1B2A44",
    "input_bg": "#0F192D",
}

PALETTE = LIGHT_PALETTE


def get_palette(theme: str = "light") -> dict[str, str]:
    return DARK_PALETTE if theme == "dark" else LIGHT_PALETTE
