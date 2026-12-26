"""Dedicated Daily Question Practice view with Smart Distribution, animated progress & history."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from config import PAST_PAPER_YEARS, get_subject_visual
from database.repositories import DailyPracticeRepository, QuestionRepository, SubjectRepository
from i18n.translations import Translator
from services.gamification_service import GamificationService
from services.pdf_service import PdfService
from ui.charts import AnimatedProgressBar


class DailyPracticeView(QWidget):
    """Morning daily question checklist across all 4 subjects with multi-day history."""

    data_changed = Signal()

    def __init__(
        self,
        daily_repo: DailyPracticeRepository,
        questions_repo: QuestionRepository,
        subjects_repo: SubjectRepository,
        gamification: GamificationService,
        pdf_service: PdfService,
        translator: Translator,
    ) -> None:
        super().__init__()
        self.daily_repo = daily_repo
        self.questions_repo = questions_repo
        self.subjects_repo = subjects_repo
        self.gamification = gamification
        self.pdf_service = pdf_service
        self.translator = translator
        self._current_date = date.today().isoformat()
        self._theme = "light"
        self._revealed_ids: set[str] = set()
        self._build_ui()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.progress_bar.set_theme(theme)
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        self._root = QVBoxLayout(container)
        self._root.setContentsMargins(24, 20, 24, 24)
        self._root.setSpacing(16)

        # Header + Date Navigator
        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.title_lbl = QLabel(self.translator.t("daily_practice_title"))
        self.title_lbl.setObjectName("pageTitle")
        self.subtitle_lbl = QLabel(
            "Build your morning practice set across all four subjects. Progress saves automatically."
        )
        self.subtitle_lbl.setObjectName("mutedText")
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.subtitle_lbl)
        hdr.addLayout(title_col, 1)

        prev_btn = QPushButton("◀ Prev Day")
        prev_btn.setObjectName("secondaryButton")
        prev_btn.clicked.connect(lambda: self._shift_date(-1))
        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.dateChanged.connect(self._on_date_picked)
        today_btn = QPushButton("Today")
        today_btn.setObjectName("secondaryButton")
        today_btn.clicked.connect(self._go_today)
        next_btn = QPushButton("Next Day ▶")
        next_btn.setObjectName("secondaryButton")
        next_btn.clicked.connect(lambda: self._shift_date(1))
        hdr.addWidget(prev_btn)
        hdr.addWidget(self.date_edit)
        hdr.addWidget(today_btn)
        hdr.addWidget(next_btn)
        self._root.addLayout(hdr)

        # Toast notification banner for milestones / actions
        self.notice_lbl = QLabel("")
        self.notice_lbl.setObjectName("subtlePanel")
        self.notice_lbl.setWordWrap(True)
        self.notice_lbl.setVisible(False)
        self.notice_lbl.setContentsMargins(14, 10, 14, 10)
        self._root.addWidget(self.notice_lbl)

        # Progress Overview Card
        prog_card = QFrame()
        prog_card.setObjectName("card")
        pl = QVBoxLayout(prog_card)
        pl.setContentsMargins(20, 16, 20, 16)
        pl.setSpacing(10)

        p_top = QHBoxLayout()
        self.prog_title = QLabel("0 / 15 Completed")
        self.prog_title.setObjectName("sectionTitle")
        self.prog_remain = QLabel("15 remaining")
        self.prog_remain.setObjectName("mutedText")
        p_top.addWidget(self.prog_title)
        p_top.addStretch(1)
        p_top.addWidget(self.prog_remain)
        pl.addLayout(p_top)

        self.progress_bar = AnimatedProgressBar(height=14)
        pl.addWidget(self.progress_bar)

        self.subject_chip_row = QHBoxLayout()
        self.subject_chip_row.setSpacing(10)
        pl.addLayout(self.subject_chip_row)
        self._root.addWidget(prog_card)

        # Practice Analysis Card — Completed vs Remaining by Subject & Year
        analysis_card = QFrame()
        analysis_card.setObjectName("card")
        al = QVBoxLayout(analysis_card)
        al.setContentsMargins(20, 16, 20, 16)
        al.setSpacing(10)

        a_hdr = QHBoxLayout()
        a_title = QLabel("Practice Analysis — Completed & Remaining by Year")
        a_title.setObjectName("sectionTitle")
        self.analysis_summary_lbl = QLabel("0 completed · 0 remaining")
        self.analysis_summary_lbl.setObjectName("statusBadge")
        a_hdr.addWidget(a_title)
        a_hdr.addStretch(1)
        a_hdr.addWidget(self.analysis_summary_lbl)
        al.addLayout(a_hdr)

        self.analysis_subject_row = QHBoxLayout()
        self.analysis_subject_row.setSpacing(10)
        al.addLayout(self.analysis_subject_row)

        self.analysis_years_box = QVBoxLayout()
        self.analysis_years_box.setSpacing(8)
        al.addLayout(self.analysis_years_box)
        self._root.addWidget(analysis_card)

        # Smart Daily Question Selection & Target Card
        smart_card = QFrame()
        smart_card.setObjectName("card")
        sl = QVBoxLayout(smart_card)
        sl.setContentsMargins(20, 16, 20, 16)
        sl.setSpacing(12)

        s_hdr = QHBoxLayout()
        st = QLabel("Smart Daily Question Selection")
        st.setObjectName("sectionTitle")
        self.dist_total_lbl = QLabel("Total: 15 questions")
        self.dist_total_lbl.setObjectName("statusBadge")
        s_hdr.addWidget(st)
        s_hdr.addStretch(1)
        s_hdr.addWidget(self.dist_total_lbl)
        sl.addLayout(s_hdr)

        dist_row = QHBoxLayout()
        dist_row.setSpacing(12)
        self._dist_spins: dict[str, QSpinBox] = {}
        self._target_spin = QSpinBox()
        self._target_spin.setRange(1, 100)
        self._target_spin.setValue(self.daily_repo.get_target())
        t_col = QVBoxLayout()
        t_lbl = QLabel("Daily Target")
        t_lbl.setObjectName("mutedText")
        t_col.addWidget(t_lbl)
        t_col.addWidget(self._target_spin)
        dist_row.addLayout(t_col)

        saved_dist = self.daily_repo.get_distribution()
        for sid, label in (
            ("subj-pure-math", "Pure Maths"),
            ("subj-applied-math", "Applied Maths"),
            ("subj-physics", "Physics"),
            ("subj-ict", "ICT"),
        ):
            vis = get_subject_visual(sid, label, self._theme)
            col = QVBoxLayout()
            lbl = QLabel(label)
            lbl.setStyleSheet(f"font-size: 12px; font-weight: 700; color: {vis['text']};")
            spin = QSpinBox()
            spin.setRange(0, 50)
            spin.setValue(saved_dist.get(sid, 0))
            spin.valueChanged.connect(self._update_dist_total)
            col.addWidget(lbl)
            col.addWidget(spin)
            dist_row.addLayout(col)
            self._dist_spins[sid] = spin

        btn_col = QVBoxLayout()
        save_dist_btn = QPushButton("Save Target")
        save_dist_btn.setObjectName("secondaryButton")
        save_dist_btn.clicked.connect(self._save_target)
        gen_btn = QPushButton("Generate Smart Checklist")
        gen_btn.setObjectName("primaryButton")
        gen_btn.clicked.connect(self._generate_smart)
        btn_col.addWidget(save_dist_btn)
        btn_col.addWidget(gen_btn)
        dist_row.addLayout(btn_col)
        sl.addLayout(dist_row)

        # Manual add single question row
        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.pick_subject = QComboBox()
        for s in self.subjects_repo.list_all():
            self.pick_subject.addItem(s["name"], s["id"])
        self.pick_subject.currentIndexChanged.connect(self._reload_picker_questions)
        self.pick_year = QComboBox()
        for yr in reversed(PAST_PAPER_YEARS):
            self.pick_year.addItem(str(yr), yr)
        self.pick_year.currentIndexChanged.connect(self._reload_picker_questions)
        self.pick_question = QComboBox()
        self.pick_question.setMinimumWidth(240)
        add_q_btn = QPushButton("+ Add Question to Day")
        add_q_btn.setObjectName("secondaryButton")
        add_q_btn.clicked.connect(self._add_selected_question)
        add_row.addWidget(QLabel("Add from:"))
        add_row.addWidget(self.pick_subject)
        add_row.addWidget(self.pick_year)
        add_row.addWidget(self.pick_question, 1)
        add_row.addWidget(add_q_btn)
        sl.addLayout(add_row)
        self._root.addWidget(smart_card)

        # Checklist items container
        self.checklist_box = QVBoxLayout()
        self.checklist_box.setSpacing(10)
        self._root.addLayout(self.checklist_box)

        # History summary strip
        hist_card = QFrame()
        hist_card.setObjectName("card")
        hl = QVBoxLayout(hist_card)
        hl.setContentsMargins(20, 16, 20, 16)
        hl.setSpacing(8)
        ht = QLabel("Recent Daily Practice History")
        ht.setObjectName("sectionTitle")
        hl.addWidget(ht)
        self.history_row = QHBoxLayout()
        self.history_row.setSpacing(8)
        hl.addLayout(self.history_row)
        self._root.addWidget(hist_card)

        self._root.addStretch(1)
        scroll.setWidget(container)
        outer.addWidget(scroll)
        self._reload_picker_questions()

    def _update_dist_total(self) -> None:
        total = sum(sp.value() for sp in self._dist_spins.values())
        self.dist_total_lbl.setText(f"Total: {total} questions")

    def _shift_date(self, delta: int) -> None:
        d = date.fromisoformat(self._current_date) + timedelta(days=delta)
        self.date_edit.setDate(QDate(d.year, d.month, d.day))

    def _go_today(self) -> None:
        self.date_edit.setDate(QDate.currentDate())

    def _on_date_picked(self, qd: QDate) -> None:
        self._current_date = qd.toString("yyyy-MM-dd")
        self.refresh()

    def _save_target(self) -> None:
        dist = {sid: sp.value() for sid, sp in self._dist_spins.items()}
        target = self._target_spin.value()
        self.daily_repo.set_target_and_distribution(target, dist)
        self._show_notice(f"Saved daily target ({target}) and subject distribution.")
        self.refresh()
        self.data_changed.emit()

    def _generate_smart(self) -> None:
        dist = {sid: sp.value() for sid, sp in self._dist_spins.items()}
        total = sum(dist.values())
        if total <= 0:
            QMessageBox.information(self, "Distribution Empty", "Set at least 1 question across the subjects.")
            return
        self.daily_repo.set_target_and_distribution(self._target_spin.value(), dist)
        added = self.daily_repo.generate_smart_checklist(self._current_date, distribution=dist)
        if added == 0:
            self._show_notice(
                "No additional uncompleted questions found. Go to Papers → Past Paper Practice to initialize year slots (2010–2026) or add questions first."
            )
        else:
            self._show_notice(f"Added {added} question(s) across your selected subjects and past-paper years.")
        self.refresh()
        self.data_changed.emit()

    def _reload_picker_questions(self) -> None:
        sid = self.pick_subject.currentData()
        yr = self.pick_year.currentData()
        self.pick_question.clear()
        if not sid or not yr:
            return
        rows = self.questions_repo.list_questions(subject_id=sid, year=int(yr))
        for q in rows:
            t_lbl = q["question_type"].upper()
            title = q["title"] or f"Q{q['question_number']}"
            status = "✓ " if q["is_completed"] else ""
            self.pick_question.addItem(f"{status}{t_lbl} #{q['question_number']} — {title}", q["id"])

    def _add_selected_question(self) -> None:
        qid = self.pick_question.currentData()
        if not qid:
            QMessageBox.information(self, "No Question", "Initialize year slots or add questions in Papers → Past Paper Practice first.")
            return
        ok = self.daily_repo.add_question(self._current_date, qid)
        if ok:
            self._show_notice("Added question to this day's checklist.")
        else:
            self._show_notice("That question is already on this day's checklist.")
        self.refresh()

    def _show_notice(self, message: str) -> None:
        self.notice_lbl.setText(message)
        self.notice_lbl.setVisible(True)

    def _clear_layout(self, target) -> None:
        while target.count():
            item = target.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def refresh(self) -> None:
        self.title_lbl.setText(self.translator.t("daily_practice_title"))
        self._update_dist_total()
        items = self.daily_repo.list_for_date(self._current_date)
        completed = sum(1 for i in items if int(i["daily_completed"]))
        target = self.daily_repo.get_target()
        denom = max(len(items), target) if items else target
        remaining = max(0, denom - completed)

        self.prog_title.setText(f"{completed} / {denom} Completed  ·  {self._current_date}")
        self.prog_remain.setText(f"{remaining} remaining" if remaining else "Daily target reached!")
        self.progress_bar.set_progress(completed, denom, "#2563EB")

        # Subject breakdown chips inside progress card
        self._clear_layout(self.subject_chip_row)
        counts: dict[str, list[int]] = {}
        for i in items:
            sid = str(i.get("subject_id") or "")
            bucket = counts.setdefault(sid, [0, 0])
            bucket[1] += 1
            if int(i["daily_completed"]):
                bucket[0] += 1
        for sid, label in (
            ("subj-pure-math", "Pure Maths"),
            ("subj-applied-math", "Applied Maths"),
            ("subj-physics", "Physics"),
            ("subj-ict", "ICT"),
        ):
            done_s, tot_s = counts.get(sid, [0, 0])
            vis = get_subject_visual(sid, label, self._theme)
            chip = QLabel(f"{label}: {done_s}/{tot_s}")
            chip.setStyleSheet(
                f"background-color: {vis['soft']}; color: {vis['text']}; "
                f"border: 1px solid {vis['border']}; border-radius: 10px; "
                f"padding: 4px 10px; font-size: 11px; font-weight: 700;"
            )
            self.subject_chip_row.addWidget(chip)
        self.subject_chip_row.addStretch(1)

        # Render Practice Analysis (Done vs Remaining by Subject & Year)
        analysis = self.questions_repo.get_practice_analysis(self._current_date)
        totals = analysis["totals"]
        self.analysis_summary_lbl.setText(
            f"{totals['completed']} done · {totals['remaining']} remaining ({totals['pct']}%) · {totals['active_papers']} paper(s)"
        )
        self._clear_layout(self.analysis_subject_row)
        for s_row in analysis["by_subject"]:
            vis = get_subject_visual(s_row["subject_id"], s_row["short"], self._theme)
            sc = QFrame()
            sc.setStyleSheet(
                f"background-color: {vis['soft']}; border: 1px solid {vis['border']}; border-radius: 10px;"
            )
            scl = QVBoxLayout(sc)
            scl.setContentsMargins(10, 8, 10, 8)
            scl.setSpacing(4)
            s_lbl = QLabel(f"<b>{s_row['short']}</b> ({s_row['pct']}%)")
            s_lbl.setStyleSheet(f"color: {vis['text']}; border: none; font-size: 12px;")
            s_sub = QLabel(f"{s_row['completed']}/{s_row['total']} · {s_row['remaining']} left")
            s_sub.setStyleSheet(f"color: {vis['text']}; border: none; font-size: 11px;")
            scl.addWidget(s_lbl)
            scl.addWidget(s_sub)
            self.analysis_subject_row.addWidget(sc, 1)

        self._clear_layout(self.analysis_years_box)
        year_rows = analysis["by_paper_year"]
        if not year_rows:
            no_a = QLabel(
                "No past-paper questions tracked yet. Tick boxes in Papers Library → Past Paper Practice to see year-wise analysis here."
            )
            no_a.setObjectName("mutedText")
            no_a.setWordWrap(True)
            self.analysis_years_box.addWidget(no_a)
        else:
            for yr_row in year_rows[:10]:
                vis = get_subject_visual(yr_row["subject_id"], yr_row["subject_name"], self._theme)
                rf = QFrame()
                rf.setStyleSheet(
                    f"background-color: {'#1F2937' if self._theme == 'dark' else '#F8FAFC'}; "
                    f"border: 1px solid {vis['border']}; border-left: 4px solid {vis['color']}; border-radius: 10px;"
                )
                rl = QVBoxLayout(rf)
                rl.setContentsMargins(12, 8, 12, 8)
                rl.setSpacing(4)

                top_r = QHBoxLayout()
                today_tag = "  [Today's Set]" if yr_row["in_selected_date"] else ""
                title_r = QLabel(
                    f"<b>{yr_row['subject_name']} · {yr_row['year']} · {yr_row['question_type'].upper()}</b>{today_tag}"
                )
                title_r.setStyleSheet(f"color: {vis['text']}; border: none; font-size: 12px;")
                stats_r = QLabel(
                    f"{yr_row['completed_count']}/{yr_row['target_count']} done ({yr_row['pct']}%)  ·  {yr_row['remaining_count']} remaining"
                )
                stats_r.setStyleSheet("border: none; font-size: 11px; font-weight: 700;")
                top_r.addWidget(title_r)
                top_r.addStretch(1)
                top_r.addWidget(stats_r)
                rl.addLayout(top_r)

                pbar = AnimatedProgressBar(height=7)
                pbar.set_theme(self._theme)
                pbar.set_progress(yr_row["completed_count"], yr_row["target_count"], vis["color"])
                rl.addWidget(pbar)

                rem_nums = yr_row["remaining_numbers"]
                if rem_nums:
                    preview = ", ".join(f"Q{n}" for n in rem_nums[:12])
                    if len(rem_nums) > 12:
                        preview += f" (+{len(rem_nums) - 12} more)"
                    rem_lbl = QLabel(f"Remaining: {preview}")
                else:
                    rem_lbl = QLabel("All questions completed!")
                rem_lbl.setStyleSheet("border: none; font-size: 11px;")
                rem_lbl.setObjectName("mutedText")
                rem_lbl.setWordWrap(True)
                rl.addWidget(rem_lbl)
                self.analysis_years_box.addWidget(rf)

        # Checklist rows
        self._clear_layout(self.checklist_box)
        if not items:
            empty_card = QFrame()
            empty_card.setObjectName("card")
            el = QVBoxLayout(empty_card)
            el.setContentsMargins(24, 28, 24, 28)
            msg = QLabel(
                f"No questions queued for {self._current_date}.\n"
                "Click 'Generate Smart Checklist' above (after initializing year slots in Papers → Past Paper Practice) "
                "or pick specific questions to start practicing."
            )
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            msg.setWordWrap(True)
            msg.setObjectName("mutedText")
            el.addWidget(msg)
            self.checklist_box.addWidget(empty_card)
        else:
            for item in items:
                self.checklist_box.addWidget(self._build_item_card(item))

        # Recent history quick-jump buttons
        self._clear_layout(self.history_row)
        history = self.daily_repo.list_history_dates(limit=10)
        if not history:
            no_h = QLabel("History will appear automatically as you create daily checklists.")
            no_h.setObjectName("mutedText")
            self.history_row.addWidget(no_h)
        else:
            for h in history:
                h_date = str(h["practice_date"])
                btn = QPushButton(f"{h_date}\n{h['completed']}/{h['total']}")
                btn.setObjectName("viewPill")
                btn.setProperty("active", "true" if h_date == self._current_date else "false")
                btn.clicked.connect(lambda _=False, d_str=h_date: self.date_edit.setDate(QDate.fromString(d_str, "yyyy-MM-dd")))
                self.history_row.addWidget(btn)
        self.history_row.addStretch(1)
        self._reload_picker_questions()

    def _build_item_card(self, item: dict) -> QFrame:
        vis = get_subject_visual(item.get("subject_id"), item.get("subject_name", ""), self._theme)
        card = QFrame()
        card.setObjectName("questionCard")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)

        chk = QCheckBox()
        chk.setChecked(bool(item["daily_completed"]))
        item_id = str(item["item_id"])
        chk.toggled.connect(lambda checked, iid=item_id: self._toggle_item(iid, checked))
        top.addWidget(chk)

        badge = QLabel(f"{vis['short']} · {item['year']} · {item['question_type'].upper()} #{item['question_number']}")
        badge.setStyleSheet(
            f"background-color: {vis['soft']}; color: {vis['text']}; "
            f"border: 1px solid {vis['border']}; border-radius: 10px; "
            f"padding: 3px 10px; font-size: 11px; font-weight: 700;"
        )
        top.addWidget(badge)

        title_text = item.get("title") or f"{item['year']} Question #{item['question_number']}"
        title_lbl = QLabel(f"<b>{title_text}</b>")
        title_lbl.setWordWrap(True)
        top.addWidget(title_lbl, 1)

        if item.get("pdf_path"):
            p_btn = QPushButton("Open PDF")
            p_btn.setObjectName("secondaryButton")
            p_btn.clicked.connect(lambda _=False, path=item["pdf_path"]: self._open_attachment(path))
            top.addWidget(p_btn)
        if item.get("image_path"):
            i_btn = QPushButton("Open Image")
            i_btn.setObjectName("secondaryButton")
            i_btn.clicked.connect(lambda _=False, path=item["image_path"]: self._open_attachment(path))
            top.addWidget(i_btn)

        qid = str(item["id"])
        if item.get("correct_answer") or item.get("explanation"):
            ans_btn = QPushButton("Hide Answer" if qid in self._revealed_ids else "Show Answer")
            ans_btn.setObjectName("secondaryButton")
            ans_btn.clicked.connect(lambda _=False, q_id=qid: self._toggle_reveal(q_id))
            top.addWidget(ans_btn)

        rm_btn = QPushButton("Remove")
        rm_btn.setObjectName("dangerButton")
        rm_btn.clicked.connect(lambda _=False, iid=item_id: self._remove_item(iid))
        top.addWidget(rm_btn)
        outer.addLayout(top)

        if item.get("question_text"):
            qt = QLabel(str(item["question_text"]))
            qt.setWordWrap(True)
            qt.setObjectName("mutedText")
            outer.addWidget(qt)

        if item["question_type"] == "mcq":
            mcq_row = QHBoxLayout()
            mcq_row.setSpacing(8)
            sel = str(item.get("selected_answer") or "").upper()
            for opt in ("A", "B", "C", "D"):
                opt_text = item.get(f"option_{opt.lower()}", "")
                btn = QPushButton(f"{opt}: {opt_text}" if opt_text else opt)
                btn.setObjectName("mcqOption")
                btn.setProperty("selected", "true" if sel == opt else "false")
                btn.clicked.connect(lambda _=False, q_id=qid, c=opt: self._pick_mcq(q_id, c))
                mcq_row.addWidget(btn)
            mcq_row.addStretch(1)
            outer.addLayout(mcq_row)

        if qid in self._revealed_ids and (item.get("correct_answer") or item.get("explanation")):
            ans_box = QLabel(
                f"<b>Answer:</b> {item.get('correct_answer') or '—'}<br>"
                f"<b>Explanation:</b> {item.get('explanation') or '—'}"
            )
            ans_box.setWordWrap(True)
            ans_box.setObjectName("subtlePanel")
            ans_box.setContentsMargins(10, 8, 10, 8)
            outer.addWidget(ans_box)

        return card

    def _toggle_item(self, item_id: str, checked: bool) -> None:
        self.daily_repo.set_item_completed(item_id, checked)
        if checked:
            res = self.gamification.evaluate()
            if res["newly_unlocked"]:
                self._show_notice(f"Achievement unlocked: {', '.join(res['newly_unlocked'])}!")
            else:
                self._show_notice("Great work! Question saved as completed.")
        self.refresh()
        self.data_changed.emit()

    def _pick_mcq(self, question_id: str, choice: str) -> None:
        self.questions_repo.set_selected_answer(question_id, choice)
        self.refresh()

    def _toggle_reveal(self, question_id: str) -> None:
        if question_id in self._revealed_ids:
            self._revealed_ids.discard(question_id)
        else:
            self._revealed_ids.add(question_id)
        self.refresh()

    def _remove_item(self, item_id: str) -> None:
        self.daily_repo.remove_item(item_id)
        self.refresh()
        self.data_changed.emit()

    def _open_attachment(self, file_path: str) -> None:
        try:
            self.pdf_service.open_file(file_path)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Open File", str(exc))
