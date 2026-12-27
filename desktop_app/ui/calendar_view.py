"""Interactive Day / Week / Month Calendar View matching reference screenshot 2 (studyflow style).

Strict White & Blue palette only. Real SQLite storage + Google Calendar sync queue integration.
"""

from __future__ import annotations

import calendar as pycal
from datetime import date, datetime, time, timedelta
from typing import Any

from PySide6.QtCore import QDate, QRectF, Qt, QTime, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from config import CALENDAR_EVENT_TYPES, DAYS_OF_WEEK, REMINDER_CHOICES, get_palette, get_subject_visual
from database.repositories import (
    CalendarEventRepository,
    ClassRepository,
    SettingsRepository,
    SubjectRepository,
    TaskRepository,
    TimetableRepository,
)
from i18n.translations import Translator
from services.google_calendar_service import GoogleCalendarService

START_HOUR = 6
END_HOUR = 22
HOUR_HEIGHT = 54
TIME_GUTTER = 62

# Light & Dark blue-family event type fills
EVENT_STYLE_MAP: dict[str, tuple[str, str, str]] = {
    # type -> (bg_hex, border_hex, text_hex)
    "class": ("#2563EB", "#1D4ED8", "#FFFFFF"),
    "study": ("#DBEAFE", "#2563EB", "#1E293B"),
    "revision": ("#EFF6FF", "#3B82F6", "#1E293B"),
    "task": ("#F5F8FF", "#60A5FA", "#1E293B"),
    "other": ("#FFFFFF", "#64748B", "#1E293B"),
}

DARK_EVENT_STYLE_MAP: dict[str, tuple[str, str, str]] = {
    "class": ("#2563EB", "#60A5FA", "#FFFFFF"),
    "study": ("#141418", "#3B82F6", "#FAFAFA"),
    "revision": ("#111114", "#60A5FA", "#F4F4F5"),
    "task": ("#0E0E12", "#3B82F6", "#F4F4F5"),
    "other": ("#16161B", "#52525B", "#E4E4E7"),
}


def get_event_style(event_type: str, theme: str = "light") -> tuple[str, str, str]:
    table = DARK_EVENT_STYLE_MAP if theme == "dark" else EVENT_STYLE_MAP
    return table.get(event_type, table["study"])


def _parse_hhmm(hhmm: str) -> int:
    try:
        parts = hhmm.strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return 9 * 60


def layout_overlapping_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Assign horizontal column index and total columns so overlapping events never cover each other."""
    if not events:
        return []
    ordered = sorted(events, key=lambda e: (_parse_hhmm(e["start_time"]), _parse_hhmm(e["end_time"])))
    active: list[tuple[int, int]] = []  # (end_mins, col)
    placed: list[dict[str, Any]] = []

    for ev in ordered:
        start_m = _parse_hhmm(ev["start_time"])
        end_m = max(start_m + 30, _parse_hhmm(ev["end_time"]))
        active = [(e_end, col) for (e_end, col) in active if e_end > start_m]
        used_cols = {col for _, col in active}
        col = 0
        while col in used_cols:
            col += 1
        active.append((end_m, col))
        ev_copy = dict(ev)
        ev_copy["_start_m"] = start_m
        ev_copy["_end_m"] = end_m
        ev_copy["_col"] = col
        placed.append(ev_copy)

    # Second pass: determine max concurrent columns overlapping each event
    for item in placed:
        concurrent = [
            other["_col"]
            for other in placed
            if other["_start_m"] < item["_end_m"] and other["_end_m"] > item["_start_m"]
        ]
        item["_cols"] = max(concurrent) + 1 if concurrent else 1
    return placed


class EventDialog(QDialog):
    """Create / edit dialog for calendar events with Google Calendar reminder choices."""

    def __init__(
        self,
        subjects: list[dict[str, Any]],
        event: dict[str, Any] | None = None,
        default_date: date | None = None,
        default_hour: int = 9,
        default_reminder: int = 15,
        google_connected: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.event = event
        self.delete_requested = False
        is_edit = bool(event and not str(event.get("id", "")).startswith("virt-"))
        self.setWindowTitle("Edit Calendar Event" if is_edit else "Add Calendar Event")
        self.setMinimumWidth(460)

        form = QFormLayout(self)
        form.setSpacing(10)

        self.title_edit = QLineEdit(event["title"] if event else "")
        self.title_edit.setPlaceholderText("e.g., Physics Paper I Discussion")

        self.type_combo = QComboBox()
        for key, label in CALENDAR_EVENT_TYPES:
            self.type_combo.addItem(label, key)
        if event:
            idx = self.type_combo.findData(event.get("event_type", "study"))
            if idx >= 0:
                self.type_combo.setCurrentIndex(idx)

        self.subject_combo = QComboBox()
        self.subject_combo.addItem("General", "")
        for s in subjects:
            self.subject_combo.addItem(s["name"], s["id"])
        if event and event.get("subject_id"):
            idx = self.subject_combo.findData(event["subject_id"])
            if idx >= 0:
                self.subject_combo.setCurrentIndex(idx)

        target_d = date.fromisoformat(event["event_date"]) if event else (default_date or date.today())
        self.date_edit = QDateEdit(QDate(target_d.year, target_d.month, target_d.day))
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")

        start_m = _parse_hhmm(event["start_time"]) if event else default_hour * 60
        end_m = _parse_hhmm(event["end_time"]) if event else min(23 * 60, (default_hour + 1) * 60)
        self.start_edit = QTimeEdit(QTime(start_m // 60, start_m % 60))
        self.start_edit.setDisplayFormat("HH:mm")
        self.end_edit = QTimeEdit(QTime(end_m // 60, end_m % 60))
        self.end_edit.setDisplayFormat("HH:mm")

        self.reminder_combo = QComboBox()
        for mins, label in REMINDER_CHOICES:
            self.reminder_combo.addItem(label, mins)
        rem_val = int(event.get("reminder_minutes", default_reminder)) if event else default_reminder
        r_idx = self.reminder_combo.findData(rem_val)
        if r_idx >= 0:
            self.reminder_combo.setCurrentIndex(r_idx)

        self.url_edit = QLineEdit(event.get("meeting_url", "") if event else "")
        self.url_edit.setPlaceholderText("https://meet.google.com/...")

        self.desc_edit = QTextEdit(event.get("description", "") if event else "")
        self.desc_edit.setMaximumHeight(80)

        self.sync_check = QCheckBox(
            "Sync this event & phone reminder to Google Calendar"
            if google_connected
            else "Queue for Google Calendar sync when connected"
        )
        self.sync_check.setChecked(True)

        form.addRow("Title *", self.title_edit)
        form.addRow("Type", self.type_combo)
        form.addRow("Subject", self.subject_combo)
        form.addRow("Date", self.date_edit)
        form.addRow("Start Time", self.start_edit)
        form.addRow("End Time", self.end_edit)
        form.addRow("Reminder", self.reminder_combo)
        form.addRow("Meeting URL", self.url_edit)
        form.addRow("Description", self.desc_edit)
        form.addRow("", self.sync_check)

        btn_row = QHBoxLayout()
        if is_edit:
            del_btn = QPushButton("Delete")
            del_btn.setObjectName("dangerButton")
            del_btn.clicked.connect(self._on_delete)
            btn_row.addWidget(del_btn)
        btn_row.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        btn_row.addWidget(buttons)
        form.addRow(btn_row)

    def _on_delete(self) -> None:
        self.delete_requested = True
        self.accept()

    def get_values(self) -> dict[str, Any]:
        return {
            "title": self.title_edit.text().strip(),
            "event_type": str(self.type_combo.currentData()),
            "subject_id": self.subject_combo.currentData(),
            "event_date": self.date_edit.date().toString("yyyy-MM-dd"),
            "start_time": self.start_edit.time().toString("HH:mm"),
            "end_time": self.end_edit.time().toString("HH:mm"),
            "reminder_minutes": int(self.reminder_combo.currentData()),
            "meeting_url": self.url_edit.text().strip(),
            "description": self.desc_edit.toPlainText().strip(),
            "sync_google": self.sync_check.isChecked(),
        }


class TimeGridCanvas(QWidget):
    """Custom QPainter hourly grid for Day and Week views matching Screenshot 2."""

    slot_clicked = Signal(str, int)  # iso_date, hour
    event_clicked = Signal(dict)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._days: list[date] = []
        self._events_by_day: dict[str, list[dict[str, Any]]] = {}
        self._hit_boxes: list[tuple[QRectF, dict[str, Any]]] = []
        self._theme: str = "light"
        self.setMinimumHeight((END_HOUR - START_HOUR + 1) * HOUR_HEIGHT + 16)
        self.setMouseTracking(True)

    def set_theme(self, theme: str) -> None:
        self._theme = "dark" if theme == "dark" else "light"
        self.update()

    def set_data(self, days: list[date], events_by_day: dict[str, list[dict[str, Any]]]) -> None:
        self._days = days
        self._events_by_day = events_by_day
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        h = self.height()
        pal = get_palette(self._theme)
        is_dark = self._theme == "dark"
        accent_hex = "#60A5FA" if is_dark else pal["primary"]
        p.fillRect(self.rect(), QColor(pal["card"]))

        if not self._days:
            return

        col_count = len(self._days)
        col_w = max(80.0, (w - TIME_GUTTER) / col_count)
        today_str = date.today().isoformat()
        now_hour = datetime.now().hour

        # Highlight today's column lightly
        for idx, day in enumerate(self._days):
            if day.isoformat() == today_str:
                x = TIME_GUTTER + idx * col_w
                p.fillRect(QRectF(x, 0, col_w, h), QColor(pal["soft_card"]))

        # Draw horizontal hour gridlines and time labels
        time_font = QFont("Segoe UI", 9)
        for i, hour in enumerate(range(START_HOUR, END_HOUR + 1)):
            y = float(i * HOUR_HEIGHT)
            p.setPen(QPen(QColor(pal["border"]), 1))
            p.drawLine(TIME_GUTTER, int(y), w, int(y))

            is_now_hr = hour == now_hour
            p.setPen(QColor(accent_hex if is_now_hr else pal["text_muted"]))
            time_font.setBold(is_now_hr)
            p.setFont(time_font)
            p.drawText(QRectF(0, y + 2, TIME_GUTTER - 8, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, f"{hour:02d}:00")

        # Draw vertical day column borders
        p.setPen(QPen(QColor(pal["border"]), 1))
        for idx in range(col_count + 1):
            x = int(TIME_GUTTER + idx * col_w)
            p.drawLine(x, 0, x, h)

        # Draw current-time indicator bar
        now = datetime.now()
        now_m = now.hour * 60 + now.minute
        if START_HOUR * 60 <= now_m <= (END_HOUR + 1) * 60:
            now_y = ((now_m - START_HOUR * 60) / 60.0) * HOUR_HEIGHT
            for idx, day in enumerate(self._days):
                if day.isoformat() == today_str:
                    x0 = TIME_GUTTER + idx * col_w
                    p.setPen(QPen(QColor(accent_hex), 2))
                    p.drawLine(int(x0), int(now_y), int(x0 + col_w), int(now_y))
                    p.setBrush(QColor(accent_hex))
                    p.drawEllipse(QRectF(x0 - 3, now_y - 3, 6, 6))

        # Draw event blocks with overlap handling
        self._hit_boxes = []
        title_font = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        sub_font = QFont("Segoe UI", 8)

        for idx, day in enumerate(self._days):
            iso = day.isoformat()
            laid_out = layout_overlapping_events(self._events_by_day.get(iso, []))
            base_x = TIME_GUTTER + idx * col_w
            for ev in laid_out:
                start_m = max(START_HOUR * 60, ev["_start_m"])
                end_m = min((END_HOUR + 1) * 60, max(start_m + 30, ev["_end_m"]))
                top = ((start_m - START_HOUR * 60) / 60.0) * HOUR_HEIGHT + 2
                height = max(28.0, ((end_m - start_m) / 60.0) * HOUR_HEIGHT - 4)
                cols = ev["_cols"]
                slot_w = (col_w - 8) / cols
                left = base_x + 4 + ev["_col"] * slot_w
                rect = QRectF(left, top, slot_w - 2, height)

                bg_hex, border_hex, text_hex = get_event_style(ev.get("event_type", "study"), self._theme)
                if ev.get("subject_id"):
                    vis = get_subject_visual(ev.get("subject_id"), ev.get("subject_name", ""), self._theme)
                    if ev.get("event_type") != "class":
                        bg_hex = vis["soft"]
                        border_hex = vis["color"]
                        text_hex = "#FAFAFA" if is_dark else "#0F172A"
                p.setBrush(QColor(bg_hex))
                p.setPen(QPen(QColor(border_hex), 1.5))
                p.drawRoundedRect(rect, 12, 12)
                if ev.get("subject_id"):
                    vis = get_subject_visual(ev.get("subject_id"), ev.get("subject_name", ""), self._theme)
                    p.setBrush(QColor(vis["color"]))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawRoundedRect(QRectF(rect.x() + 2, rect.y() + 4, 4, max(12.0, rect.height() - 8)), 2, 2)

                p.setPen(QColor(text_hex))
                p.setFont(title_font)
                badge = " [G]" if ev.get("google_event_id") else ""
                p.drawText(
                    QRectF(rect.x() + 8, rect.y() + 5, rect.width() - 14, 18),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    f"{ev['title']}{badge}",
                )
                if height >= 44:
                    p.setFont(sub_font)
                    sub_color = "#EFF6FF" if ev.get("event_type") == "class" else pal["text_muted"]
                    p.setPen(QColor(sub_color))
                    p.drawText(
                        QRectF(rect.x() + 8, rect.y() + 23, rect.width() - 14, 16),
                        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                        f"{ev['start_time']} - {ev['end_time']}",
                    )
                self._hit_boxes.append((rect, ev))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pos = event.position()
        # Check event hitboxes first (reverse order for top-most)
        for rect, ev in reversed(self._hit_boxes):
            if rect.contains(pos):
                self.event_clicked.emit(ev)
                return

        if pos.x() >= TIME_GUTTER and self._days:
            col_w = max(80.0, (self.width() - TIME_GUTTER) / len(self._days))
            col_idx = min(len(self._days) - 1, max(0, int((pos.x() - TIME_GUTTER) / col_w)))
            hour = min(END_HOUR, max(START_HOUR, START_HOUR + int(pos.y() / HOUR_HEIGHT)))
            self.slot_clicked.emit(self._days[col_idx].isoformat(), hour)


class CalendarView(QWidget):
    """Full Day / Week / Month Calendar View backed by SQLite + Google Calendar sync queue."""

    data_changed = Signal()

    def __init__(
        self,
        events_repo: CalendarEventRepository,
        classes_repo: ClassRepository,
        timetable_repo: TimetableRepository,
        tasks_repo: TaskRepository,
        subjects_repo: SubjectRepository,
        settings_repo: SettingsRepository,
        google_service: GoogleCalendarService,
        translator: Translator,
    ) -> None:
        super().__init__()
        self.events_repo = events_repo
        self.classes_repo = classes_repo
        self.timetable_repo = timetable_repo
        self.tasks_repo = tasks_repo
        self.subjects_repo = subjects_repo
        self.settings_repo = settings_repo
        self.google_service = google_service
        self.translator = translator

        self._mode = "week"  # day | week | month
        self._anchor = date.today()
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 20)
        root.setSpacing(14)

        # Top Centered Pill Selector Bar (matching Screenshot 2)
        top_bar = QHBoxLayout()
        self.sync_status_lbl = QLabel("")
        self.sync_status_lbl.setObjectName("mutedText")
        top_bar.addWidget(self.sync_status_lbl)
        top_bar.addStretch(1)

        self.mode_buttons: dict[str, QPushButton] = {}
        for mode, key in (("day", "day_view"), ("week", "week_view"), ("month", "month_view")):
            btn = QPushButton(self.translator.t(key))
            btn.setObjectName("viewPill")
            btn.clicked.connect(lambda _=False, m=mode: self._set_mode(m))
            top_bar.addWidget(btn)
            self.mode_buttons[mode] = btn

        top_bar.addStretch(1)

        self.sync_btn = QPushButton(self.translator.t("sync_now"))
        self.sync_btn.setObjectName("secondaryButton")
        self.sync_btn.clicked.connect(self._sync_now)
        top_bar.addWidget(self.sync_btn)
        root.addLayout(top_bar)

        # Large Pure White Rounded Calendar Card
        self.card = QFrame()
        self.card.setObjectName("card")
        cv = QVBoxLayout(self.card)
        cv.setContentsMargins(22, 18, 22, 18)
        cv.setSpacing(12)

        # Header inside card: "This week" + circular "+" button + "< Date >"
        hdr = QHBoxLayout()
        self.heading_lbl = QLabel(self.translator.t("this_week"))
        self.heading_lbl.setObjectName("calendarHeading")
        hdr.addWidget(self.heading_lbl)
        hdr.addStretch(1)

        add_round = QPushButton("+")
        add_round.setObjectName("roundAddButton")
        add_round.setToolTip("Add calendar event")
        add_round.clicked.connect(lambda: self._open_event_dialog(default_date=self._anchor, default_hour=9))
        hdr.addWidget(add_round)
        hdr.addSpacing(10)

        prev_btn = QPushButton("<")
        prev_btn.setObjectName("secondaryButton")
        prev_btn.setFixedWidth(36)
        prev_btn.clicked.connect(lambda: self._navigate(-1))
        self.date_range_lbl = QLabel("")
        self.date_range_lbl.setObjectName("sectionTitle")
        next_btn = QPushButton(">")
        next_btn.setObjectName("secondaryButton")
        next_btn.setFixedWidth(36)
        next_btn.clicked.connect(lambda: self._navigate(1))
        today_btn = QPushButton(self.translator.t("today"))
        today_btn.setObjectName("presetButton")
        today_btn.clicked.connect(self._go_today)

        hdr.addWidget(prev_btn)
        hdr.addWidget(self.date_range_lbl)
        hdr.addWidget(next_btn)
        hdr.addWidget(today_btn)
        cv.addLayout(hdr)

        # Day header row for Week/Day views
        self.day_header_row = QHBoxLayout()
        self.day_header_row.setContentsMargins(TIME_GUTTER, 0, 0, 0)
        cv.addLayout(self.day_header_row)

        # Scrollable Time Grid for Week/Day
        self.grid_scroll = QScrollArea()
        self.grid_scroll.setWidgetResizable(True)
        self.grid_canvas = TimeGridCanvas()
        self.grid_canvas.slot_clicked.connect(
            lambda iso, hr: self._open_event_dialog(default_date=date.fromisoformat(iso), default_hour=hr)
        )
        self.grid_canvas.event_clicked.connect(lambda ev: self._open_event_dialog(event=ev))
        self.grid_scroll.setWidget(self.grid_canvas)
        cv.addWidget(self.grid_scroll, 1)

        # Month View Container
        self.month_container = QWidget()
        self.month_grid = QGridLayout(self.month_container)
        self.month_grid.setSpacing(6)
        cv.addWidget(self.month_container, 1)

        # Legend row
        legend = QHBoxLayout()
        for label, bg in (
            ("Online Class", "#2563EB"),
            ("Study Session", "#DBEAFE"),
            ("Revision", "#EFF6FF"),
            ("Daily Task", "#F5F8FF"),
            ("Other", "#FFFFFF"),
        ):
            dot = QLabel()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet(f"background-color: {bg}; border: 1px solid #2563EB; border-radius: 3px;")
            txt = QLabel(label)
            txt.setObjectName("mutedText")
            legend.addWidget(dot)
            legend.addWidget(txt)
            legend.addSpacing(10)
        legend.addStretch(1)
        cv.addLayout(legend)

        root.addWidget(self.card, 1)

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        self.refresh()

    def _go_today(self) -> None:
        self._anchor = date.today()
        self.refresh()

    def _navigate(self, delta: int) -> None:
        if self._mode == "day":
            self._anchor += timedelta(days=delta)
        elif self._mode == "week":
            self._anchor += timedelta(weeks=delta)
        else:
            month = self._anchor.month - 1 + delta
            year = self._anchor.year + month // 12
            month = month % 12 + 1
            day = min(self._anchor.day, pycal.monthrange(year, month)[1])
            self._anchor = date(year, month, day)
        self.refresh()

    def _events_for_range(self, start_d: date, end_d: date) -> dict[str, list[dict[str, Any]]]:
        mapping: dict[str, list[dict[str, Any]]] = {}
        direct = self.events_repo.list_between(start_d.isoformat(), end_d.isoformat())
        source_covered: set[tuple[str, str]] = set()
        for ev in direct:
            mapping.setdefault(ev["event_date"], []).append(ev)
            if ev.get("source_kind") and ev.get("source_id"):
                source_covered.add((str(ev["source_kind"]), str(ev["source_id"])))

        # Overlay recurring weekly classes & timetable slots on matching weekdays
        classes = self.classes_repo.list_all()
        timetable = self.timetable_repo.list_all()
        cur = start_d
        while cur <= end_d:
            iso = cur.isoformat()
            weekday = DAYS_OF_WEEK[cur.weekday()]
            for cls in classes:
                if cls["day_of_week"] == weekday and ("class", cls["id"]) not in source_covered:
                    mapping.setdefault(iso, []).append(
                        {
                            "id": f"virt-cls-{cls['id']}-{iso}",
                            "title": cls["class_name"],
                            "event_type": "class",
                            "subject_id": cls.get("subject_id"),
                            "event_date": iso,
                            "start_time": cls["start_time"],
                            "end_time": cls["end_time"],
                            "description": f"Teacher: {cls.get('teacher_name', '')}".strip(),
                            "meeting_url": cls.get("meeting_url", ""),
                            "reminder_minutes": cls.get("reminder_minutes", 15),
                            "source_kind": "class",
                            "source_id": cls["id"],
                        }
                    )
            for slot in timetable:
                if slot["day_of_week"] == weekday and ("timetable", slot["id"]) not in source_covered:
                    mapping.setdefault(iso, []).append(
                        {
                            "id": f"virt-tt-{slot['id']}-{iso}",
                            "title": slot["title"],
                            "event_type": "revision",
                            "subject_id": slot.get("subject_id"),
                            "event_date": iso,
                            "start_time": slot["start_time"],
                            "end_time": slot["end_time"],
                            "description": slot.get("notes", ""),
                            "meeting_url": "",
                            "reminder_minutes": slot.get("reminder_minutes", 15),
                            "source_kind": "timetable",
                            "source_id": slot["id"],
                        }
                    )
            cur += timedelta(days=1)
        return mapping

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def refresh(self) -> None:
        for mode, btn in self.mode_buttons.items():
            btn.setProperty("active", "true" if mode == self._mode else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        status = self.google_service.get_status()
        if status["connected"]:
            pending_txt = f" · {status['pending_count']} queued" if status["pending_count"] else ""
            self.sync_status_lbl.setText(f"Google Calendar: Connected{pending_txt}")
        else:
            pending_txt = f" · {status['pending_count']} queued" if status["pending_count"] else ""
            self.sync_status_lbl.setText(f"Offline Local Calendar{pending_txt}")

        self.heading_lbl.setText(
            self.translator.t("this_week") if self._mode == "week" else self._anchor.strftime("%B %Y")
        )

        if self._mode == "month":
            self.grid_scroll.hide()
            self.month_container.show()
            self._clear_layout(self.day_header_row)
            self.date_range_lbl.setText(self._anchor.strftime("%B %Y"))
            self._render_month()
        else:
            self.month_container.hide()
            self.grid_scroll.show()
            if self._mode == "day":
                days = [self._anchor]
                self.date_range_lbl.setText(self._anchor.strftime("%d %B %Y"))
            else:
                mon = self._anchor - timedelta(days=self._anchor.weekday())
                days = [mon + timedelta(days=i) for i in range(7)]
                self.date_range_lbl.setText(f"{days[0].strftime('%d %b')} - {days[-1].strftime('%d %b')}")

            self._clear_layout(self.day_header_row)
            today_iso = date.today().isoformat()
            theme = self.settings_repo.get("theme", "light")
            pal = get_palette(theme)
            accent_hex = "#60A5FA" if theme == "dark" else pal["primary"]
            self.grid_canvas.set_theme(theme)
            for day in days:
                lbl = QLabel(f"{day.strftime('%a')} {day.day}")
                lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                color = accent_hex if day.isoformat() == today_iso else pal["text_main"]
                weight = "700" if day.isoformat() == today_iso else "600"
                lbl.setStyleSheet(f"color: {color}; font-weight: {weight}; font-size: 13px; padding: 4px 0;")
                self.day_header_row.addWidget(lbl, 1)

            events_map = self._events_for_range(days[0], days[-1])
            self.grid_canvas.set_data(days, events_map)

    def _render_month(self) -> None:
        self._clear_layout(self.month_grid)
        pal = get_palette(self.settings_repo.get("theme", "light"))
        for col, name in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
            h = QLabel(name)
            h.setAlignment(Qt.AlignmentFlag.AlignCenter)
            h.setStyleSheet(f"color: {pal['text_muted']}; font-weight: 700; padding: 4px;")
            self.month_grid.addWidget(h, 0, col)

        cal = pycal.Calendar(firstweekday=0)
        weeks = cal.monthdatescalendar(self._anchor.year, self._anchor.month)
        events_map = self._events_for_range(weeks[0][0], weeks[-1][-1])
        today_iso = date.today().isoformat()

        theme = self.settings_repo.get("theme", "light")
        pal = get_palette(theme)
        is_dark = theme == "dark"
        accent_hex = "#60A5FA" if is_dark else pal["primary"]
        self.grid_canvas.set_theme(theme)

        for r_idx, week in enumerate(weeks, start=1):
            for c_idx, day in enumerate(week):
                cell = QFrame()
                is_today = day.isoformat() == today_iso
                in_month = day.month == self._anchor.month
                bg = pal["light_blue"] if is_today else (pal["card"] if in_month else pal["soft_card"])
                border = pal["primary"] if is_today else pal["border"]
                cell.setStyleSheet(f"background-color: {bg}; border: 1px solid {border}; border-radius: 10px;")
                cv = QVBoxLayout(cell)
                cv.setContentsMargins(6, 5, 6, 5)
                cv.setSpacing(3)

                day_btn = QPushButton(str(day.day))
                day_btn.setStyleSheet(
                    f"text-align: left; border: none; font-weight: 700; "
                    f"color: {accent_hex if is_today else (pal['text_main'] if in_month else pal['text_muted'])}; background: transparent;"
                )
                d_copy = day
                day_btn.clicked.connect(lambda _=False, target=d_copy: self._open_event_dialog(default_date=target))
                cv.addWidget(day_btn)

                for ev in events_map.get(day.isoformat(), [])[:2]:
                    ev_btn = QPushButton(f"{ev['start_time']} {ev['title']}")
                    bg_h, bd_h, tx_h = get_event_style(ev.get("event_type", "study"), theme)
                    ev_btn.setStyleSheet(
                        f"text-align: left; font-size: 10px; font-weight: 600; padding: 2px 5px; "
                        f"background-color: {bg_h}; color: {tx_h}; border: 1px solid {bd_h}; border-radius: 6px;"
                    )
                    ev_copy = dict(ev)
                    ev_btn.clicked.connect(lambda _=False, e=ev_copy: self._open_event_dialog(event=e))
                    cv.addWidget(ev_btn)
                cv.addStretch(1)
                self.month_grid.addWidget(cell, r_idx, c_idx)

    def _open_event_dialog(
        self,
        event: dict[str, Any] | None = None,
        default_date: date | None = None,
        default_hour: int = 9,
    ) -> None:
        default_rem = int(self.settings_repo.get("default_reminder_minutes", "15") or 15)
        dlg = EventDialog(
            subjects=self.subjects_repo.list_all(),
            event=event,
            default_date=default_date or self._anchor,
            default_hour=default_hour,
            default_reminder=default_rem,
            google_connected=self.google_service.is_connected(),
            parent=self,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        if dlg.delete_requested and event and not str(event.get("id", "")).startswith("virt-"):
            msg = f"Delete '{event['title']}'?"
            if event.get("google_event_id"):
                msg += "\n\nThis will also remove the linked event from your Google Calendar."
            if QMessageBox.question(self, "Confirm Delete", msg) == QMessageBox.StandardButton.Yes:
                if event.get("google_event_id"):
                    self.google_service.queue_event_delete(event)
                self.events_repo.delete(event["id"])
                if self.google_service.is_connected():
                    self.google_service.sync_pending()
                self.refresh()
                self.data_changed.emit()
            return

        vals = dlg.get_values()
        if not vals["title"]:
            QMessageBox.warning(self, "Validation Error", "Event title is required.")
            return
        if vals["end_time"] <= vals["start_time"]:
            QMessageBox.warning(self, "Validation Error", "End time must be after start time.")
            return

        is_virtual = bool(event and str(event.get("id", "")).startswith("virt-"))
        payload = {
            "id": event["id"] if event and not is_virtual else "",
            "title": vals["title"],
            "event_type": vals["event_type"],
            "subject_id": vals["subject_id"],
            "event_date": vals["event_date"],
            "start_time": vals["start_time"],
            "end_time": vals["end_time"],
            "reminder_minutes": vals["reminder_minutes"],
            "meeting_url": vals["meeting_url"],
            "description": vals["description"],
            "source_kind": event.get("source_kind", "manual") if event else "manual",
            "source_id": event.get("source_id", "") if event else "",
            "google_event_id": event.get("google_event_id", "") if event and not is_virtual else "",
            "sync_status": "pending" if vals["sync_google"] else "local",
        }
        saved = self.events_repo.upsert(payload)
        if vals["sync_google"]:
            self.google_service.queue_event_upsert(saved)
            if self.google_service.is_connected():
                self.google_service.sync_pending()
        self.refresh()
        self.data_changed.emit()

    def _sync_now(self) -> None:
        self.google_service.materialize_recurring_schedule_events()
        res = self.google_service.sync_pending()
        self.refresh()
        if res["errors"]:
            QMessageBox.warning(self, "Google Calendar Sync", "\n".join(res["errors"][:3]))
        else:
            QMessageBox.information(self, "Sync Complete", f"Synchronized {res['synced']} event(s) with Google Calendar.")
