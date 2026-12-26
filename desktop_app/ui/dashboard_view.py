"""Modern SaaS Analytics Dashboard with 6 KPI cards, 6 real-data QPainter charts, and Gamification."""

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

from config import DAYS_OF_WEEK, get_subject_visual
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


class DashboardView(QWidget):
    open_timer_requested = Signal(str, bool)  # subject_id, auto_start
    open_calendar_requested = Signal()
    open_settings_requested = Signal()
    open_papers_requested = Signal()
    open_daily_practice_requested = Signal()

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

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(16)

        # === TOP HEADER: Welcome + Date + Live Clock + Quick Actions ===
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        self.welcome_lbl = QLabel(self.translator.t("welcome_title"))
        self.welcome_lbl.setObjectName("welcomeTitle")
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
        status_row.addWidget(self.date_lbl)
        status_row.addStretch(1)
        title_col.addWidget(self.welcome_lbl)
        title_col.addLayout(status_row)
        header.addLayout(title_col, 1)

        self.clock_lbl = QLabel("00:00:00")
        self.clock_lbl.setObjectName("clockLabel")
        header.addWidget(self.clock_lbl)
        header.addSpacing(8)

        daily_btn = QPushButton("Daily Practice")
        daily_btn.setObjectName("secondaryButton")
        daily_btn.clicked.connect(self.open_daily_practice_requested.emit)
        papers_btn = QPushButton("Papers Library")
        papers_btn.setObjectName("secondaryButton")
        papers_btn.clicked.connect(self.open_papers_requested.emit)
        self.timer_btn = QPushButton(self.translator.t("open_timer"))
        self.timer_btn.setObjectName("primaryButton")
        self.timer_btn.clicked.connect(lambda: self.open_timer_requested.emit("", False))
        header.addWidget(daily_btn)
        header.addWidget(papers_btn)
        header.addWidget(self.timer_btn)
        layout.addLayout(header)

        # === 6 KPI STAT CARDS (3x2 grid) ===
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(12)
        stat_defs = [
            ("total_q", "Total Questions", "#2563EB", "Past-paper slots tracked"),
            ("completed_q", "Questions Completed", "#22C55E", "All-time progress"),
            ("today_prog", "Today's Progress", "#8B5CF6", "Daily practice checklist"),
            ("streak", "Current Study Streak", "#F59E0B", "Consecutive practice days"),
            ("study_hours", "Total Study Hours", "#14B8A6", "Completed focus sessions"),
            ("papers_done", "Papers Completed", "#172554", "Full & teacher papers"),
        ]
        for idx, (key, title, accent, desc) in enumerate(stat_defs):
            card = QFrame()
            card.setObjectName("statCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(4)
            top = QHBoxLayout()
            t_lbl = QLabel(title)
            t_lbl.setObjectName("statTitle")
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {accent}; font-size: 13px;")
            top.addWidget(t_lbl)
            top.addStretch(1)
            top.addWidget(dot)
            v_lbl = QLabel("0")
            v_lbl.setObjectName("statValue")
            d_lbl = QLabel(desc)
            d_lbl.setObjectName("mutedText")
            cl.addLayout(top)
            cl.addWidget(v_lbl)
            cl.addWidget(d_lbl)
            kpi_grid.addWidget(card, idx // 3, idx % 3)
            self._stat_cards[key] = (v_lbl, d_lbl, dot)
        layout.addLayout(kpi_grid)

        # === ROW 2: Daily Goal Progress Ring + Weekly Activity + Subject Donut ===
        row2 = QHBoxLayout()
        row2.setSpacing(14)

        # Daily Goal Ring Card
        ring_card = QFrame()
        ring_card.setObjectName("card")
        rl = QVBoxLayout(ring_card)
        rl.setContentsMargins(18, 16, 18, 16)
        rl.setSpacing(8)
        r_hdr = QHBoxLayout()
        r_title = QLabel("Daily Goal Progress")
        r_title.setObjectName("sectionTitle")
        r_btn = QPushButton("Open Checklist")
        r_btn.setObjectName("presetButton")
        r_btn.clicked.connect(self.open_daily_practice_requested.emit)
        r_hdr.addWidget(r_title)
        r_hdr.addStretch(1)
        r_hdr.addWidget(r_btn)
        rl.addLayout(r_hdr)

        self.daily_ring = CircularProgressWidget(size=160)
        rl.addWidget(self.daily_ring, 0, Qt.AlignmentFlag.AlignCenter)
        self.daily_ring_meta = QLabel("0 completed · 15 remaining")
        self.daily_ring_meta.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.daily_ring_meta.setObjectName("mutedText")
        rl.addWidget(self.daily_ring_meta)
        row2.addWidget(ring_card, 3)

        # A. Weekly Study Activity Bar Chart
        wk_card = QFrame()
        wk_card.setObjectName("card")
        wl = QVBoxLayout(wk_card)
        wl.setContentsMargins(18, 16, 18, 16)
        wl.setSpacing(8)
        w_title = QLabel("Weekly Study Activity (Mon–Sun)")
        w_title.setObjectName("sectionTitle")
        wl.addWidget(w_title)
        self.chart_weekly = BarChartWidget(unit="questions", default_color="#2563EB")
        wl.addWidget(self.chart_weekly, 1)
        row2.addWidget(wk_card, 4)

        # C. Subject-wise Performance Donut Chart
        dn_card = QFrame()
        dn_card.setObjectName("card")
        dl = QVBoxLayout(dn_card)
        dl.setContentsMargins(18, 16, 18, 16)
        dl.setSpacing(8)
        d_title = QLabel("Subject-wise Performance")
        d_title.setObjectName("sectionTitle")
        dl.addWidget(d_title)
        self.chart_donut = DonutChartWidget()
        dl.addWidget(self.chart_donut, 1)
        row2.addWidget(dn_card, 4)

        layout.addLayout(row2)

        # === ROW 3: Monthly Progress Line + Study Time Analytics (Daily/Weekly/Monthly) ===
        row3 = QHBoxLayout()
        row3.setSpacing(14)

        mo_card = QFrame()
        mo_card.setObjectName("card")
        ml = QVBoxLayout(mo_card)
        ml.setContentsMargins(18, 16, 18, 16)
        ml.setSpacing(8)
        m_title = QLabel("Monthly Question Progress (30 Days)")
        m_title.setObjectName("sectionTitle")
        ml.addWidget(m_title)
        self.chart_monthly = LineChartWidget(color="#8B5CF6", unit="questions")
        ml.addWidget(self.chart_monthly, 1)
        row3.addWidget(mo_card, 1)

        tm_card = QFrame()
        tm_card.setObjectName("card")
        tl = QVBoxLayout(tm_card)
        tl.setContentsMargins(18, 16, 18, 16)
        tl.setSpacing(8)
        tm_hdr = QHBoxLayout()
        tm_title = QLabel("Study Time Analytics (Hours)")
        tm_title.setObjectName("sectionTitle")
        tm_hdr.addWidget(tm_title)
        tm_hdr.addStretch(1)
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
        row3.addWidget(tm_card, 1)

        layout.addLayout(row3)

        # === ROW 4: Year-wise Past Paper Progress (2010–2026) ===
        yr_card = QFrame()
        yr_card.setObjectName("card")
        yl = QVBoxLayout(yr_card)
        yl.setContentsMargins(18, 16, 18, 16)
        yl.setSpacing(8)
        y_title = QLabel("Year-wise Past Paper Progress (2010–2026)")
        y_title.setObjectName("sectionTitle")
        yl.addWidget(y_title)
        self.chart_yearly = BarChartWidget(unit="questions", default_color="#F59E0B")
        yl.addWidget(self.chart_yearly)
        layout.addWidget(yr_card)

        # === ROW 5: Gamification & Achievements Panel ===
        gam_card = QFrame()
        gam_card.setObjectName("card")
        gl = QVBoxLayout(gam_card)
        gl.setContentsMargins(18, 16, 18, 16)
        gl.setSpacing(10)

        g_hdr = QHBoxLayout()
        g_title = QLabel(self.translator.t("achievements_title"))
        g_title.setObjectName("sectionTitle")
        self.gam_summary_lbl = QLabel("Current Streak: 0 · Best: 0 · Personal Best: 0/day")
        self.gam_summary_lbl.setObjectName("statusBadge")
        g_hdr.addWidget(g_title)
        g_hdr.addStretch(1)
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
        layout.addWidget(gam_card)

        # === ROW 6: Preserved Productivity Section (Classes, Tasks, Quick Start, Mini Calendar, Google Sync) ===
        columns = QHBoxLayout()
        columns.setSpacing(14)

        col1_card = QFrame()
        col1_card.setObjectName("card")
        c1 = QVBoxLayout(col1_card)
        c1.setContentsMargins(18, 16, 18, 16)
        c1.setSpacing(10)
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

        col2_box = QVBoxLayout()
        col2_box.setSpacing(14)
        quick_card = QFrame()
        quick_card.setObjectName("card")
        qc = QVBoxLayout(quick_card)
        qc.setContentsMargins(18, 16, 18, 16)
        qc.setSpacing(10)
        self.quick_title = QLabel(self.translator.t("quick_study"))
        self.quick_title.setObjectName("sectionTitle")
        qc.addWidget(self.quick_title)
        self.quick_grid = QGridLayout()
        self.quick_grid.setSpacing(10)
        qc.addLayout(self.quick_grid)
        col2_box.addWidget(quick_card)

        cal_card = QFrame()
        cal_card.setObjectName("card")
        cal_l = QVBoxLayout(cal_card)
        cal_l.setContentsMargins(16, 14, 16, 14)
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
        self.mini_cal.setMaximumHeight(220)
        cal_l.addWidget(self.mini_cal)
        col2_box.addWidget(cal_card, 1)
        columns.addLayout(col2_box, 4)

        col3_card = QFrame()
        col3_card.setObjectName("card")
        c3 = QVBoxLayout(col3_card)
        c3.setContentsMargins(18, 16, 18, 16)
        c3.setSpacing(10)
        self.updates_title = QLabel(self.translator.t("upcoming_reminders"))
        self.updates_title.setObjectName("sectionTitle")
        c3.addWidget(self.updates_title)

        sync_box = QFrame()
        sync_box.setObjectName("subtlePanel")
        sb_l = QVBoxLayout(sync_box)
        sb_l.setContentsMargins(14, 12, 14, 12)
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
        columns.addWidget(col3_card, 3)

        layout.addLayout(columns)
        scroll.setWidget(container)
        outer.addWidget(scroll)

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

        exam_str = self.settings_repo.get("exam_date", "2027-08-02")
        try:
            days_left = max(0, (date.fromisoformat(exam_str) - date.today()).days)
            self.countdown_lbl.setText(f"{days_left} {self.translator.t('days_remaining')}")
        except ValueError:
            self.countdown_lbl.setText("Set exam date")

        # Real SQLite metrics + Gamification
        metrics = self.analytics_repo.get_dashboard_metrics()
        self._last_metrics = metrics
        gam = self.gamification.evaluate(metrics)

        total_q = int(metrics["total_questions"])
        done_q = int(metrics["completed_questions"])
        t_done = int(metrics["today_completed"])
        t_target = int(metrics["today_target"])
        t_rem = max(0, t_target - t_done)

        self._stat_cards["total_q"][0].setText(str(total_q))
        self._stat_cards["completed_q"][0].setText(str(done_q))
        pct_all = int(round((done_q * 100.0) / max(1, total_q))) if total_q else 0
        self._stat_cards["completed_q"][1].setText(f"{pct_all}% of tracked questions")
        self._stat_cards["today_prog"][0].setText(f"{t_done}/{t_target}")
        self._stat_cards["today_prog"][1].setText(f"{t_rem} remaining today")
        self._stat_cards["streak"][0].setText(f"{gam['current_streak']} d")
        self._stat_cards["streak"][1].setText(f"Best streak: {gam['best_streak']} days")
        self._stat_cards["study_hours"][0].setText(f"{metrics['total_study_hours']:.1f} h")
        self._stat_cards["papers_done"][0].setText(f"{metrics['papers_completed']}/{metrics['papers_total']}")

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

        self._clear_layout(self.badges_grid)
        for idx, b in enumerate(gam["badges"]):
            card = QFrame()
            card.setObjectName("badgeCard")
            bl = QVBoxLayout(card)
            bl.setContentsMargins(12, 10, 12, 10)
            bl.setSpacing(3)
            status = "UNLOCKED" if b["unlocked"] else f"{b['current']}/{b['target']}"
            top = QHBoxLayout()
            st_lbl = QLabel(status)
            st_lbl.setStyleSheet(
                f"color: {'#22C55E' if b['unlocked'] else '#64748B'}; font-size: 10px; font-weight: 800;"
            )
            dot = QLabel("★" if b["unlocked"] else "○")
            dot.setStyleSheet(f"color: {b['color'] if b['unlocked'] else '#94A3B8'}; font-size: 13px;")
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
            self.badges_grid.addWidget(card, idx // 4, idx % 4)

        # Subject-colored Quick Start Study buttons
        self._clear_layout(self.quick_grid)
        for idx, subj in enumerate(self.subjects_repo.list_all()[:4]):
            vis = get_subject_visual(subj["id"], subj["name"], self._theme)
            btn = QPushButton(f"Start  {vis['short']}")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                f"background-color: {vis['soft']}; color: {vis['text']}; "
                f"border: 1px solid {vis['border']}; border-left: 4px solid {vis['color']}; "
                f"border-radius: 10px; padding: 11px 12px; font-weight: 700; text-align: left;"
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
            empty = QLabel("No classes scheduled yet. Add them in Class Timetable.")
            empty.setObjectName("mutedText")
            self.today_classes_list.addWidget(empty)
        else:
            for cls in ordered[:3]:
                vis = get_subject_visual(cls.get("subject_id"), cls.get("subject_name", ""), self._theme)
                item_card = QFrame()
                item_card.setObjectName("softCard")
                item_card.setStyleSheet(f"border-left: 4px solid {vis['color']}; border-radius: 10px;")
                il = QVBoxLayout(item_card)
                il.setContentsMargins(12, 9, 12, 9)
                il.setSpacing(2)
                lbl = QLabel(f"<b>{cls['class_name']}</b>")
                lbl.setTextFormat(Qt.TextFormat.RichText)
                sub = QLabel(
                    f"{cls['day_of_week']} · {cls['start_time']} - {cls['end_time']} · "
                    f"{cls.get('teacher_name') or cls.get('subject_name', '')}"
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
            self.sync_detail_lbl.setText(f"{email}\nQueued updates: {g_status['pending_count']}")
        else:
            self.sync_head_lbl.setText("Google Calendar Offline")
            self.sync_detail_lbl.setText(
                f"Connect in Settings for Android phone reminders.\nQueued updates: {g_status['pending_count']}"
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

    def _toggle_task(self, task_id: str, checked: bool) -> None:
        self.tasks_repo.set_completed(task_id, checked)
        self.refresh()

    def _quick_add_preset(self, template_id: str) -> None:
        self.templates_repo.add_to_today(template_id, self.tasks_repo)
        self.refresh()
