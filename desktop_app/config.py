"""Application paths, constants, subject-wise color palette, and default configuration."""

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
QUESTION_ATTACHMENTS_DIR = DATA_DIR / "question_attachments"
BACKUPS_DIR = DATA_DIR / "backups"
EXPORTS_DIR = DATA_DIR / "exports"
LOGS_DIR = DATA_DIR / "logs"
GOOGLE_DIR = DATA_DIR / "google"
UPDATES_DIR = DATA_DIR / "updates"

GOOGLE_CREDENTIALS_PATH = GOOGLE_DIR / "credentials.json"
GOOGLE_TOKEN_PATH = GOOGLE_DIR / "token.json"

for _directory in (
    PAPERS_DIR,
    QUESTION_ATTACHMENTS_DIR,
    BACKUPS_DIR,
    EXPORTS_DIR,
    LOGS_DIR,
    GOOGLE_DIR,
    UPDATES_DIR,
):
    _directory.mkdir(parents=True, exist_ok=True)

DEFAULT_EXAM_DATE = "2027-08-02"
DEFAULT_LANGUAGE = "en"
DEFAULT_THEME = "light"

# Distinct subject-wise visual identity used consistently across cards, lists, tags & charts
SUBJECT_VISUALS: dict[str, dict[str, str]] = {
    "subj-pure-math": {
        "name": "Pure Mathematics",
        "short": "Pure Maths",
        "color": "#2563EB",      # Royal Blue
        "soft_light": "#EFF6FF",
        "soft_dark": "#172554",
        "text_light": "#1D4ED8",
        "text_dark": "#60A5FA",
        "border_light": "#BFDBFE",
        "border_dark": "#1E40AF",
    },
    "subj-applied-math": {
        "name": "Applied Mathematics",
        "short": "Applied Maths",
        "color": "#8B5CF6",      # Purple
        "soft_light": "#F5F3FF",
        "soft_dark": "#2E1A47",
        "text_light": "#7C3AED",
        "text_dark": "#A78BFA",
        "border_light": "#DDD6FE",
        "border_dark": "#5B21B6",
    },
    "subj-physics": {
        "name": "Physics",
        "short": "Physics",
        "color": "#14B8A6",      # Teal
        "soft_light": "#F0FDFA",
        "soft_dark": "#0F3333",
        "text_light": "#0F766E",
        "text_dark": "#2DD4BF",
        "border_light": "#99F6E4",
        "border_dark": "#115E59",
    },
    "subj-ict": {
        "name": "ICT",
        "short": "ICT",
        "color": "#F59E0B",      # Orange
        "soft_light": "#FFFBEB",
        "soft_dark": "#3B280D",
        "text_light": "#B45309",
        "text_dark": "#FBBF24",
        "border_light": "#FDE68A",
        "border_dark": "#92400E",
    },
}

DEFAULT_SUBJECTS = [
    {"id": "subj-pure-math", "name": "Pure Mathematics", "parent_group": "Combined Mathematics", "color_hex": "#2563EB", "sort_order": 1},
    {"id": "subj-applied-math", "name": "Applied Mathematics", "parent_group": "Combined Mathematics", "color_hex": "#8B5CF6", "sort_order": 2},
    {"id": "subj-physics", "name": "Physics", "parent_group": "", "color_hex": "#14B8A6", "sort_order": 3},
    {"id": "subj-ict", "name": "ICT", "parent_group": "", "color_hex": "#F59E0B", "sort_order": 4},
]

# Past paper practice constants (2010-2026 inclusive)
PAST_PAPER_YEARS: list[int] = list(range(2010, 2027))
QUESTION_TYPES_BY_SUBJECT: dict[str, list[tuple[str, str]]] = {
    "subj-pure-math": [("short", "Short Questions")],
    "subj-applied-math": [("short", "Short Questions")],
    "subj-physics": [("mcq", "MCQ"), ("structured", "Structured Questions")],
    "subj-ict": [("mcq", "MCQ"), ("structured", "Structured Questions")],
}
DEFAULT_SLOT_COUNTS: dict[tuple[str, str], int] = {
    ("subj-pure-math", "short"): 10,
    ("subj-applied-math", "short"): 10,
    ("subj-physics", "mcq"): 50,
    ("subj-physics", "structured"): 4,
    ("subj-ict", "mcq"): 50,
    ("subj-ict", "structured"): 4,
}


def get_slot_count(subject_id: str, question_type: str) -> int:
    """Return canonical question count: MCQ=50, Structured=4, Short=10."""
    qtype = (question_type or "short").strip().lower()
    if (subject_id, qtype) in DEFAULT_SLOT_COUNTS:
        return DEFAULT_SLOT_COUNTS[(subject_id, qtype)]
    if qtype == "mcq":
        return 50
    if qtype == "structured":
        return 4
    return 10

DEFAULT_DAILY_TARGET = 15
DEFAULT_DAILY_DISTRIBUTION = {
    "subj-pure-math": 3,
    "subj-applied-math": 3,
    "subj-physics": 5,
    "subj-ict": 4,
}

ACHIEVEMENT_DEFS: list[dict[str, object]] = [
    {"id": "first_10", "title": "First 10 Questions", "desc": "Complete 10 past-paper questions", "metric": "total_completed", "target": 10, "color": "#2563EB"},
    {"id": "completed_50", "title": "50 Questions Completed", "desc": "Reach 50 completed questions", "metric": "total_completed", "target": 50, "color": "#8B5CF6"},
    {"id": "completed_100", "title": "100 Questions Completed", "desc": "Complete 100 past-paper questions", "metric": "total_completed", "target": 100, "color": "#14B8A6"},
    {"id": "completed_500", "title": "500 Questions Completed", "desc": "Master 500 past-paper questions", "metric": "total_completed", "target": 500, "color": "#F59E0B"},
    {"id": "streak_7", "title": "7-Day Streak", "desc": "Practice questions 7 days in a row", "metric": "best_streak", "target": 7, "color": "#22C55E"},
    {"id": "streak_30", "title": "30-Day Streak", "desc": "Practice questions 30 days in a row", "metric": "best_streak", "target": 30, "color": "#172554"},
    {"id": "daily_target", "title": "Daily Target Achieved", "desc": "Hit your daily practice target", "metric": "best_daily_ratio", "target": 100, "color": "#22C55E"},
    {"id": "papers_5", "title": "5 Papers Completed", "desc": "Mark 5 full/teacher papers complete", "metric": "papers_completed", "target": 5, "color": "#2563EB"},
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

# Modern SaaS Productivity Light & Dark Palettes
LIGHT_PALETTE = {
    "bg_main": "#F5F7FC",
    "shell": "#FFFFFF",
    "card": "#FFFFFF",
    "soft_card": "#F8FAFC",
    "sidebar": "#EFF4FF",
    "sidebar_hover": "#DBEAFE",
    "primary": "#2563EB",
    "primary_hover": "#1D4ED8",
    "navy": "#172554",
    "light_blue": "#EFF6FF",
    "text_main": "#172554",
    "text_muted": "#64748B",
    "border": "#E2E8F0",
    "gridline": "#EEF2F7",
    "input_bg": "#FFFFFF",
    "purple": "#8B5CF6",
    "teal": "#14B8A6",
    "orange": "#F59E0B",
    "green": "#22C55E",
}

DARK_PALETTE = {
    "bg_main": "#111827",
    "shell": "#151F30",
    "card": "#1F2937",
    "soft_card": "#263244",
    "sidebar": "#0F172A",
    "sidebar_hover": "#1E293B",
    "primary": "#2563EB",
    "primary_hover": "#3B82F6",
    "navy": "#E2E8F0",
    "light_blue": "#1E2D4A",
    "text_main": "#F3F4F6",
    "text_muted": "#9CA3AF",
    "border": "#334155",
    "gridline": "#2B374A",
    "input_bg": "#111827",
    "purple": "#A78BFA",
    "teal": "#2DD4BF",
    "orange": "#FBBF24",
    "green": "#4ADE80",
}

PALETTE = LIGHT_PALETTE


def get_palette(theme: str = "light") -> dict[str, str]:
    return DARK_PALETTE if theme == "dark" else LIGHT_PALETTE


def get_subject_visual(subject_id: str | None, subject_name: str = "", theme: str = "light") -> dict[str, str]:
    """Resolve consistent subject-wise colors by ID or name for cards, badges & charts."""
    sid = (subject_id or "").strip()
    if sid in SUBJECT_VISUALS:
        entry = SUBJECT_VISUALS[sid]
    else:
        low = (subject_name or "").strip().lower()
        if "pure" in low:
            entry = SUBJECT_VISUALS["subj-pure-math"]
        elif "applied" in low:
            entry = SUBJECT_VISUALS["subj-applied-math"]
        elif "phys" in low:
            entry = SUBJECT_VISUALS["subj-physics"]
        elif "ict" in low or "comput" in low:
            entry = SUBJECT_VISUALS["subj-ict"]
        else:
            return {
                "name": subject_name or "General",
                "short": subject_name or "General",
                "color": "#2563EB",
                "soft": "#1E2D4A" if theme == "dark" else "#EFF6FF",
                "text": "#60A5FA" if theme == "dark" else "#1D4ED8",
                "border": "#334155" if theme == "dark" else "#DBEAFE",
            }
    is_dark = theme == "dark"
    return {
        "name": entry["name"],
        "short": entry["short"],
        "color": entry["color"],
        "soft": entry["soft_dark"] if is_dark else entry["soft_light"],
        "text": entry["text_dark"] if is_dark else entry["text_light"],
        "border": entry["border_dark"] if is_dark else entry["border_light"],
    }
