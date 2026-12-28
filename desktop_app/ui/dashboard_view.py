"""Modern SaaS Analytics Dashboard with A/L Exam Countdown, Customizable Home Widgets, 6 KPI cards, and 6 QPainter charts."""

from __future__ import annotations

import json
from datetime import date, datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from config import (
    DAYS_OF_WEEK,
    DEFAULT_EXAM_DATE,
    DEFAULT_HOME_WIDGETS,
    HOME_WIDGET_CATALOG,
    get_palette,
    get_subject_visual,
)
from database.repositories import (
    AnalyticsRepository,
    CalendarEventRepository,
    ClassRepository,
    DailyPracticeRepository,
    PaperRepository,
    QuestionRepository,
    SettingsRepository,
    StudySessionRepository,
    SubjectRepository,
    TaskRepository,
    TaskTemplateRepository,
)
from i18n.translations import Translator
from services.gamification_service import GamificationService
from services.google_calendar_service import GoogleCalendarService
from ui.charts import (
    AnimatedProgressBar,
    BarChartWidget,
    CircularProgressWidget,
    DonutChartWidget,
    LineChartWidget,
)


def parse_home_widget_ids(raw: str | None) -> list[str]:
    """Parse persisted widget order safely, keeping only known IDs."""
    valid = {w["id"] for w in HOME_WIDGET_CATALOG}
    if not raw:
        return list(DEFAULT_HOME_WIDGETS)
    try:
        loaded = json.loads(raw)
        if isinstance(loaded, list):
            seen: set[str] = set()
            result: list[str] = []
            for item in loaded:
                wid = str(item)
                if wid in valid and wid not in seen:
                    seen.add(wid)
                    result.append(wid)
            return result
    except Exception:
        pass
    return list(DEFAULT_HOME_WIDGETS)


class HomeWidgetDialog(QDialog):
    """Modal allowing users to add, hide, or reorder Dashboard widgets on their Home window."""

    def __init__(self, active_ids: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add & Customize Home Widgets")
        self.setMinimumSize(460, 400)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        hint = QLabel(
            "Check the widgets you want on your Home screen and use Move Up / Move Down to arrange them."
        )
        hint.setWordWrap(True)
        hint.setObjectName("mutedText")
        layout.addWidget(hint)

        self.list_widget = QListWidget()
        by_id = {w["id"]: w for w in HOME_WIDGET_CATALOG}
        ordered_all = list(active_ids) + [w["id"] for w in HOME_WIDGET_CATALOG if w["id"] not in active_ids]
        active_set = set(active_ids)
        for wid in ordered_all:
            meta = by_id.get(wid)
            if not meta:
                continue
            item = QListWidgetItem(f"{meta['title']}  —  {meta['desc']}")
            item.setData(Qt.ItemDataRole.UserRole, wid)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
            item.setCheckState(Qt.CheckState.Checked if wid in active_set else Qt.CheckState.Unchecked)
            self.list_widget.addItem(item)
        layout.addWidget(self.list_widget, 1)

        ctrl_row = QHBoxLayout()
        up_btn = QPushButton("Move Up")
        up_btn.setObjectName("secondaryButton")
        up_btn.clicked.connect(lambda: self._move(-1))
        down_btn = QPushButton("Move Down")
        down_btn.setObjectName("secondaryButton")
        down_btn.clicked.connect(lambda: self._move(1))
        reset_btn = QPushButton("Reset Default")
        reset_btn.setObjectName("secondaryButton")
        reset_btn.clicked.connect(self._reset_default)
        ctrl_row.addWidget(up_btn)
        ctrl_row.addWidget(down_btn)
        ctrl_row.addStretch(1)
        ctrl_row.addWidget(reset_btn)
        layout.addLayout(ctrl_row)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _move(self, delta: int) -> None:
        row = self.list_widget.currentRow()
        if row < 0:
            return
        new_row = row + delta
        if not (0 <= new_row < self.list_widget.count()):
            return
        item = self.list_widget.takeItem(row)
        self.list_widget.insertItem(new_row, item)
        self.list_widget.setCurrentRow(new_row)

    def _reset_default(self) -> None:
        self.list_widget.clear()
        for meta in HOME_WIDGET_CATALOG:
            item = QListWidgetItem(f"{meta['title']}  —  {meta['desc']}")
            item.setData(Qt.ItemDataRole.UserRole, meta["id"])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
            item.setCheckState(Qt.CheckState.Checked)
            self.list_widget.addItem(item)

    def selected_widget_ids(self) -> list[str]:
        selected: list[str] = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                selected.append(str(item.data(Qt.ItemDataRole.UserRole)))
        return selected


class DashboardView(QWidget):
    open_timer_requested = Signal(str, bool)  # subject_id, auto_start
    open_calendar_requested = Signal()
    open_settings_requested = Signal()
    open_papers_requested = Signal()
    open_daily_questions_requested = Signal()
    open_tasks_requested = Signal()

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
        papers_repo: PaperRepository | None = None,
        questions_repo: QuestionRepository | None = None,
        daily_repo: DailyPracticeRepository | None = None,
        analytics_repo: AnalyticsRepository | None = None,
        gamification: GamificationService | None = None,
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
        self.papers_repo = papers_repo or PaperRepository(subjects_repo.db)
        self.questions_repo = questions_repo or QuestionRepository(subjects_repo.db)
        self.daily_repo = daily_repo or DailyPracticeRepository(subjects_repo.db)
        self.analytics_repo = analytics_repo or AnalyticsRepository(subjects_repo.db)
        self.gamification = gamification or GamificationService(subjects_repo.db)

        self._theme = "light"
        self._time_mode = "daily"  # daily | weekly | monthly
        self._last_metrics: dict = {}
        self._stat_cards: dict[str, tuple[QLabel, QLabel, QLabel]] = {}
        self._stat_card_frames: list[QWidget] = []
        self._qa_subject_cards: list[QWidget] = []
        self._badge_cards: list[QWidget] = []
        self._widget_frames: dict[str, QWidget] = {}
        self._countdown_units: dict[str, QLabel] = {}
        self._exam_date_str = DEFAULT_EXAM_DATE
        self._layout_mode = ""  # "wide" | "compact" | "narrow"
        self._build_ui()

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start()
        self._update_clock()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        for widget in (
            self.daily_ring,
            self.chart_weekly,
            self.chart_monthly,
            self.chart_donut,
            self.chart_yearly,
            self.chart_study_time,
            self.weekly_goal_bar,
        ):
            widget.set_theme(theme)
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        container.setMinimumWidth(0)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 12, 16, 18)
        layout.setSpacing(12)

        # === TOP HEADER: Welcome + Date + Live Clock + Customize Home + Quick Actions ===
        self.header_grid = QGridLayout()
        self.header_grid.setContentsMargins(0, 0, 0, 0)
        self.header_grid.setSpacing(8)

        self.title_col_widget = QWidget()
        title_col = QVBoxLayout(self.title_col_widget)
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(4)
        self.welcome_lbl = QLabel(self.translator.t("welcome_title"))
        self.welcome_lbl.setObjectName("welcomeTitle")
        self.welcome_lbl.setWordWrap(True)
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.status_badge = QLabel(self.translator.t("welcome_status"))
        self.status_badge.setObjectName("statusBadge")
        self.countdown_lbl = QLabel("0 days")
        self.countdown_lbl.setObjectName("statusBadge")
        self.date_lbl = QLabel()
        self.date_lbl.setObjectName("mutedText")
        status_row.addWidget(self.status_badge)
        status_row.addWidget(self.countdown_lbl)
        status_row.addWidget(self.date_lbl, 1)
        title_col.addWidget(self.welcome_lbl)
        title_col.addLayout(status_row)

        self.header_actions_widget = QWidget()
        h_acts = QHBoxLayout(self.header_actions_widget)
        h_acts.setContentsMargins(0, 0, 0, 0)
        h_acts.setSpacing(8)
        self.clock_lbl = QLabel("00:00:00")
        self.clock_lbl.setObjectName("clockLabel")
        h_acts.addWidget(self.clock_lbl)

        self.customize_btn = QPushButton(self.translator.t("add_widgets"))
        self.customize_btn.setObjectName("secondaryButton")
        self.customize_btn.clicked.connect(self._open_customize_widgets)
        papers_btn = QPushButton("Papers")
        papers_btn.setObjectName("secondaryButton")
        papers_btn.clicked.connect(self.open_papers_requested.emit)
        self.timer_btn = QPushButton(self.translator.t("open_timer"))
        self.timer_btn.setObjectName("primaryButton")
        self.timer_btn.clicked.connect(lambda: self.open_timer_requested.emit("", False))
        h_acts.addWidget(self.customize_btn)
        h_acts.addWidget(papers_btn)
        h_acts.addWidget(self.timer_btn)
        h_acts.addStretch(1)

        self.header_grid.addWidget(self.title_col_widget, 0, 0)
        self.header_grid.addWidget(self.header_actions_widget, 0, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.header_grid.setColumnStretch(0, 1)
        layout.addLayout(self.header_grid)

        # === HOST LAYOUT FOR USER-CUSTOMIZABLE HOME WIDGETS ===
        self._widgets_host = QVBoxLayout()
        self._widgets_host.setSpacing(12)
        layout.addLayout(self._widgets_host)
        layout.addStretch(1)

        # 1. WIDGET: Live A/L Exam Countdown
        countdown_card = QFrame()
        countdown_card.setObjectName("card")
        self.cd_grid = QGridLayout(countdown_card)
        self.cd_grid.setContentsMargins(16, 14, 16, 14)
        self.cd_grid.setSpacing(12)

        self.cd_info_widget = QWidget()
        cd_info = QVBoxLayout(self.cd_info_widget)
        cd_info.setContentsMargins(0, 0, 0, 0)
        cd_info.setSpacing(4)
        self.cd_title_lbl = QLabel(self.translator.t("exam_countdown"))
        self.cd_title_lbl.setObjectName("sectionTitle")
        self.cd_target_lbl = QLabel("Target Date: —")
        self.cd_target_lbl.setObjectName("mutedText")
        self.cd_target_lbl.setWordWrap(True)
        cd_info.addWidget(self.cd_title_lbl)
        cd_info.addWidget(self.cd_target_lbl)

        self.cd_units_widget = QWidget()
        cd_units_row = QHBoxLayout(self.cd_units_widget)
        cd_units_row.setContentsMargins(0, 0, 0, 0)
        cd_units_row.setSpacing(8)
        for key, label in (("days", "DAYS"), ("hours", "HOURS"), ("mins", "MINS"), ("secs", "SECS")):
            box = QFrame()
            box.setObjectName("subtlePanel")
            box.setMinimumWidth(64)
            bl = QVBoxLayout(box)
            bl.setContentsMargins(10, 6, 10, 6)
            bl.setSpacing(1)
            val_lbl = QLabel("00")
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            val_lbl.setObjectName("metricValue")
            cap_lbl = QLabel(label)
            cap_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cap_lbl.setObjectName("mutedText")
            bl.addWidget(val_lbl)
            bl.addWidget(cap_lbl)
            cd_units_row.addWidget(box)
            self._countdown_units[key] = val_lbl

        cd_edit_btn = QPushButton("Set Exam Date")
        cd_edit_btn.setObjectName("presetButton")
        cd_edit_btn.clicked.connect(self.open_settings_requested.emit)
        cd_units_row.addWidget(cd_edit_btn)
        cd_units_row.addStretch(1)

        self.cd_grid.addWidget(self.cd_info_widget, 0, 0)
        self.cd_grid.addWidget(self.cd_units_widget, 0, 1)
        self.cd_grid.setColumnStretch(0, 1)
        self._widget_frames["exam_countdown"] = countdown_card

        # 2. WIDGET: 6 KPI Stat Cards + Inline Question & Syllabus Analysis
        kpi_wrap = QWidget()
        self.kpi_grid = QGridLayout(kpi_wrap)
        self.kpi_grid.setContentsMargins(0, 0, 0, 0)
        self.kpi_grid.setSpacing(10)
        stat_defs = [
            ("total_q", "Total Questions", "#2563EB", "Physics 918 · ICT 864 · Pure 170 · Applied 170"),
            ("completed_q", "Questions Completed", "#22C55E", "All-time progress"),
            ("today_prog", "Practiced Today", "#8B5CF6", "Completed vs daily target"),
            ("streak", "Current Study Streak", "#F59E0B", "Consecutive study days"),
            ("study_hours", "Total Study Hours", "#14B8A6", "Completed focus sessions"),
            ("papers_done", "Papers Completed", "#2563EB", "Full & teacher papers"),
        ]
        for key, title, accent, desc in stat_defs:
            card = QFrame()
            card.setObjectName("statCard")
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(4)
            top = QHBoxLayout()
            t_lbl = QLabel(title)
            t_lbl.setObjectName("statTitle")
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {accent}; font-size: 13px;")
            top.addWidget(t_lbl, 1)
            top.addWidget(dot)
            v_lbl = QLabel("0")
            v_lbl.setObjectName("statValue")
            d_lbl = QLabel(desc)
            d_lbl.setObjectName("mutedText")
            d_lbl.setWordWrap(True)
            cl.addLayout(top)
            cl.addWidget(v_lbl)
            cl.addWidget(d_lbl)
            self._stat_cards[key] = (v_lbl, d_lbl, dot)
            self._stat_card_frames.append(card)

        # Inline Question & Syllabus Analysis Panel directly under the top 3 Question KPI cards
        self.qa_card = QFrame()
        self.qa_card.setObjectName("card")
        qa_l = QVBoxLayout(self.qa_card)
        qa_l.setContentsMargins(14, 12, 14, 12)
        qa_l.setSpacing(10)
        qa_hdr = QHBoxLayout()
        qa_hdr.setSpacing(8)
        qa_title = QLabel("Question & Syllabus Analysis")
        qa_title.setObjectName("sectionTitle")
        self.qa_summary_lbl = QLabel("0 / 2,122 completed · 2,122 remaining")
        self.qa_summary_lbl.setObjectName("mutedText")
        self.qa_summary_lbl.setWordWrap(True)
        qa_btn = QPushButton("Daily Questions")
        qa_btn.setObjectName("presetButton")
        qa_btn.clicked.connect(self.open_daily_questions_requested.emit)
        qa_hdr.addWidget(qa_title)
        qa_hdr.addWidget(self.qa_summary_lbl, 1)
        qa_hdr.addWidget(qa_btn)
        qa_l.addLayout(qa_hdr)

        self.qa_subjects_grid = QGridLayout()
        self.qa_subjects_grid.setSpacing(10)
        qa_l.addLayout(self.qa_subjects_grid)

        self._widget_frames["kpi_cards"] = kpi_wrap

        # 3. WIDGET: Progress Ring + Weekly Activity + Subject Donut (responsive QGridLayout)
        row2_wrap = QWidget()
        self.row2_grid = QGridLayout(row2_wrap)
        self.row2_grid.setContentsMargins(0, 0, 0, 0)
        self.row2_grid.setSpacing(12)

        self.ring_card = QFrame()
        self.ring_card.setObjectName("card")
        rl = QVBoxLayout(self.ring_card)
        rl.setContentsMargins(16, 14, 16, 14)
        rl.setSpacing(8)
        r_hdr = QHBoxLayout()
        r_title = QLabel("Daily Question Goal")
        r_title.setObjectName("sectionTitle")
        r_btn = QPushButton("Open")
        r_btn.setObjectName("presetButton")
        r_btn.clicked.connect(self.open_daily_questions_requested.emit)
        r_hdr.addWidget(r_title, 1)
        r_hdr.addWidget(r_btn)
        rl.addLayout(r_hdr)

        self.daily_ring = CircularProgressWidget(size=150)
        rl.addWidget(self.daily_ring, 0, Qt.AlignmentFlag.AlignCenter)
        self.daily_ring_meta = QLabel("0 completed · 15 remaining")
        self.daily_ring_meta.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.daily_ring_meta.setObjectName("mutedText")
        rl.addWidget(self.daily_ring_meta)

        self.wk_card = QFrame()
        self.wk_card.setObjectName("card")
        wl = QVBoxLayout(self.wk_card)
        wl.setContentsMargins(16, 14, 16, 14)
        wl.setSpacing(8)
        w_title = QLabel("Weekly Study Activity (Mon–Sun)")
        w_title.setObjectName("sectionTitle")
        wl.addWidget(w_title)
        self.chart_weekly = BarChartWidget(unit="questions", default_color="#2563EB")
        wl.addWidget(self.chart_weekly, 1)

        self.dn_card = QFrame()
        self.dn_card.setObjectName("card")
        dl = QVBoxLayout(self.dn_card)
        dl.setContentsMargins(16, 14, 16, 14)
        dl.setSpacing(8)
        d_title = QLabel("Subject-wise Performance")
        d_title.setObjectName("sectionTitle")
        dl.addWidget(d_title)
        self.chart_donut = DonutChartWidget()
        dl.addWidget(self.chart_donut, 1)
        self._widget_frames["charts_overview"] = row2_wrap

        # 4. WIDGET: Monthly Progress Line + Study Time Analytics (responsive QGridLayout)
        row3_wrap = QWidget()
        self.row3_grid = QGridLayout(row3_wrap)
        self.row3_grid.setContentsMargins(0, 0, 0, 0)
        self.row3_grid.setSpacing(12)

        self.mo_card = QFrame()
        self.mo_card.setObjectName("card")
        ml = QVBoxLayout(self.mo_card)
        ml.setContentsMargins(16, 14, 16, 14)
        ml.setSpacing(8)
        m_title = QLabel("Monthly Question Progress (30 Days)")
        m_title.setObjectName("sectionTitle")
        ml.addWidget(m_title)
        self.chart_monthly = LineChartWidget(color="#8B5CF6", unit="questions")
        ml.addWidget(self.chart_monthly, 1)

        self.tm_card = QFrame()
        self.tm_card.setObjectName("card")
        tl = QVBoxLayout(self.tm_card)
        tl.setContentsMargins(16, 14, 16, 14)
        tl.setSpacing(8)
        tm_hdr = QHBoxLayout()
        tm_title = QLabel("Study Time Analytics (Hours)")
        tm_title.setObjectName("sectionTitle")
        tm_hdr.addWidget(tm_title, 1)
        self._time_btns: dict[str, QPushButton] = {}
        for mode, label in (("daily", "Daily"), ("weekly", "Weekly"), ("monthly", "Monthly")):
            btn = QPushButton(label)
            btn.setObjectName("viewPill")
            btn.setProperty("active", "true" if mode == self._time_mode else "false")
            btn.clicked.connect(lambda _=False, m=mode: self._set_time_mode(m))
            tm_hdr.addWidget(btn)
            self._time_btns[mode] = btn
        tl.addLayout(tm_hdr)
        self.chart_study_time = BarChartWidget(unit="h", default_color="#14B8A6")
        tl.addWidget(self.chart_study_time, 1)
        self._widget_frames["monthly_and_time"] = row3_wrap

        # 5. WIDGET: Year-wise Past Paper Progress (2010–2026)
        yr_card = QFrame()
        yr_card.setObjectName("card")
        yl = QVBoxLayout(yr_card)
        yl.setContentsMargins(16, 14, 16, 14)
        yl.setSpacing(8)
        y_title = QLabel("Year-wise Past Paper Progress (2010–2026)")
        y_title.setObjectName("sectionTitle")
        yl.addWidget(y_title)
        self.chart_yearly = BarChartWidget(unit="questions", default_color="#F59E0B")
        yl.addWidget(self.chart_yearly)
        self._widget_frames["yearly_progress"] = yr_card

        # 6. WIDGET: Gamification & Achievements Panel
        gam_card = QFrame()
        gam_card.setObjectName("card")
        gl = QVBoxLayout(gam_card)
        gl.setContentsMargins(16, 14, 16, 14)
        gl.setSpacing(10)

        g_hdr = QHBoxLayout()
        g_title = QLabel(self.translator.t("achievements_title"))
        g_title.setObjectName("sectionTitle")
        self.gam_summary_lbl = QLabel("Streak: 0d · Best: 0d · Personal Best: 0/day")
        self.gam_summary_lbl.setObjectName("statusBadge")
        g_hdr.addWidget(g_title, 1)
        g_hdr.addWidget(self.gam_summary_lbl)
        gl.addLayout(g_hdr)

        wg_row = QHBoxLayout()
        self.weekly_goal_lbl = QLabel("Weekly Goal: 0 / 90 questions")
        self.weekly_goal_lbl.setObjectName("mutedText")
        wg_row.addWidget(self.weekly_goal_lbl)
        self.weekly_goal_bar = AnimatedProgressBar(height=10)
        wg_row.addWidget(self.weekly_goal_bar, 1)
        gl.addLayout(wg_row)

        self.badges_grid = QGridLayout()
        self.badges_grid.setSpacing(10)
        gl.addLayout(self.badges_grid)
        self._widget_frames["achievements"] = gam_card

        # 7. WIDGET: Productivity Section (Classes, Interactive Today's Tasks, Quick Start, Mini Calendar, Google Sync)
        cols_wrap = QWidget()
        self.prod_grid = QGridLayout(cols_wrap)
        self.prod_grid.setContentsMargins(0, 0, 0, 0)
        self.prod_grid.setSpacing(12)

        self.col1_card = QFrame()
        self.col1_card.setObjectName("card")
        c1 = QVBoxLayout(self.col1_card)
        c1.setContentsMargins(16, 14, 16, 14)
        c1.setSpacing(10)
        self.col1_title = QLabel(self.translator.t("today_classes"))
        self.col1_title.setObjectName("sectionTitle")
        c1.addWidget(self.col1_title)
        self.today_classes_list = QVBoxLayout()
        self.today_classes_list.setSpacing(8)
        c1.addLayout(self.today_classes_list)

        # Interactive Today's Tasks directly tickable from Dashboard
        t_hdr_row = QHBoxLayout()
        t_hdr_row.setSpacing(6)
        tasks_hdr = QLabel(self.translator.t("today_tasks"))
        tasks_hdr.setObjectName("sectionTitle")
        self.tasks_done_badge = QLabel("0/0 done")
        self.tasks_done_badge.setObjectName("statusBadge")
        all_tasks_btn = QPushButton("All Tasks")
        all_tasks_btn.setObjectName("presetButton")
        all_tasks_btn.clicked.connect(self.open_tasks_requested.emit)
        t_hdr_row.addWidget(tasks_hdr)
        t_hdr_row.addWidget(self.tasks_done_badge)
        t_hdr_row.addStretch(1)
        t_hdr_row.addWidget(all_tasks_btn)
        c1.addLayout(t_hdr_row)

        quick_add_row = QHBoxLayout()
        quick_add_row.setSpacing(6)
        self.quick_task_input = QLineEdit()
        self.quick_task_input.setPlaceholderText("Add a task for today...")
        self.quick_task_input.returnPressed.connect(self._add_quick_task)
        self.quick_task_subject = QComboBox()
        self.quick_task_subject.setMaximumWidth(118)
        quick_add_btn = QPushButton("+ Add")
        quick_add_btn.setObjectName("primaryButton")
        quick_add_btn.clicked.connect(self._add_quick_task)
        quick_add_row.addWidget(self.quick_task_input, 1)
        quick_add_row.addWidget(self.quick_task_subject)
        quick_add_row.addWidget(quick_add_btn)
        c1.addLayout(quick_add_row)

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

        self.col2_widget = QWidget()
        col2_box = QVBoxLayout(self.col2_widget)
        col2_box.setContentsMargins(0, 0, 0, 0)
        col2_box.setSpacing(12)
        quick_card = QFrame()
        quick_card.setObjectName("card")
        qc = QVBoxLayout(quick_card)
        qc.setContentsMargins(16, 14, 16, 14)
        qc.setSpacing(10)
        self.quick_title = QLabel(self.translator.t("quick_study"))
        self.quick_title.setObjectName("sectionTitle")
        qc.addWidget(self.quick_title)
        self.quick_grid = QGridLayout()
        self.quick_grid.setSpacing(8)
        qc.addLayout(self.quick_grid)
        col2_box.addWidget(quick_card)

        cal_card = QFrame()
        cal_card.setObjectName("card")
        cal_l = QVBoxLayout(cal_card)
        cal_l.setContentsMargins(14, 12, 14, 12)
        cal_hdr = QHBoxLayout()
        self.cal_title = QLabel(self.translator.t("my_calendar"))
        self.cal_title.setObjectName("sectionTitle")
        open_cal_btn = QPushButton("Full Calendar")
        open_cal_btn.setObjectName("presetButton")
        open_cal_btn.clicked.connect(self.open_calendar_requested.emit)
        cal_hdr.addWidget(self.cal_title, 1)
        cal_hdr.addWidget(open_cal_btn)
        cal_l.addLayout(cal_hdr)
        self.mini_cal = QCalendarWidget()
        self.mini_cal.setGridVisible(False)
        self.mini_cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.mini_cal.setMinimumWidth(0)
        self.mini_cal.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.mini_cal.setMaximumHeight(210)
        cal_l.addWidget(self.mini_cal)
        col2_box.addWidget(cal_card, 1)

        self.col3_card = QFrame()
        self.col3_card.setObjectName("card")
        c3 = QVBoxLayout(self.col3_card)
        c3.setContentsMargins(16, 14, 16, 14)
        c3.setSpacing(10)
        self.updates_title = QLabel(self.translator.t("upcoming_reminders"))
        self.updates_title.setObjectName("sectionTitle")
        c3.addWidget(self.updates_title)

        sync_box = QFrame()
        sync_box.setObjectName("subtlePanel")
        sb_l = QVBoxLayout(sync_box)
        sb_l.setContentsMargins(12, 10, 12, 10)
        sb_l.setSpacing(6)
        self.sync_head_lbl = QLabel("Google Calendar Sync")
        self.sync_head_lbl.setStyleSheet("font-weight: 700; color: #2563EB;")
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
        c3.addStretch(1)
        self._widget_frames["productivity"] = cols_wrap

        self._apply_widget_layout()
        self._relayout(force=True)

        self.scroll.setWidget(container)
        outer.addWidget(self.scroll)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._relayout()

    def _relayout(self, force: bool = False) -> None:
        w = self.width() or 1100
        mode = "narrow" if w < 720 else ("compact" if w < 1020 else "wide")
        if mode == self._layout_mode and not force:
            return
        self._layout_mode = mode

        # 1. Header
        while self.header_grid.count():
            self.header_grid.takeAt(0)
        if mode == "wide":
            self.header_grid.addWidget(self.title_col_widget, 0, 0)
            self.header_grid.addWidget(self.header_actions_widget, 0, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.header_grid.setColumnStretch(0, 1)
            self.header_grid.setColumnStretch(1, 0)
        else:
            self.header_grid.addWidget(self.title_col_widget, 0, 0)
            self.header_grid.addWidget(self.header_actions_widget, 1, 0, Qt.AlignmentFlag.AlignLeft)
            self.header_grid.setColumnStretch(0, 1)

        # 2. Countdown card
        while self.cd_grid.count():
            self.cd_grid.takeAt(0)
        if mode == "wide":
            self.cd_grid.addWidget(self.cd_info_widget, 0, 0)
            self.cd_grid.addWidget(self.cd_units_widget, 0, 1)
            self.cd_grid.setColumnStretch(0, 1)
            self.cd_grid.setColumnStretch(1, 0)
        else:
            self.cd_grid.addWidget(self.cd_info_widget, 0, 0)
            self.cd_grid.addWidget(self.cd_units_widget, 1, 0)
            self.cd_grid.setColumnStretch(0, 1)

        # 3. KPI cards + Question Analysis
        while self.kpi_grid.count():
            self.kpi_grid.takeAt(0)
        cols = 3 if mode == "wide" else (2 if mode == "compact" else 1)
        for idx, card in enumerate(self._stat_card_frames[:3]):
            self.kpi_grid.addWidget(card, idx // cols, idx % cols)
        qa_row = ((2 // cols) + 1)
        self.kpi_grid.addWidget(self.qa_card, qa_row, 0, 1, cols)
        bot_start = qa_row + 1
        for idx, card in enumerate(self._stat_card_frames[3:]):
            self.kpi_grid.addWidget(card, bot_start + (idx // cols), idx % cols)
        for c in range(3):
            self.kpi_grid.setColumnStretch(c, 1 if c < cols else 0)

        self._reflow_qa_subjects()

        # 4. Charts overview (Daily ring + Weekly bar + Subject donut)
        while self.row2_grid.count():
            self.row2_grid.takeAt(0)
        if mode == "wide":
            self.row2_grid.addWidget(self.ring_card, 0, 0)
            self.row2_grid.addWidget(self.wk_card, 0, 1)
            self.row2_grid.addWidget(self.dn_card, 0, 2)
            self.row2_grid.setColumnStretch(0, 3)
            self.row2_grid.setColumnStretch(1, 4)
            self.row2_grid.setColumnStretch(2, 4)
        elif mode == "compact":
            self.row2_grid.addWidget(self.ring_card, 0, 0)
            self.row2_grid.addWidget(self.wk_card, 0, 1)
            self.row2_grid.addWidget(self.dn_card, 1, 0, 1, 2)
            self.row2_grid.setColumnStretch(0, 1)
            self.row2_grid.setColumnStretch(1, 1)
            self.row2_grid.setColumnStretch(2, 0)
        else:
            self.row2_grid.addWidget(self.ring_card, 0, 0)
            self.row2_grid.addWidget(self.wk_card, 1, 0)
            self.row2_grid.addWidget(self.dn_card, 2, 0)
            self.row2_grid.setColumnStretch(0, 1)
            self.row2_grid.setColumnStretch(1, 0)
            self.row2_grid.setColumnStretch(2, 0)

        # 5. Monthly & Study Time
        while self.row3_grid.count():
            self.row3_grid.takeAt(0)
        if mode == "wide":
            self.row3_grid.addWidget(self.mo_card, 0, 0)
            self.row3_grid.addWidget(self.tm_card, 0, 1)
            self.row3_grid.setColumnStretch(0, 1)
            self.row3_grid.setColumnStretch(1, 1)
        else:
            self.row3_grid.addWidget(self.mo_card, 0, 0)
            self.row3_grid.addWidget(self.tm_card, 1, 0)
            self.row3_grid.setColumnStretch(0, 1)
            self.row3_grid.setColumnStretch(1, 0)

        # 6. Badges
        self._reflow_badges()

        # 7. Productivity columns
        while self.prod_grid.count():
            self.prod_grid.takeAt(0)
        if mode == "wide":
            self.prod_grid.addWidget(self.col1_card, 0, 0)
            self.prod_grid.addWidget(self.col2_widget, 0, 1)
            self.prod_grid.addWidget(self.col3_card, 0, 2)
            self.prod_grid.setColumnStretch(0, 4)
            self.prod_grid.setColumnStretch(1, 4)
            self.prod_grid.setColumnStretch(2, 3)
        elif mode == "compact":
            self.prod_grid.addWidget(self.col1_card, 0, 0)
            self.prod_grid.addWidget(self.col2_widget, 0, 1)
            self.prod_grid.addWidget(self.col3_card, 1, 0, 1, 2)
            self.prod_grid.setColumnStretch(0, 1)
            self.prod_grid.setColumnStretch(1, 1)
            self.prod_grid.setColumnStretch(2, 0)
        else:
            self.prod_grid.addWidget(self.col1_card, 0, 0)
            self.prod_grid.addWidget(self.col2_widget, 1, 0)
            self.prod_grid.addWidget(self.col3_card, 2, 0)
            self.prod_grid.setColumnStretch(0, 1)
            self.prod_grid.setColumnStretch(1, 0)
            self.prod_grid.setColumnStretch(2, 0)

    def _reflow_qa_subjects(self) -> None:
        while self.qa_subjects_grid.count():
            self.qa_subjects_grid.takeAt(0)
        cols = 4 if self._layout_mode == "wide" else (2 if self._layout_mode == "compact" else 1)
        for idx, card in enumerate(self._qa_subject_cards):
            self.qa_subjects_grid.addWidget(card, idx // cols, idx % cols)
        for c in range(4):
            self.qa_subjects_grid.setColumnStretch(c, 1 if c < cols else 0)

    def _reflow_badges(self) -> None:
        while self.badges_grid.count():
            self.badges_grid.takeAt(0)
        cols = 4 if self._layout_mode == "wide" else (2 if self._layout_mode == "compact" else 1)
        for idx, card in enumerate(self._badge_cards):
            self.badges_grid.addWidget(card, idx // cols, idx % cols)
        for c in range(4):
            self.badges_grid.setColumnStretch(c, 1 if c < cols else 0)

    def _active_widget_ids(self) -> list[str]:
        return parse_home_widget_ids(self.settings_repo.get("home_widgets", ""))

    def _apply_widget_layout(self) -> None:
        while self._widgets_host.count():
            self._widgets_host.takeAt(0)
        active = self._active_widget_ids()
        active_set = set(active)
        for wid, frame in self._widget_frames.items():
            frame.setVisible(wid in active_set)
        for wid in active:
            frame = self._widget_frames.get(wid)
            if frame is not None:
                self._widgets_host.addWidget(frame)

    def _open_customize_widgets(self) -> None:
        dlg = HomeWidgetDialog(self._active_widget_ids(), parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            selected = dlg.selected_widget_ids()
            self.settings_repo.set("home_widgets", json.dumps(selected))
            self._apply_widget_layout()

    def _set_time_mode(self, mode: str) -> None:
        self._time_mode = mode
        for m, btn in self._time_btns.items():
            btn.setProperty("active", "true" if m == mode else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._render_study_time_chart()

    def _render_study_time_chart(self) -> None:
        if not self._last_metrics:
            return
        key = f"study_time_{self._time_mode}"
        items = [
            {
                "label": str(i["label"]),
                "value": float(i["hours"]),
                "tooltip": f"{i['label']}: {i['hours']:.2f} h",
                "color": "#14B8A6",
            }
            for i in self._last_metrics.get(key, [])
        ]
        self.chart_study_time.set_data(items, unit="h", color="#14B8A6")

    def _update_clock(self) -> None:
        now = datetime.now()
        self.date_lbl.setText(now.strftime("%A, %d %B %Y"))
        self.clock_lbl.setText(now.strftime("%H:%M:%S"))
        try:
            exam_dt = datetime.fromisoformat(f"{self._exam_date_str}T08:30:00")
            diff_sec = max(0, int((exam_dt - now).total_seconds()))
            days, rem = divmod(diff_sec, 86400)
            hours, rem = divmod(rem, 3600)
            mins, secs = divmod(rem, 60)
            self._countdown_units["days"].setText(str(days))
            self._countdown_units["hours"].setText(f"{hours:02d}")
            self._countdown_units["mins"].setText(f"{mins:02d}")
            self._countdown_units["secs"].setText(f"{secs:02d}")
        except ValueError:
            for lbl in self._countdown_units.values():
                lbl.setText("--")

    def _clear_layout(self, target) -> None:
        while target.count():
            item = target.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def refresh(self) -> None:
        self._apply_widget_layout()
        self.welcome_lbl.setText(self.translator.t("welcome_title"))
        self.status_badge.setText(self.translator.t("welcome_status"))
        self.customize_btn.setText(self.translator.t("add_widgets"))
        self.cd_title_lbl.setText(self.translator.t("exam_countdown"))
        self.timer_btn.setText(self.translator.t("open_timer"))
        self.col1_title.setText(self.translator.t("today_classes"))
        self.quick_title.setText(self.translator.t("quick_study"))
        self.cal_title.setText(self.translator.t("my_calendar"))
        self.updates_title.setText(self.translator.t("upcoming_reminders"))

        exam_str = self.settings_repo.get("exam_date", DEFAULT_EXAM_DATE)
        self._exam_date_str = exam_str
        try:
            exam_d = date.fromisoformat(exam_str)
            days_left = max(0, (exam_d - date.today()).days)
            self.countdown_lbl.setText(f"{days_left} {self.translator.t('days_remaining')}")
            self.cd_target_lbl.setText(f"Target Examination Date: {exam_d.strftime('%A, %d %B %Y')}")
        except ValueError:
            self.countdown_lbl.setText("Set exam date")
            self.cd_target_lbl.setText("Set your A/L exam date in Settings")
        self._update_clock()

        # Refresh subject dropdown for inline quick task creation
        prev_subj = self.quick_task_subject.currentData()
        self.quick_task_subject.blockSignals(True)
        self.quick_task_subject.clear()
        self.quick_task_subject.addItem("General", "")
        subjects_all = self.subjects_repo.list_all()
        for s in subjects_all:
            vis = get_subject_visual(s["id"], s["name"], self._theme)
            self.quick_task_subject.addItem(vis["short"], s["id"])
        if prev_subj:
            idx = self.quick_task_subject.findData(prev_subj)
            if idx >= 0:
                self.quick_task_subject.setCurrentIndex(idx)
        self.quick_task_subject.blockSignals(False)

        # Real SQLite metrics + Gamification
        metrics = self.analytics_repo.get_dashboard_metrics()
        self._last_metrics = metrics
        gam = self.gamification.evaluate(metrics)

        total_q = int(metrics["total_questions"])
        done_q = int(metrics["completed_questions"])
        t_done = int(metrics["today_completed"])
        t_target = int(metrics["today_target"])
        t_rem = max(0, t_target - t_done)

        self._stat_cards["total_q"][0].setText(f"{total_q:,}")
        self._stat_cards["completed_q"][0].setText(f"{done_q:,}")
        pct_all = int(round((done_q * 100.0) / max(1, total_q))) if total_q else 0
        rem_all = max(0, total_q - done_q)
        self._stat_cards["completed_q"][1].setText(f"{pct_all}% complete · {rem_all:,} remaining")
        self._stat_cards["today_prog"][0].setText(f"{t_done}/{t_target}")
        self._stat_cards["today_prog"][1].setText(f"{t_rem} remaining today")
        self._stat_cards["streak"][0].setText(f"{gam['current_streak']} d")
        self._stat_cards["streak"][1].setText(f"Best streak: {gam['best_streak']} days")
        self._stat_cards["study_hours"][0].setText(f"{metrics['total_study_hours']:.1f} h")
        self._stat_cards["papers_done"][0].setText(f"{metrics['papers_completed']}/{metrics['papers_total']}")

        # Inline Question & Syllabus Analysis breakdown (4 subjects)
        qa = metrics.get("question_analysis", {})
        self.qa_summary_lbl.setText(
            f"{qa.get('completed', done_q):,} / {qa.get('total_questions', total_q):,} done · "
            f"{qa.get('remaining', rem_all):,} remaining ({qa.get('pct', pct_all)}%)"
        )
        self._clear_layout(self.qa_subjects_grid)
        self._qa_subject_cards = []
        pal_qa = get_palette(self._theme)
        for subj in qa.get("by_subject", []):
            vis = get_subject_visual(subj["id"], subj.get("name", ""), self._theme)
            scard = QFrame()
            scard.setObjectName("subtlePanel")
            sl = QVBoxLayout(scard)
            sl.setContentsMargins(12, 10, 12, 10)
            sl.setSpacing(6)

            s_top = QHBoxLayout()
            s_top.setSpacing(6)
            dot_lbl = QLabel("■")
            dot_lbl.setStyleSheet(f"color: {vis['color']}; font-size: 11px;")
            name_lbl = QLabel(f"<b>{vis['short']}</b>")
            name_lbl.setTextFormat(Qt.TextFormat.RichText)
            pct_lbl = QLabel(f"{subj['pct']}%")
            pct_lbl.setStyleSheet(f"color: {vis['text']}; font-weight: 800; font-size: 12px;")
            s_top.addWidget(dot_lbl)
            s_top.addWidget(name_lbl, 1)
            s_top.addWidget(pct_lbl)
            sl.addLayout(s_top)

            cnt_row = QHBoxLayout()
            cnt_lbl = QLabel(f"<b>{subj['completed']}</b> / {subj['target']}")
            cnt_lbl.setTextFormat(Qt.TextFormat.RichText)
            rem_lbl = QLabel(f"{subj['remaining']} left")
            rem_lbl.setObjectName("mutedText")
            cnt_row.addWidget(cnt_lbl)
            cnt_row.addStretch(1)
            cnt_row.addWidget(rem_lbl)
            sl.addLayout(cnt_row)

            pbar = AnimatedProgressBar(height=7)
            pbar.set_theme(self._theme)
            pbar.set_progress(int(subj["completed"]), max(1, int(subj["target"])), vis["color"])
            sl.addWidget(pbar)

            for b in subj.get("buckets", []):
                b_lbl = QLabel(f"{b['label']}: {b['completed']}/{b['target']} · {b['remaining']} left")
                b_lbl.setStyleSheet(f"color: {pal_qa['text_muted']}; font-size: 11px;")
                sl.addWidget(b_lbl)

            if int(subj.get("today_count", 0)) > 0:
                td_lbl = QLabel(f"Today: +{subj['today_count']}")
                td_lbl.setStyleSheet(f"color: {vis['text']}; font-size: 11px; font-weight: 700;")
                sl.addWidget(td_lbl)

            self._qa_subject_cards.append(scard)
        self._reflow_qa_subjects()

        # Daily Goal Circular Ring
        self.daily_ring.set_progress(t_done, max(1, t_target), "#2563EB", f"{t_done} / {t_target}")
        self.daily_ring_meta.setText(f"{t_done} completed · {t_rem} remaining")

        # Chart A: Weekly Activity
        self.chart_weekly.set_data(
            [
                {
                    "label": i["label"],
                    "value": i["value"],
                    "tooltip": f"{i['date']}: {i['value']} question(s)",
                    "color": "#2563EB",
                }
                for i in metrics["weekly_activity"]
            ],
            unit="questions",
            color="#2563EB",
        )

        # Chart B: Monthly Progress
        self.chart_monthly.set_data(
            [
                {
                    "label": i["label"],
                    "value": i["value"],
                    "date": i["date"],
                    "tooltip": f"{i['date']}: {i['value']} question(s)",
                }
                for i in metrics["monthly_progress"]
            ],
            color="#8B5CF6",
        )

        # Chart C: Subject-wise Performance Donut
        donut_items = []
        for s in metrics["subject_performance"]:
            vis = get_subject_visual(s["id"], s["name"], self._theme)
            donut_items.append(
                {
                    "name": s["name"],
                    "short": vis["short"],
                    "value": s["completed"],
                    "color": vis["color"],
                }
            )
        self.chart_donut.set_data(donut_items)

        # Chart E: Year-wise Past Paper Progress (2010–2026)
        self.chart_yearly.set_data(
            [
                {
                    "label": i["label"],
                    "value": i["completed"],
                    "tooltip": f"{i['year']}: {i['completed']} / {i['total']} completed",
                    "color": "#F59E0B",
                }
                for i in metrics["yearly_progress"]
            ],
            unit="completed",
            color="#F59E0B",
        )

        # Chart F: Study Time Analytics
        self._render_study_time_chart()

        # Gamification summary & badges
        self.gam_summary_lbl.setText(
            f"Streak: {gam['current_streak']}d · Best: {gam['best_streak']}d · Personal Best: {gam['personal_best_daily']}/day"
        )
        self.weekly_goal_lbl.setText(f"Weekly Goal: {gam['weekly_completed']} / {gam['weekly_goal']} questions")
        self.weekly_goal_bar.set_progress(gam["weekly_completed"], gam["weekly_goal"], "#22C55E")

        pal = get_palette(self._theme)
        self._clear_layout(self.badges_grid)
        self._badge_cards = []
        for b in gam["badges"]:
            card = QFrame()
            card.setObjectName("badgeCard")
            bl = QVBoxLayout(card)
            bl.setContentsMargins(12, 10, 12, 10)
            bl.setSpacing(3)
            status = "UNLOCKED" if b["unlocked"] else f"{b['current']}/{b['target']}"
            top = QHBoxLayout()
            st_lbl = QLabel(status)
            st_lbl.setStyleSheet(
                f"color: {'#22C55E' if b['unlocked'] else pal['text_muted']}; font-size: 10px; font-weight: 800;"
            )
            dot = QLabel("★" if b["unlocked"] else "○")
            dot.setStyleSheet(f"color: {b['color'] if b['unlocked'] else pal['text_muted']}; font-size: 13px;")
            top.addWidget(dot)
            top.addStretch(1)
            top.addWidget(st_lbl)
            t_lbl = QLabel(f"<b>{b['title']}</b>")
            d_lbl = QLabel(b["desc"])
            d_lbl.setWordWrap(True)
            d_lbl.setObjectName("mutedText")
            bl.addLayout(top)
            bl.addWidget(t_lbl)
            bl.addWidget(d_lbl)
            self._badge_cards.append(card)
        self._reflow_badges()

        # Subject-colored Quick Start Study buttons
        self._clear_layout(self.quick_grid)
        for idx, subj in enumerate(subjects_all[:4]):
            vis = get_subject_visual(subj["id"], subj["name"], self._theme)
            btn = QPushButton(f"Start  {vis['short']}")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                f"background-color: {vis['soft']}; color: {vis['text']}; "
                f"border: 1px solid {vis['border']}; border-left: 4px solid {vis['color']}; "
                f"border-radius: 10px; padding: 10px 10px; font-weight: 700; text-align: left;"
            )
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
            empty = QLabel("No classes scheduled yet. Add them in Classes.")
            empty.setObjectName("mutedText")
            empty.setWordWrap(True)
            self.today_classes_list.addWidget(empty)
        else:
            for cls in ordered[:3]:
                vis = get_subject_visual(cls.get("subject_id"), cls.get("subject_name", ""), self._theme)
                item_card = QFrame()
                item_card.setObjectName("softCard")
                item_card.setStyleSheet(f"border-left: 4px solid {vis['color']}; border-radius: 10px;")
                il = QVBoxLayout(item_card)
                il.setContentsMargins(12, 8, 12, 8)
                il.setSpacing(2)
                lbl = QLabel(f"<b>{cls['class_name']}</b>")
                lbl.setTextFormat(Qt.TextFormat.RichText)
                sub = QLabel(
                    f"{cls['day_of_week']} · {cls['start_time']} - {cls['end_time']} · "
                    f"{cls.get('teacher_name') or cls.get('subject_name', '')}"
                )
                sub.setObjectName("mutedText")
                sub.setWordWrap(True)
                il.addWidget(lbl)
                il.addWidget(sub)
                self.today_classes_list.addWidget(item_card)

        # Interactive Today's tasks (tick directly on Dashboard + delete + counter)
        self._clear_layout(self.today_tasks_list)
        today_tasks = self.tasks_repo.list_tasks(scope="today")
        done_tasks = sum(1 for t in today_tasks if t["is_completed"])
        self.tasks_done_badge.setText(f"{done_tasks}/{len(today_tasks)} done")

        if not today_tasks:
            empty = QLabel("Type a task above or click a quick preset below.")
            empty.setObjectName("mutedText")
            empty.setWordWrap(True)
            self.today_tasks_list.addWidget(empty)
        else:
            for task in today_tasks:
                vis = get_subject_visual(task.get("subject_id"), task.get("subject_name", ""), self._theme)
                is_done = bool(task["is_completed"])
                row_frame = QFrame()
                row_frame.setObjectName("softCard")
                row_frame.setStyleSheet(
                    f"QFrame#softCard {{ border-left: 4px solid {vis['color']}; border-radius: 10px; }}"
                )
                rl = QHBoxLayout(row_frame)
                rl.setContentsMargins(10, 7, 8, 7)
                rl.setSpacing(8)

                chk = QCheckBox(f"{task['title']} ({vis['short'] if task.get('subject_id') else 'General'})")
                chk.setCursor(Qt.CursorShape.PointingHandCursor)
                chk.blockSignals(True)
                chk.setChecked(is_done)
                chk.blockSignals(False)
                font = chk.font()
                font.setStrikeOut(is_done)
                font.setWeight(font.Weight.Normal if is_done else font.Weight.DemiBold)
                chk.setFont(font)
                if is_done:
                    chk.setStyleSheet(f"color: {pal['text_muted']};")
                tid = task["id"]
                chk.toggled.connect(lambda checked, t_id=tid: self._toggle_task(t_id, checked))

                del_btn = QPushButton("×")
                del_btn.setFixedSize(24, 24)
                del_btn.setObjectName("dangerButton")
                del_btn.setToolTip("Remove task")
                del_btn.clicked.connect(lambda _=False, t_id=tid: self._delete_task(t_id))

                rl.addWidget(chk, 1)
                rl.addWidget(del_btn)
                self.today_tasks_list.addWidget(row_frame)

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
            self.sync_detail_lbl.setText(f"{email}\nQueued updates: {g_status['pending_count']}")
        else:
            self.sync_head_lbl.setText("Google Calendar Ready" if g_status["has_credentials"] else "Google Calendar Offline")
            self.sync_detail_lbl.setText(
                f"{'Credentials saved — open Settings to connect.' if g_status['has_credentials'] else 'Connect in Settings for Android phone reminders.'}\n"
                f"Queued updates: {g_status['pending_count']}"
            )

        # Upcoming reminders
        self._clear_layout(self.reminders_list)
        upcoming = self.calendar_repo.list_upcoming(limit=3)
        if not upcoming:
            lbl = QLabel("No upcoming calendar reminders yet.")
            lbl.setObjectName("mutedText")
            self.reminders_list.addWidget(lbl)
        else:
            for ev in upcoming:
                vis = get_subject_visual(ev.get("subject_id"), ev.get("subject_name", ""), self._theme)
                box = QFrame()
                box.setObjectName("softCard")
                box.setStyleSheet(f"border-left: 4px solid {vis['color']}; border-radius: 10px;")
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

    def _add_quick_task(self) -> None:
        title = self.quick_task_input.text().strip()
        if not title:
            return
        subject_id = str(self.quick_task_subject.currentData() or "") or None
        self.tasks_repo.upsert(
            {
                "title": title,
                "subject_id": subject_id,
                "task_date": date.today().isoformat(),
                "priority": "Medium",
                "is_completed": 0,
            }
        )
        self.quick_task_input.clear()
        self.refresh()

    def _toggle_task(self, task_id: str, checked: bool) -> None:
        self.tasks_repo.set_completed(task_id, checked)
        self.refresh()

    def _delete_task(self, task_id: str) -> None:
        self.tasks_repo.delete(task_id)
        self.refresh()

    def _quick_add_preset(self, template_id: str) -> None:
        self.templates_repo.add_to_today(template_id, self.tasks_repo)
        self.refresh()
