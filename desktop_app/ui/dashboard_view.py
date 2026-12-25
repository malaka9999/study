"""Redesigned 3-column Dashboard matching Reference Screenshot 1 (Welcome, Student! layout).

Strict White & Blue palette only.
"""

from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCalendarWidget,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from config import DAYS_OF_WEEK
from database.repositories import (
    CalendarEventRepository,
    ClassRepository,
    SettingsRepository,
    StudySessionRepository,
    SubjectRepository,
    TaskRepository,
    TaskTemplateRepository,
)
from i18n.translations import Translator
from services.google_calendar_service import GoogleCalendarService


class DashboardView(QWidget):
    open_timer_requested = Signal(str, bool)  # subject_id, auto_start
    open_calendar_requested = Signal()
    open_settings_requested = Signal()

    def __init__(
        self,
        subjects_repo: SubjectRepository,
        tasks_repo: TaskRepository,
        templates_repo: TaskTemplateRepository,
        sessions_repo: StudySessionRepository,
        classes_repo: ClassRepository,
        settings_repo: SettingsRepository,
        calendar_repo: CalendarEventRepository,
        google_service: GoogleCalendarService,
        translator: Translator,
    ) -> None:
        super().__init__()
        self.subjects_repo = subjects_repo
        self.tasks_repo = tasks_repo
        self.templates_repo = templates_repo
        self.sessions_repo = sessions_repo
        self.classes_repo = classes_repo
        self.settings_repo = settings_repo
        self.calendar_repo = calendar_repo
        self.google_service = google_service
        self.translator = translator

        self._build_ui()

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start()
        self._update_clock()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(18)

        # Header matching Screenshot 1: "Welcome, Student!" + Blue Status Badge + Clock + Focus Timer
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        self.welcome_lbl = QLabel(self.translator.t("welcome_title"))
        self.welcome_lbl.setObjectName("welcomeTitle")
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.status_badge = QLabel(self.translator.t("welcome_status"))
        self.status_badge.setObjectName("statusBadge")
        self.date_lbl = QLabel()
        self.date_lbl.setObjectName("mutedText")
        status_row.addWidget(self.status_badge)
        status_row.addWidget(self.date_lbl)
        status_row.addStretch(1)
        title_col.addWidget(self.welcome_lbl)
        title_col.addLayout(status_row)
        header.addLayout(title_col, 1)

        self.clock_lbl = QLabel("00:00:00")
        self.clock_lbl.setObjectName("clockLabel")
        header.addWidget(self.clock_lbl)
        header.addSpacing(8)

        self.timer_btn = QPushButton(self.translator.t("open_timer"))
        self.timer_btn.setObjectName("primaryButton")
        self.timer_btn.clicked.connect(lambda: self.open_timer_requested.emit("", False))
        header.addWidget(self.timer_btn)
        layout.addLayout(header)

        # 3-COLUMN SPACIOUS BODY MATCHING SCREENSHOT 1
        columns = QHBoxLayout()
        columns.setSpacing(16)

        # === COLUMN 1: Today's Classes & Study Tasks (tall white card) ===
        col1_card = QFrame()
        col1_card.setObjectName("card")
        c1 = QVBoxLayout(col1_card)
        c1.setContentsMargins(18, 18, 18, 18)
        c1.setSpacing(12)

        self.col1_title = QLabel(self.translator.t("today_classes"))
        self.col1_title.setObjectName("sectionTitle")
        c1.addWidget(self.col1_title)

        self.today_classes_list = QVBoxLayout()
        self.today_classes_list.setSpacing(8)
        c1.addLayout(self.today_classes_list)

        tasks_hdr = QLabel(self.translator.t("today_tasks"))
        tasks_hdr.setObjectName("sectionTitle")
        c1.addWidget(tasks_hdr)

        self.today_tasks_list = QVBoxLayout()
        self.today_tasks_list.setSpacing(6)
        c1.addLayout(self.today_tasks_list)

        preset_lbl = QLabel("One-Click Quick Tasks")
        preset_lbl.setObjectName("mutedText")
        c1.addWidget(preset_lbl)
        self.preset_grid = QGridLayout()
        self.preset_grid.setSpacing(8)
        c1.addLayout(self.preset_grid)
        c1.addStretch(1)
        columns.addWidget(col1_card, 4)

        # === COLUMN 2: Quick Start Study Card + Interactive Mini Calendar ===
        col2_box = QVBoxLayout()
        col2_box.setSpacing(16)

        quick_card = QFrame()
        quick_card.setObjectName("card")
        qc = QVBoxLayout(quick_card)
        qc.setContentsMargins(18, 16, 18, 16)
        qc.setSpacing(10)

        self.quick_title = QLabel(self.translator.t("quick_study"))
        self.quick_title.setObjectName("sectionTitle")
        qc.addWidget(self.quick_title)

        # Exam countdown + weekly hours pills row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.countdown_lbl = QLabel("0 days")
        self.countdown_lbl.setObjectName("statusBadge")
        self.weekly_lbl = QLabel("0.0 h this week")
        self.weekly_lbl.setObjectName("statusBadge")
        self.completed_lbl = QLabel("0 / 0 done")
        self.completed_lbl.setObjectName("statusBadge")
        kpi_row.addWidget(self.countdown_lbl)
        kpi_row.addWidget(self.weekly_lbl)
        kpi_row.addWidget(self.completed_lbl)
        kpi_row.addStretch(1)
        qc.addLayout(kpi_row)

        self.quick_grid = QGridLayout()
        self.quick_grid.setSpacing(10)
        qc.addLayout(self.quick_grid)
        col2_box.addWidget(quick_card)

        cal_card = QFrame()
        cal_card.setObjectName("card")
        cal_l = QVBoxLayout(cal_card)
        cal_l.setContentsMargins(16, 14, 16, 14)
        cal_l.setSpacing(8)
        cal_hdr = QHBoxLayout()
        self.cal_title = QLabel(self.translator.t("my_calendar"))
        self.cal_title.setObjectName("sectionTitle")
        open_cal_btn = QPushButton("Open Full Calendar")
        open_cal_btn.setObjectName("presetButton")
        open_cal_btn.clicked.connect(self.open_calendar_requested.emit)
        cal_hdr.addWidget(self.cal_title)
        cal_hdr.addStretch(1)
        cal_hdr.addWidget(open_cal_btn)
        cal_l.addLayout(cal_hdr)

        self.mini_cal = QCalendarWidget()
        self.mini_cal.setGridVisible(False)
        self.mini_cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.mini_cal.setMaximumHeight(240)
        cal_l.addWidget(self.mini_cal)
        col2_box.addWidget(cal_card, 1)
        columns.addLayout(col2_box, 4)

        # === COLUMN 3: Reminders, Google Calendar Sync & Subject Summary ===
        col3_card = QFrame()
        col3_card.setObjectName("card")
        c3 = QVBoxLayout(col3_card)
        c3.setContentsMargins(18, 18, 18, 18)
        c3.setSpacing(12)

        self.updates_title = QLabel(self.translator.t("upcoming_reminders"))
        self.updates_title.setObjectName("sectionTitle")
        c3.addWidget(self.updates_title)

        sync_box = QFrame()
        sync_box.setObjectName("subtlePanel")
        sb_l = QVBoxLayout(sync_box)
        sb_l.setContentsMargins(14, 12, 14, 12)
        sb_l.setSpacing(6)
        self.sync_head_lbl = QLabel("Google Calendar Sync")
        self.sync_head_lbl.setStyleSheet("font-weight: 700; color: #3B82F6;")
        self.sync_detail_lbl = QLabel("Connect in Settings to get Android phone reminders.")
        self.sync_detail_lbl.setWordWrap(True)
        self.sync_detail_lbl.setObjectName("mutedText")
        sync_settings_btn = QPushButton("Open Settings")
        sync_settings_btn.setObjectName("primaryButton")
        sync_settings_btn.clicked.connect(self.open_settings_requested.emit)
        sb_l.addWidget(self.sync_head_lbl)
        sb_l.addWidget(self.sync_detail_lbl)
        sb_l.addWidget(sync_settings_btn)
        c3.addWidget(sync_box)

        self.reminders_list = QVBoxLayout()
        self.reminders_list.setSpacing(8)
        c3.addLayout(self.reminders_list)

        subj_hdr = QLabel(self.translator.t("subject_summary"))
        subj_hdr.setObjectName("sectionTitle")
        c3.addWidget(subj_hdr)
        self.subject_summary_list = QVBoxLayout()
        self.subject_summary_list.setSpacing(6)
        c3.addLayout(self.subject_summary_list)

        c3.addStretch(1)
        columns.addWidget(col3_card, 3)

        layout.addLayout(columns, 1)
        scroll.setWidget(container)
        outer.addWidget(scroll)

    def _update_clock(self) -> None:
        now = datetime.now()
        self.date_lbl.setText(now.strftime("%A, %d %B %Y"))
        self.clock_lbl.setText(now.strftime("%H:%M:%S"))

    def _clear_layout(self, target) -> None:
        while target.count():
            item = target.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def refresh(self) -> None:
        self.welcome_lbl.setText(self.translator.t("welcome_title"))
        self.status_badge.setText(self.translator.t("welcome_status"))
        self.timer_btn.setText(self.translator.t("open_timer"))
        self.col1_title.setText(self.translator.t("today_classes"))
        self.quick_title.setText(self.translator.t("quick_study"))
        self.cal_title.setText(self.translator.t("my_calendar"))
        self.updates_title.setText(self.translator.t("upcoming_reminders"))

        # KPI badges
        exam_str = self.settings_repo.get("exam_date", "2027-08-02")
        try:
            days_left = max(0, (date.fromisoformat(exam_str) - date.today()).days)
            self.countdown_lbl.setText(f"{days_left} {self.translator.t('days_remaining')}")
        except ValueError:
            self.countdown_lbl.setText("Set exam date")

        done_c, total_c = self.tasks_repo.count_today_summary()
        self.completed_lbl.setText(f"{done_c}/{total_c} done")

        summary = self.sessions_repo.get_weekly_summary()
        hours = summary["total_seconds"] / 3600.0
        self.weekly_lbl.setText(f"{hours:.1f} h / week")

        # Quick Start Study 2x2 subject buttons
        self._clear_layout(self.quick_grid)
        for idx, subj in enumerate(self.subjects_repo.list_all()[:4]):
            btn = QPushButton(f"Start  {subj['name']}")
            btn.setObjectName("quickSubjectButton")
            sid = subj["id"]
            btn.clicked.connect(lambda _=False, s_id=sid: self.open_timer_requested.emit(s_id, True))
            self.quick_grid.addWidget(btn, idx // 2, idx % 2)

        # Today's & Upcoming Classes
        self._clear_layout(self.today_classes_list)
        classes = self.classes_repo.list_all()
        today_idx = date.today().weekday()
        ordered = sorted(
            classes,
            key=lambda c: (
                (DAYS_OF_WEEK.index(c["day_of_week"]) - today_idx) % 7 if c["day_of_week"] in DAYS_OF_WEEK else 99,
                c["start_time"],
            ),
        )
        if not ordered:
            empty = QLabel("No classes scheduled yet. Add them in Class Timetable.")
            empty.setObjectName("mutedText")
            self.today_classes_list.addWidget(empty)
        else:
            for cls in ordered[:3]:
                item_card = QFrame()
                item_card.setObjectName("softCard")
                il = QVBoxLayout(item_card)
                il.setContentsMargins(12, 10, 12, 10)
                il.setSpacing(2)
                lbl = QLabel(f"<b>{cls['class_name']}</b>")
                lbl.setTextFormat(Qt.TextFormat.RichText)
                sub = QLabel(
                    f"{cls['day_of_week']} · {cls['start_time']} - {cls['end_time']} · {cls.get('teacher_name') or cls.get('subject_name', '')}"
                )
                sub.setObjectName("mutedText")
                il.addWidget(lbl)
                il.addWidget(sub)
                self.today_classes_list.addWidget(item_card)

        # Today's tasks
        self._clear_layout(self.today_tasks_list)
        today_tasks = self.tasks_repo.list_tasks(scope="today")
        if not today_tasks:
            empty = QLabel("Click a quick task below to add one instantly.")
            empty.setObjectName("mutedText")
            self.today_tasks_list.addWidget(empty)
        else:
            for task in today_tasks[:5]:
                chk = QCheckBox(f"{task['title']} ({task.get('subject_name', 'General')})")
                chk.setChecked(bool(task["is_completed"]))
                tid = task["id"]
                chk.toggled.connect(lambda checked, t_id=tid: self._toggle_task(t_id, checked))
                self.today_tasks_list.addWidget(chk)

        # Quick task presets
        self._clear_layout(self.preset_grid)
        for idx, tpl in enumerate(self.templates_repo.list_all()[:4]):
            btn = QPushButton(f"+ {tpl['title']}")
            btn.setObjectName("presetButton")
            tpl_id = tpl["id"]
            btn.clicked.connect(lambda _=False, t_id=tpl_id: self._quick_add_preset(t_id))
            self.preset_grid.addWidget(btn, idx // 2, idx % 2)

        # Google Calendar sync summary card
        g_status = self.google_service.get_status()
        if g_status["connected"]:
            email = g_status["email"] or "Google Account"
            self.sync_head_lbl.setText("Google Calendar Connected")
            self.sync_detail_lbl.setText(
                f"{email}\nQueued updates: {g_status['pending_count']}"
            )
        else:
            self.sync_head_lbl.setText("Google Calendar Offline")
            self.sync_detail_lbl.setText(
                f"Connect in Settings for Android phone reminders.\nQueued updates: {g_status['pending_count']}"
            )

        # Upcoming reminders from calendar events
        self._clear_layout(self.reminders_list)
        upcoming = self.calendar_repo.list_upcoming(limit=3)
        if not upcoming:
            lbl = QLabel("No upcoming calendar reminders yet.")
            lbl.setObjectName("mutedText")
            self.reminders_list.addWidget(lbl)
        else:
            for ev in upcoming:
                box = QFrame()
                box.setObjectName("softCard")
                bl = QVBoxLayout(box)
                bl.setContentsMargins(10, 8, 10, 8)
                bl.setSpacing(2)
                t_lbl = QLabel(f"<b>{ev['title']}</b>")
                t_lbl.setTextFormat(Qt.TextFormat.RichText)
                m_lbl = QLabel(f"{ev['event_date']} · {ev['start_time']} · {ev['reminder_minutes']} min before")
                m_lbl.setObjectName("mutedText")
                bl.addWidget(t_lbl)
                bl.addWidget(m_lbl)
                self.reminders_list.addWidget(box)

        # Subject-wise study summary
        self._clear_layout(self.subject_summary_list)
        for subj_name, secs in sorted(summary["by_subject"].items(), key=lambda x: x[1], reverse=True):
            row = QLabel(f"<b>{subj_name}</b>: {secs / 3600.0:.1f} h")
            row.setTextFormat(Qt.TextFormat.RichText)
            self.subject_summary_list.addWidget(row)
        if not summary["by_subject"]:
            no_sess = QLabel("Start a focus timer session to track subject hours.")
            no_sess.setObjectName("mutedText")
            self.subject_summary_list.addWidget(no_sess)

    def _toggle_task(self, task_id: str, checked: bool) -> None:
        self.tasks_repo.set_completed(task_id, checked)
        self.refresh()

    def _quick_add_preset(self, template_id: str) -> None:
        self.templates_repo.add_to_today(template_id, self.tasks_repo)
        self.refresh()
