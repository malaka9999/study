"""Weekly Study Tracker calculating study hours from completed non-paused sessions."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import get_palette, get_subject_visual
from database.repositories import StudySessionRepository
from i18n.translations import Translator


class TrackerView(QWidget):
    def __init__(self, sessions_repo: StudySessionRepository, translator: Translator) -> None:
        super().__init__()
        self.sessions_repo = sessions_repo
        self.translator = translator
        self._theme = "light"
        self._week_offset = 0
        self._card_frames: dict[str, QFrame] = {}
        self._build_ui()

    def set_theme(self, theme: str) -> None:
        self._theme = "dark" if theme == "dark" else "light"
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        header = QHBoxLayout()
        title_col = QVBoxLayout()
        self.title_lbl = QLabel(self.translator.t("nav_tracker"))
        self.title_lbl.setObjectName("pageTitle")
        self.range_lbl = QLabel("")
        self.range_lbl.setObjectName("mutedText")
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.range_lbl)
        header.addLayout(title_col)
        header.addStretch(1)

        prev_btn = QPushButton("Previous Week")
        prev_btn.setObjectName("secondaryButton")
        prev_btn.clicked.connect(lambda: self._shift_week(-1))
        curr_btn = QPushButton("This Week")
        curr_btn.setObjectName("secondaryButton")
        curr_btn.clicked.connect(self._reset_week)
        next_btn = QPushButton("Next Week")
        next_btn.setObjectName("secondaryButton")
        next_btn.clicked.connect(lambda: self._shift_week(1))

        header.addWidget(prev_btn)
        header.addWidget(curr_btn)
        header.addWidget(next_btn)
        layout.addLayout(header)

        self.cards_grid = QGridLayout()
        self.cards_grid.setSpacing(12)
        self.subject_cards: dict[str, QLabel] = {}
        for idx, name in enumerate(["Pure Mathematics", "Applied Mathematics", "Physics", "ICT", "Total Weekly Hours"]):
            frame = QFrame()
            frame.setObjectName("card")
            vb = QVBoxLayout(frame)
            vb.setContentsMargins(16, 12, 16, 12)
            lbl = QLabel(name)
            lbl.setObjectName("mutedText")
            val = QLabel("0.00 h")
            val.setObjectName("metricValue")
            vb.addWidget(lbl)
            vb.addWidget(val)
            self.cards_grid.addWidget(frame, 0, idx)
            self.subject_cards[name] = val
            self._card_frames[name] = frame
        layout.addLayout(self.cards_grid)

        self.daily_lbl = QLabel("Daily Breakdown")
        self.daily_lbl.setObjectName("sectionTitle")
        layout.addWidget(self.daily_lbl)

        self.daily_table = QTableWidget(7, 3)
        self.daily_table.setHorizontalHeaderLabels(["Day", "Date", "Hours Studied"])
        self.daily_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.daily_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.daily_table, 1)

    def _shift_week(self, delta: int) -> None:
        self._week_offset += delta
        self.refresh()

    def _reset_week(self) -> None:
        self._week_offset = 0
        self.refresh()

    def refresh(self) -> None:
        self.title_lbl.setText(self.translator.t("nav_tracker"))
        ref = date.today() + timedelta(weeks=self._week_offset)
        summary = self.sessions_repo.get_weekly_summary(ref)
        self.range_lbl.setText(f"{summary['week_start']}  to  {summary['week_end']}  (paused time excluded)")

        pal = get_palette(self._theme)
        by_subj = summary["by_subject"]
        for name in ["Pure Mathematics", "Applied Mathematics", "Physics", "ICT"]:
            secs = by_subj.get(name, 0)
            self.subject_cards[name].setText(f"{secs / 3600:.2f} h")
            vis = get_subject_visual("", name, self._theme)
            self._card_frames[name].setStyleSheet(
                f"QFrame#card {{ background-color: {pal['card']}; border: 1px solid {vis['border']}; "
                f"border-left: 4px solid {vis['color']}; border-radius: 18px; }}"
            )
            self.subject_cards[name].setStyleSheet(f"color: {vis['text']}; font-size: 26px; font-weight: 700;")
        self.subject_cards["Total Weekly Hours"].setText(f"{summary['total_seconds'] / 3600:.2f} h")

        items = sorted(summary["by_day"].items())
        self.daily_table.setRowCount(len(items))
        for i, (day_str, secs) in enumerate(items):
            d = date.fromisoformat(day_str)
            self.daily_table.setItem(i, 0, QTableWidgetItem(d.strftime("%A")))
            self.daily_table.setItem(i, 1, QTableWidgetItem(day_str))
            self.daily_table.setItem(i, 2, QTableWidgetItem(f"{secs / 3600:.2f} h"))
