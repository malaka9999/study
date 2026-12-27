"""Daily Questions Tracker: 3-step Subject -> Year -> Question Number tick-box flow (2,122 questions)."""

from __future__ import annotations

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QDateEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import SYLLABUS_TOTAL_QUESTIONS, get_palette, get_subject_visual
from database.repositories import DailyQuestionBankRepository
from i18n.translations import Translator
from ui.charts import AnimatedProgressBar


class DailyQuestionsView(QWidget):
    data_changed = Signal()

    def __init__(self, bank_repo: DailyQuestionBankRepository, translator: Translator) -> None:
        super().__init__()
        self.bank_repo = bank_repo
        self.translator = translator
        self._theme = "light"
        self._selected_date = QDate.currentDate()
        self._selected_subject_id = "subj-physics"
        self._selected_qtype = "mcq"
        self._selected_year = 2024
        self._build_ui()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.overall_bar.set_theme(theme)
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(20, 16, 20, 20)
        root.setSpacing(14)

        # Header & Study Date Navigator
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        self.title_lbl = QLabel(self.translator.t("daily_questions_title"))
        self.title_lbl.setObjectName("pageTitle")
        self.subtitle_lbl = QLabel(
            f"Select Subject → Year → Question Numbers ({SYLLABUS_TOTAL_QUESTIONS:,} questions: Physics 2010–2026, ICT 2011–2026, Pure & Applied 2010–2026)."
        )
        self.subtitle_lbl.setObjectName("mutedText")
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.subtitle_lbl)
        header.addLayout(title_col, 1)

        prev_btn = QPushButton("Prev")
        prev_btn.setObjectName("secondaryButton")
        prev_btn.clicked.connect(lambda: self._shift_date(-1))
        self.date_edit = QDateEdit(self._selected_date)
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.dateChanged.connect(self._on_date_changed)
        today_btn = QPushButton("Today")
        today_btn.setObjectName("secondaryButton")
        today_btn.clicked.connect(lambda: self.date_edit.setDate(QDate.currentDate()))
        next_btn = QPushButton("Next")
        next_btn.setObjectName("secondaryButton")
        next_btn.clicked.connect(lambda: self._shift_date(1))

        header.addWidget(prev_btn)
        header.addWidget(self.date_edit)
        header.addWidget(today_btn)
        header.addWidget(next_btn)
        root.addLayout(header)

        # Overall Syllabus Progress Strip
        overall_card = QFrame()
        overall_card.setObjectName("card")
        ov_l = QVBoxLayout(overall_card)
        ov_l.setContentsMargins(18, 14, 18, 14)
        ov_l.setSpacing(8)
        ov_top = QHBoxLayout()
        self.overall_title = QLabel("Overall Past-Paper Progress")
        self.overall_title.setObjectName("sectionTitle")
        self.overall_summary = QLabel("0 / 2,122 completed")
        self.overall_summary.setObjectName("statusBadge")
        ov_top.addWidget(self.overall_title)
        ov_top.addStretch(1)
        ov_top.addWidget(self.overall_summary)
        ov_l.addLayout(ov_top)
        self.overall_bar = AnimatedProgressBar(height=11)
        ov_l.addWidget(self.overall_bar)
        self.overall_meta = QLabel("0% completed · 2,122 remaining · 0 logged on selected date")
        self.overall_meta.setObjectName("mutedText")
        ov_l.addWidget(self.overall_meta)
        root.addWidget(overall_card)

        # STEP 1: Select Subject + Question Type
        step1_card = QFrame()
        step1_card.setObjectName("card")
        s1_l = QVBoxLayout(step1_card)
        s1_l.setContentsMargins(18, 14, 18, 14)
        s1_l.setSpacing(10)
        s1_hdr = QLabel("1. Select Subject & Question Type")
        s1_hdr.setObjectName("sectionTitle")
        s1_l.addWidget(s1_hdr)

        self.subject_cards_grid = QGridLayout()
        self.subject_cards_grid.setSpacing(10)
        s1_l.addLayout(self.subject_cards_grid)

        self.type_tabs_row = QHBoxLayout()
        self.type_tabs_row.setSpacing(8)
        s1_l.addLayout(self.type_tabs_row)
        root.addWidget(step1_card)

        # STEP 2: Select Year
        step2_card = QFrame()
        step2_card.setObjectName("card")
        s2_l = QVBoxLayout(step2_card)
        s2_l.setContentsMargins(18, 14, 18, 14)
        s2_l.setSpacing(10)
        s2_hdr_row = QHBoxLayout()
        self.step2_hdr = QLabel("2. Select Year")
        self.step2_hdr.setObjectName("sectionTitle")
        self.step2_meta = QLabel("")
        self.step2_meta.setObjectName("mutedText")
        s2_hdr_row.addWidget(self.step2_hdr)
        s2_hdr_row.addStretch(1)
        s2_hdr_row.addWidget(self.step2_meta)
        s2_l.addLayout(s2_hdr_row)

        self.year_grid = QGridLayout()
        self.year_grid.setSpacing(8)
        s2_l.addLayout(self.year_grid)
        root.addWidget(step2_card)

        # STEP 3: Question Number Tick Boxes
        step3_card = QFrame()
        step3_card.setObjectName("card")
        s3_l = QVBoxLayout(step3_card)
        s3_l.setContentsMargins(18, 16, 18, 16)
        s3_l.setSpacing(12)

        s3_hdr = QHBoxLayout()
        s3_col = QVBoxLayout()
        s3_col.setSpacing(2)
        self.step3_title = QLabel("3. Tick Completed Question Numbers")
        self.step3_title.setObjectName("sectionTitle")
        self.step3_meta = QLabel("")
        self.step3_meta.setObjectName("mutedText")
        s3_col.addWidget(self.step3_title)
        s3_col.addWidget(self.step3_meta)
        s3_hdr.addLayout(s3_col, 1)

        self.tick_all_btn = QPushButton("Tick All")
        self.tick_all_btn.setObjectName("primaryButton")
        self.tick_all_btn.clicked.connect(lambda: self._bulk_toggle_year(True))
        self.clear_all_btn = QPushButton("Clear Year")
        self.clear_all_btn.setObjectName("secondaryButton")
        self.clear_all_btn.clicked.connect(lambda: self._bulk_toggle_year(False))
        s3_hdr.addWidget(self.tick_all_btn)
        s3_hdr.addWidget(self.clear_all_btn)
        s3_l.addLayout(s3_hdr)

        self.tick_grid = QGridLayout()
        self.tick_grid.setSpacing(6)
        s3_l.addLayout(self.tick_grid)
        root.addWidget(step3_card)

        # Recent Daily History Card
        hist_card = QFrame()
        hist_card.setObjectName("card")
        hl = QVBoxLayout(hist_card)
        hl.setContentsMargins(18, 16, 18, 16)
        hl.setSpacing(10)
        h_title = QLabel("Recent Daily Question History")
        h_title.setObjectName("sectionTitle")
        hl.addWidget(h_title)

        self.hist_table = QTableWidget(0, 8)
        self.hist_table.setHorizontalHeaderLabels(
            [
                "Date",
                "Physics MCQ",
                "Physics Struct",
                "ICT MCQ",
                "ICT Struct",
                "Pure Short",
                "Applied Short",
                "Total",
            ]
        )
        self.hist_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.hist_table.verticalHeader().setVisible(False)
        self.hist_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.hist_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.hist_table.setMinimumHeight(200)
        hl.addWidget(self.hist_table)
        root.addWidget(hist_card)

        scroll.setWidget(container)
        outer.addWidget(scroll)

    def _shift_date(self, days: int) -> None:
        self.date_edit.setDate(self.date_edit.date().addDays(days))

    def _on_date_changed(self, qd: QDate) -> None:
        self._selected_date = qd
        self.refresh()

    def _selected_date_iso(self) -> str:
        return self._selected_date.toString("yyyy-MM-dd")

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _select_subject(self, sid: str) -> None:
        self._selected_subject_id = sid
        if sid in ("subj-physics", "subj-ict"):
            if self._selected_qtype not in ("mcq", "structured"):
                self._selected_qtype = "mcq"
        else:
            self._selected_qtype = "short"
        if sid == "subj-ict" and self._selected_year < 2011:
            self._selected_year = 2011
        self.refresh()

    def _select_qtype(self, qtype: str) -> None:
        self._selected_qtype = qtype
        self.refresh()

    def _select_year(self, yr: int) -> None:
        self._selected_year = yr
        self.refresh()

    def _toggle_single_tick(self, num: int, currently_done: bool) -> None:
        self.bank_repo.toggle_tick(
            self._selected_subject_id,
            self._selected_year,
            self._selected_qtype,
            num,
            not currently_done,
            log_date=self._selected_date_iso(),
        )
        self.refresh()
        self.data_changed.emit()

    def _bulk_toggle_year(self, completed: bool) -> None:
        self.bank_repo.bulk_set_year(
            self._selected_subject_id,
            self._selected_year,
            self._selected_qtype,
            completed,
            log_date=self._selected_date_iso(),
        )
        self.refresh()
        self.data_changed.emit()

    def refresh(self) -> None:
        self.title_lbl.setText(self.translator.t("daily_questions_title"))
        date_iso = self._selected_date_iso()
        overview = self.bank_repo.get_overview(date_iso)
        pal = get_palette(self._theme)

        done_total = int(overview["total_completed"])
        target_total = int(overview["total_target"])
        rem_total = int(overview["total_remaining"])
        pct_total = int(overview["pct"])
        date_total = int(overview["date_total"])

        self.overall_summary.setText(f"{done_total:,} / {target_total:,} completed")
        self.overall_bar.set_progress(done_total, max(1, target_total), "#2563EB")
        self.overall_meta.setText(
            f"{pct_total}% completed · {rem_total:,} remaining · {date_total} logged on {date_iso}"
        )

        # Render Step 1: 4 Subject selector cards
        self._clear_layout(self.subject_cards_grid)
        by_subj = {str(s["subject_id"]): s for s in overview["by_subject"]}
        for idx, subj in enumerate(overview["by_subject"]):
            sid = str(subj["subject_id"])
            vis = get_subject_visual(sid, str(subj["name"]), self._theme)
            is_sel = sid == self._selected_subject_id
            years_list = subj["years"]
            yr_span = f"{years_list[0]}–{years_list[-1]}"

            card = QPushButton(
                f"{subj['name']}\n{subj['completed']} / {subj['target']} ({subj['pct']}%) · {yr_span}"
            )
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setMinimumHeight(64)
            if is_sel:
                card.setStyleSheet(
                    f"background-color: {vis['color']}; color: #FFFFFF; border: 2px solid {vis['color']}; "
                    "border-radius: 14px; padding: 10px 14px; font-weight: 700; font-size: 13px; text-align: left;"
                )
            else:
                card.setStyleSheet(
                    f"background-color: {vis['soft']}; color: {vis['text']}; border: 1px solid {vis['border']}; "
                    "border-radius: 14px; padding: 10px 14px; font-weight: 600; font-size: 13px; text-align: left;"
                )
            card.clicked.connect(lambda _=False, s_id=sid: self._select_subject(s_id))
            self.subject_cards_grid.addWidget(card, 0, idx)

        active_subj = by_subj[self._selected_subject_id]
        subj_buckets = active_subj["buckets"]
        valid_qtypes = [str(b["question_type"]) for b in subj_buckets]
        if self._selected_qtype not in valid_qtypes:
            self._selected_qtype = valid_qtypes[0]
        active_bucket = next(b for b in subj_buckets if str(b["question_type"]) == self._selected_qtype)
        a_vis = get_subject_visual(self._selected_subject_id, str(active_subj["name"]), self._theme)

        # Render Question Type pills for active subject
        self._clear_layout(self.type_tabs_row)
        for b in subj_buckets:
            qt = str(b["question_type"])
            is_sel = qt == self._selected_qtype
            btn = QPushButton(f"{b['label']} ({b['per_year']}/yr · {b['completed']}/{b['target']})")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if is_sel:
                btn.setStyleSheet(
                    f"background-color: {a_vis['color']}; color: #FFFFFF; border: 1px solid {a_vis['color']}; "
                    "border-radius: 12px; padding: 6px 14px; font-weight: 700; font-size: 12px;"
                )
            else:
                btn.setStyleSheet(
                    f"background-color: {pal['soft_card']}; color: {pal['text_main']}; border: 1px solid {pal['border']}; "
                    "border-radius: 12px; padding: 6px 14px; font-weight: 600; font-size: 12px;"
                )
            btn.clicked.connect(lambda _=False, q_type=qt: self._select_qtype(q_type))
            self.type_tabs_row.addWidget(btn)
        self.type_tabs_row.addStretch(1)

        # Render Step 2: Year Selector Grid
        years = [int(y) for y in active_bucket["years"]]
        if self._selected_year not in years:
            self._selected_year = years[-1]
        per_year = int(active_bucket["per_year"])
        year_ticks: dict[int, list[int]] = active_bucket["year_ticks"]

        self.step2_hdr.setText(f"2. Select Year — {active_subj['short']} {active_bucket['label']}")
        self.step2_meta.setText(f"{years[0]}–{years[-1]} ({len(years)} papers · {per_year} questions/year)")

        self._clear_layout(self.year_grid)
        yr_cols = 6
        for idx, yr in enumerate(years):
            yr_done = len(year_ticks.get(yr, []))
            is_sel = yr == self._selected_year
            y_btn = QPushButton(f"{yr}  ({yr_done}/{per_year})")
            y_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            y_btn.setFixedHeight(36)
            if is_sel:
                y_btn.setStyleSheet(
                    f"background-color: {a_vis['color']}; color: #FFFFFF; border: 1px solid {a_vis['color']}; "
                    "border-radius: 10px; font-weight: 700; font-size: 12px;"
                )
            elif yr_done >= per_year:
                y_btn.setStyleSheet(
                    f"background-color: {a_vis['soft']}; color: {a_vis['text']}; border: 1px solid {a_vis['color']}; "
                    "border-radius: 10px; font-weight: 700; font-size: 12px;"
                )
            else:
                y_btn.setStyleSheet(
                    f"background-color: {pal['soft_card']}; color: {pal['text_main']}; border: 1px solid {pal['border']}; "
                    "border-radius: 10px; font-weight: 600; font-size: 12px;"
                )
            y_btn.clicked.connect(lambda _=False, y=yr: self._select_year(y))
            self.year_grid.addWidget(y_btn, idx // yr_cols, idx % yr_cols)

        # Render Step 3: Numbered Question Boxes for Selected Subject + Type + Year
        done_set = set(int(n) for n in year_ticks.get(self._selected_year, []))
        done_cnt = len(done_set)
        rem_cnt = max(0, per_year - done_cnt)

        self.step3_title.setText(
            f"3. {active_subj['name']} · {self._selected_year} · {active_bucket['label']}"
        )
        self.step3_meta.setText(
            f"{done_cnt} of {per_year} completed · {rem_cnt} remaining · Click boxes to tick for {date_iso}"
        )
        self.tick_all_btn.setText(f"Tick All {per_year}")

        self._clear_layout(self.tick_grid)
        cols = 10 if per_year >= 10 else 4
        for idx, num in enumerate(range(1, per_year + 1)):
            is_done = num in done_set
            btn = QPushButton(str(num))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(36)
            if is_done:
                btn.setStyleSheet(
                    f"background-color: {a_vis['color']}; color: #FFFFFF; "
                    f"border: 1px solid {a_vis['color']}; border-radius: 8px; font-weight: 700; font-size: 12px;"
                )
            else:
                btn.setStyleSheet(
                    f"background-color: {pal['soft_card']}; color: {pal['text_main']}; "
                    f"border: 1px solid {pal['border']}; border-radius: 8px; font-weight: 600; font-size: 12px;"
                )
            btn.clicked.connect(lambda _=False, qn=num, done=is_done: self._toggle_single_tick(qn, done))
            self.tick_grid.addWidget(btn, idx // cols, idx % cols)

        # Recent Daily History Table
        hist = overview["history"]
        self.hist_table.setRowCount(len(hist))
        for r_idx, row in enumerate(hist):
            vals = [
                str(row["date"]),
                str(row["physics_mcq"]),
                str(row["physics_structured"]),
                str(row["ict_mcq"]),
                str(row["ict_structured"]),
                str(row["pure_short"]),
                str(row["applied_short"]),
                str(row["total"]),
            ]
            for c_idx, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                    if c_idx == 0
                    else Qt.AlignmentFlag.AlignCenter
                )
                self.hist_table.setItem(r_idx, c_idx, item)
