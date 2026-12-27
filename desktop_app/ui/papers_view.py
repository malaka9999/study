"""Upgraded 3-Tab Papers Library: Full Past Papers (2010-2026), Teacher Papers & Past Paper Practice."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import (
    DEFAULT_SLOT_COUNTS,
    PAPER_STATUSES,
    PAST_PAPER_YEARS,
    QUESTION_TYPES_BY_SUBJECT,
    get_slot_count,
    get_subject_visual,
)
from database.repositories import PaperRepository, QuestionRepository, SubjectRepository
from i18n.translations import Translator
from services.csv_service import CsvService
from services.gamification_service import GamificationService
from services.pdf_service import PdfService, ScannedPdfCandidate, scan_pdf_folder


class AmbiguousPdfDialog(QDialog):
    """Minimal correction dialog shown ONLY for PDFs whose subject or category is unclear."""

    def __init__(self, items: list[ScannedPdfCandidate], subjects: list[dict], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Review {len(items)} Ambiguous PDF(s)")
        self.setMinimumSize(700, 360)
        self.items = items
        self._subject_combos: list[QComboBox] = []
        self._cat_combos: list[QComboBox] = []

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Unambiguous PDFs were added automatically. Please confirm only the files below:"))

        table = QTableWidget(len(items), 4)
        table.setHorizontalHeaderLabels(["File", "Reason", "Subject", "Category"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

        for i, item in enumerate(items):
            table.setItem(i, 0, QTableWidgetItem(item.relative_path))
            table.setItem(i, 1, QTableWidgetItem(", ".join(item.reasons)))

            sc = QComboBox()
            for s in subjects:
                sc.addItem(s["name"], s["id"])
            if item.subject_id:
                idx = sc.findData(item.subject_id)
                if idx >= 0:
                    sc.setCurrentIndex(idx)
            table.setCellWidget(i, 2, sc)
            self._subject_combos.append(sc)

            cc = QComboBox()
            cc.addItem("Past Paper", "past")
            cc.addItem("Teacher Paper", "teacher")
            if item.category == "teacher":
                cc.setCurrentIndex(1)
            table.setCellWidget(i, 3, cc)
            self._cat_combos.append(cc)

        layout.addWidget(table, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def resolved(self) -> list[tuple[ScannedPdfCandidate, str | None, str]]:
        return [
            (item, self._subject_combos[i].currentData(), str(self._cat_combos[i].currentData()))
            for i, item in enumerate(self.items)
        ]


class PaperDialog(QDialog):
    def __init__(
        self,
        category: str,
        subjects: list[dict],
        pdf_service: PdfService,
        paper: dict | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.category = category
        self.pdf_service = pdf_service
        self._pdf_path = paper.get("pdf_path", "") if paper else ""
        label = "Past Paper" if category == "past" else "Teacher Paper"
        self.setWindowTitle(f"Edit {label}" if paper else f"Add {label}")
        self.setMinimumWidth(480)

        layout = QFormLayout(self)
        self.subject_combo = QComboBox()
        self.subject_combo.addItem("General", "")
        for s in subjects:
            self.subject_combo.addItem(s["name"], s["id"])
        if paper and paper.get("subject_id"):
            idx = self.subject_combo.findData(paper["subject_id"])
            if idx >= 0:
                self.subject_combo.setCurrentIndex(idx)

        self.name_input = QLineEdit(paper["paper_name"] if paper else "")
        self.year_combo = QComboBox()
        for yr in reversed(PAST_PAPER_YEARS):
            self.year_combo.addItem(str(yr), yr)
        if paper and paper.get("year"):
            y_idx = self.year_combo.findData(int(paper["year"]))
            if y_idx >= 0:
                self.year_combo.setCurrentIndex(y_idx)

        self.number_input = QLineEdit(paper.get("paper_number", "") if paper else "")
        self.teacher_input = QLineEdit(paper.get("teacher_name", "") if paper else "")
        self.received_input = QLineEdit(paper.get("date_received", "") if paper else "")
        self.received_input.setPlaceholderText("YYYY-MM-DD")

        self.status_combo = QComboBox()
        self.status_combo.addItems(PAPER_STATUSES)
        if paper and paper.get("status"):
            self.status_combo.setCurrentText(paper["status"])

        self.marks_input = QLineEdit(
            "" if (not paper or paper.get("marks_obtained") is None) else str(paper["marks_obtained"])
        )
        self.notes_input = QTextEdit(paper.get("notes", "") if paper else "")
        self.notes_input.setMaximumHeight(80)

        pdf_row = QHBoxLayout()
        self.pdf_label = QLabel(Path(self._pdf_path).name if self._pdf_path else "No PDF attached")
        self.pdf_label.setWordWrap(True)
        browse_btn = QPushButton("Upload PDF")
        browse_btn.clicked.connect(self._browse_pdf)
        pdf_row.addWidget(self.pdf_label, 1)
        pdf_row.addWidget(browse_btn)

        layout.addRow("Subject", self.subject_combo)
        layout.addRow("Paper Name *", self.name_input)
        if category == "past":
            layout.addRow("Year (2010–2026)", self.year_combo)
            layout.addRow("Paper Number", self.number_input)
        else:
            layout.addRow("Teacher Name *", self.teacher_input)
            layout.addRow("Received Date", self.received_input)
        layout.addRow("Status", self.status_combo)
        layout.addRow("Marks Obtained", self.marks_input)
        layout.addRow("PDF Attachment", pdf_row)
        layout.addRow("Notes", self.notes_input)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _browse_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select PDF File", "", "PDF Files (*.pdf)")
        if not path:
            return
        try:
            stored = self.pdf_service.store_pdf(path, self.category)
            self._pdf_path = stored
            self.pdf_label.setText(Path(stored).name)
        except Exception as exc:
            QMessageBox.warning(self, "PDF Error", str(exc))

    def get_values(self) -> dict:
        return {
            "category": self.category,
            "subject_id": self.subject_combo.currentData(),
            "paper_name": self.name_input.text().strip(),
            "year": self.year_combo.currentData() if self.category == "past" else None,
            "paper_number": self.number_input.text().strip(),
            "teacher_name": self.teacher_input.text().strip(),
            "date_received": self.received_input.text().strip(),
            "pdf_path": self._pdf_path,
            "status": self.status_combo.currentText(),
            "marks_obtained": self.marks_input.text().strip() or None,
            "notes": self.notes_input.toPlainText().strip(),
        }


class QuestionDialog(QDialog):
    """Add or Edit a Past Paper Practice question (Short, MCQ, or Structured) with PDF/Image upload."""

    def __init__(
        self,
        subjects: list[dict],
        pdf_service: PdfService,
        default_subject_id: str,
        default_year: int,
        default_type: str,
        question: dict | None = None,
        next_number: int = 1,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.pdf_service = pdf_service
        self._pdf_path = question.get("pdf_path", "") if question else ""
        self._image_path = question.get("image_path", "") if question else ""
        self._question_id = question.get("id", "") if question else ""
        self.setWindowTitle("Edit Practice Question" if question else "Add Practice Question")
        self.setMinimumSize(540, 580)

        layout = QFormLayout(self)

        self.subject_combo = QComboBox()
        for s in subjects:
            self.subject_combo.addItem(s["name"], s["id"])
        target_sid = question.get("subject_id") if question else default_subject_id
        if target_sid:
            idx = self.subject_combo.findData(target_sid)
            if idx >= 0:
                self.subject_combo.setCurrentIndex(idx)

        self.year_combo = QComboBox()
        for yr in reversed(PAST_PAPER_YEARS):
            self.year_combo.addItem(str(yr), yr)
        target_yr = int(question["year"]) if question else int(default_year)
        y_idx = self.year_combo.findData(target_yr)
        if y_idx >= 0:
            self.year_combo.setCurrentIndex(y_idx)

        self.type_combo = QComboBox()
        self.subject_combo.currentIndexChanged.connect(self._sync_types)
        self._sync_types()
        target_type = question.get("question_type") if question else default_type
        t_idx = self.type_combo.findData(target_type)
        if t_idx >= 0:
            self.type_combo.setCurrentIndex(t_idx)
        self.type_combo.currentIndexChanged.connect(self._sync_mcq_visibility)

        self.num_spin = QSpinBox()
        self.num_spin.setRange(1, 200)
        self.num_spin.setValue(int(question["question_number"]) if question else max(1, next_number))

        self.title_input = QLineEdit(question.get("title", "") if question else "")
        self.title_input.setPlaceholderText("Optional short label (e.g. Kinematics graph)")

        self.text_input = QTextEdit(question.get("question_text", "") if question else "")
        self.text_input.setMaximumHeight(85)
        self.text_input.setPlaceholderText("Paste your own question text here (Sinhala or English)...")

        self.opt_a = QLineEdit(question.get("option_a", "") if question else "")
        self.opt_b = QLineEdit(question.get("option_b", "") if question else "")
        self.opt_c = QLineEdit(question.get("option_c", "") if question else "")
        self.opt_d = QLineEdit(question.get("option_d", "") if question else "")

        self.answer_combo = QComboBox()
        self.answer_combo.setEditable(True)
        self.answer_combo.addItems(["", "A", "B", "C", "D"])
        if question and question.get("correct_answer"):
            self.answer_combo.setCurrentText(str(question["correct_answer"]))

        self.explanation_input = QTextEdit(question.get("explanation", "") if question else "")
        self.explanation_input.setMaximumHeight(75)
        self.explanation_input.setPlaceholderText("Marking scheme hint or working steps...")

        self.notes_input = QLineEdit(question.get("notes", "") if question else "")
        self.completed_chk = QCheckBox("Mark as completed")
        self.completed_chk.setChecked(bool(question["is_completed"]) if question else False)

        # PDF attachment picker
        pdf_row = QHBoxLayout()
        self.pdf_lbl = QLabel(Path(self._pdf_path).name if self._pdf_path else "No PDF attached")
        pdf_btn = QPushButton("Upload PDF")
        pdf_btn.clicked.connect(self._browse_pdf)
        pdf_row.addWidget(self.pdf_lbl, 1)
        pdf_row.addWidget(pdf_btn)

        # Image attachment picker
        img_row = QHBoxLayout()
        self.img_lbl = QLabel(Path(self._image_path).name if self._image_path else "No image attached")
        img_btn = QPushButton("Upload Image")
        img_btn.clicked.connect(self._browse_image)
        img_row.addWidget(self.img_lbl, 1)
        img_row.addWidget(img_btn)

        layout.addRow("Subject", self.subject_combo)
        layout.addRow("Year (2010–2026)", self.year_combo)
        layout.addRow("Question Type", self.type_combo)
        layout.addRow("Question #", self.num_spin)
        layout.addRow("Title", self.title_input)
        layout.addRow("Question Text", self.text_input)
        self._opt_rows = [
            ("Option A", self.opt_a),
            ("Option B", self.opt_b),
            ("Option C", self.opt_c),
            ("Option D", self.opt_d),
        ]
        for lbl_txt, widget in self._opt_rows:
            layout.addRow(lbl_txt, widget)
        layout.addRow("Correct Answer", self.answer_combo)
        layout.addRow("Explanation", self.explanation_input)
        layout.addRow("PDF Attachment", pdf_row)
        layout.addRow("Image Attachment", img_row)
        layout.addRow("Notes", self.notes_input)
        layout.addRow("", self.completed_chk)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

        self._form = layout
        self._sync_mcq_visibility()

    def _sync_types(self) -> None:
        sid = str(self.subject_combo.currentData() or "")
        current = self.type_combo.currentData()
        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        types = QUESTION_TYPES_BY_SUBJECT.get(
            sid, [("short", "Short Questions"), ("mcq", "MCQ"), ("structured", "Structured Questions")]
        )
        for key, label in types:
            self.type_combo.addItem(label, key)
        if current:
            idx = self.type_combo.findData(current)
            if idx >= 0:
                self.type_combo.setCurrentIndex(idx)
        self.type_combo.blockSignals(False)

    def _sync_mcq_visibility(self) -> None:
        is_mcq = self.type_combo.currentData() == "mcq"
        for _lbl, widget in self._opt_rows:
            widget.setEnabled(is_mcq)

    def _browse_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Question PDF", "", "PDF Files (*.pdf)")
        if not path:
            return
        try:
            stored = self.pdf_service.store_attachment(path, kind="pdf")
            self._pdf_path = stored
            self.pdf_lbl.setText(Path(stored).name)
        except Exception as exc:
            QMessageBox.warning(self, "Attachment Error", str(exc))

    def _browse_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Question Image", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if not path:
            return
        try:
            stored = self.pdf_service.store_attachment(path, kind="image")
            self._image_path = stored
            self.img_lbl.setText(Path(stored).name)
        except Exception as exc:
            QMessageBox.warning(self, "Attachment Error", str(exc))

    def get_values(self) -> dict:
        qtype = str(self.type_combo.currentData() or "short")
        return {
            "id": self._question_id,
            "subject_id": str(self.subject_combo.currentData() or ""),
            "year": int(self.year_combo.currentData() or 2024),
            "question_type": qtype,
            "question_number": self.num_spin.value(),
            "title": self.title_input.text().strip(),
            "question_text": self.text_input.toPlainText().strip(),
            "option_a": self.opt_a.text().strip() if qtype == "mcq" else "",
            "option_b": self.opt_b.text().strip() if qtype == "mcq" else "",
            "option_c": self.opt_c.text().strip() if qtype == "mcq" else "",
            "option_d": self.opt_d.text().strip() if qtype == "mcq" else "",
            "correct_answer": self.answer_combo.currentText().strip(),
            "explanation": self.explanation_input.toPlainText().strip(),
            "pdf_path": self._pdf_path,
            "image_path": self._image_path,
            "is_completed": 1 if self.completed_chk.isChecked() else 0,
            "notes": self.notes_input.text().strip(),
        }


class PapersView(QWidget):
    data_changed = Signal()

    def __init__(
        self,
        papers_repo: PaperRepository,
        subjects_repo: SubjectRepository,
        pdf_service: PdfService,
        translator: Translator,
        questions_repo: QuestionRepository | None = None,
        csv_service: CsvService | None = None,
        gamification: GamificationService | None = None,
    ) -> None:
        super().__init__()
        self.papers_repo = papers_repo
        self.subjects_repo = subjects_repo
        self.pdf_service = pdf_service
        self.translator = translator
        self.questions_repo = questions_repo or QuestionRepository(papers_repo.db)
        self.csv_service = csv_service or CsvService(papers_repo.db)
        self.gamification = gamification or GamificationService(papers_repo.db)

        self._theme = "light"
        self._past_items: list[dict] = []
        self._teacher_items: list[dict] = []
        self._practice_subject_id = "subj-pure-math"
        self._practice_year = 2024
        self._practice_type = "short"
        self._practice_revealed: set[str] = set()
        self._subject_btns: dict[str, QPushButton] = {}
        self._year_btns: dict[int, QPushButton] = {}
        self._type_btns: dict[str, QPushButton] = {}
        self._build_ui()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self._style_practice_subject_buttons()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        # Header
        header = QHBoxLayout()
        self.title_lbl = QLabel(self.translator.t("nav_papers"))
        self.title_lbl.setObjectName("pageTitle")
        header.addWidget(self.title_lbl)
        header.addStretch(1)

        scan_btn = QPushButton("Scan PDF Folder")
        scan_btn.setObjectName("secondaryButton")
        scan_btn.clicked.connect(self._scan_folder)
        header.addWidget(scan_btn)

        add_btn = QPushButton("Add Paper")
        add_btn.setObjectName("primaryButton")
        add_btn.clicked.connect(self._add_paper)
        header.addWidget(add_btn)
        layout.addLayout(header)

        # Milestone notice banner
        self.notice_lbl = QLabel("")
        self.notice_lbl.setObjectName("subtlePanel")
        self.notice_lbl.setWordWrap(True)
        self.notice_lbl.setVisible(False)
        self.notice_lbl.setContentsMargins(14, 9, 14, 9)
        layout.addWidget(self.notice_lbl)

        # 3-Tab Library
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_full_past_tab(), self.translator.t("full_past_papers"))
        self.tabs.addTab(self._build_teacher_tab(), self.translator.t("teacher_papers"))
        self.tabs.addTab(self._build_practice_tab(), self.translator.t("practice_papers"))
        self.tabs.currentChanged.connect(lambda _idx: self.refresh())
        layout.addWidget(self.tabs, 1)

    def _build_full_past_tab(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(12, 12, 12, 12)
        vl.setSpacing(10)

        filters = QHBoxLayout()
        self.past_search = QLineEdit()
        self.past_search.setPlaceholderText("Search full past papers...")
        self.past_search.textChanged.connect(self.refresh)
        self.past_subject = QComboBox()
        self.past_subject.addItem("All Subjects", "")
        for s in self.subjects_repo.list_all():
            self.past_subject.addItem(s["name"], s["id"])
        self.past_subject.currentIndexChanged.connect(self.refresh)
        self.past_year = QComboBox()
        self.past_year.addItem("All Years (2010–2026)", None)
        for yr in reversed(PAST_PAPER_YEARS):
            self.past_year.addItem(str(yr), yr)
        self.past_year.currentIndexChanged.connect(self.refresh)
        self.past_status = QComboBox()
        self.past_status.addItems(["All"] + PAPER_STATUSES)
        self.past_status.currentIndexChanged.connect(self.refresh)

        filters.addWidget(self.past_search, 1)
        filters.addWidget(self.past_subject)
        filters.addWidget(self.past_year)
        filters.addWidget(self.past_status)
        vl.addLayout(filters)

        self.past_table = QTableWidget(0, 7)
        self.past_table.setHorizontalHeaderLabels(["Year", "Paper Name", "Number", "Subject", "PDF", "Status", "Marks"])
        self.past_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.past_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.past_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        vl.addWidget(self.past_table, 1)

        actions = self._build_paper_actions("past")
        vl.addLayout(actions)
        return page

    def _build_teacher_tab(self) -> QWidget:
        page = QWidget()
        vl = QVBoxLayout(page)
        vl.setContentsMargins(12, 12, 12, 12)
        vl.setSpacing(10)

        filters = QHBoxLayout()
        self.teacher_search = QLineEdit()
        self.teacher_search.setPlaceholderText("Search by paper name or teacher...")
        self.teacher_search.textChanged.connect(self.refresh)
        self.teacher_subject = QComboBox()
        self.teacher_subject.addItem("All Subjects", "")
        for s in self.subjects_repo.list_all():
            self.teacher_subject.addItem(s["name"], s["id"])
        self.teacher_subject.currentIndexChanged.connect(self.refresh)
        self.teacher_status = QComboBox()
        self.teacher_status.addItems(["All"] + PAPER_STATUSES)
        self.teacher_status.currentIndexChanged.connect(self.refresh)

        filters.addWidget(self.teacher_search, 1)
        filters.addWidget(self.teacher_subject)
        filters.addWidget(self.teacher_status)
        vl.addLayout(filters)

        self.teacher_table = QTableWidget(0, 7)
        self.teacher_table.setHorizontalHeaderLabels(
            ["Received", "Paper Name", "Teacher", "Subject", "PDF", "Status", "Marks"]
        )
        self.teacher_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.teacher_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.teacher_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        vl.addWidget(self.teacher_table, 1)

        actions = self._build_paper_actions("teacher")
        vl.addLayout(actions)
        return page

    def _build_paper_actions(self, category: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addStretch(1)
        open_btn = QPushButton("Open PDF")
        open_btn.setObjectName("secondaryButton")
        open_btn.clicked.connect(lambda: self._open_pdf(category))
        dl_btn = QPushButton("Download / Save Copy")
        dl_btn.setObjectName("secondaryButton")
        dl_btn.clicked.connect(lambda: self._download_pdf(category))
        edit_btn = QPushButton(self.translator.t("edit"))
        edit_btn.setObjectName("secondaryButton")
        edit_btn.clicked.connect(lambda: self._edit_paper(category))
        del_btn = QPushButton(self.translator.t("delete"))
        del_btn.setObjectName("dangerButton")
        del_btn.clicked.connect(lambda: self._delete_paper(category))
        row.addWidget(open_btn)
        row.addWidget(dl_btn)
        row.addWidget(edit_btn)
        row.addWidget(del_btn)
        return row

    def _build_practice_tab(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        vl = QVBoxLayout(container)
        vl.setContentsMargins(12, 12, 12, 16)
        vl.setSpacing(12)

        # 1. Subject-wise color selector bar (Pure Blue / Applied Purple / Physics Teal / ICT Orange)
        subj_card = QFrame()
        subj_card.setObjectName("card")
        sl = QVBoxLayout(subj_card)
        sl.setContentsMargins(16, 12, 16, 12)
        sl.setSpacing(10)

        subj_bar = QHBoxLayout()
        subj_bar.setSpacing(8)
        lbl_s = QLabel("1. Subject:")
        lbl_s.setObjectName("mutedText")
        subj_bar.addWidget(lbl_s)
        for sid, label in (
            ("subj-pure-math", "Pure Maths"),
            ("subj-applied-math", "Applied Maths"),
            ("subj-physics", "Physics"),
            ("subj-ict", "ICT"),
        ):
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, s_id=sid: self._select_practice_subject(s_id))
            self._subject_btns[sid] = btn
            subj_bar.addWidget(btn)
        subj_bar.addStretch(1)
        self.practice_stats_lbl = QLabel("0 / 0 completed")
        self.practice_stats_lbl.setObjectName("statusBadge")
        subj_bar.addWidget(self.practice_stats_lbl)
        sl.addLayout(subj_bar)

        # 2. Easy One-Click Year Selector Grid (2026 down to 2010)
        yr_lbl = QLabel("2. Select Year (2010–2026):")
        yr_lbl.setObjectName("mutedText")
        sl.addWidget(yr_lbl)

        yr_grid = QGridLayout()
        yr_grid.setSpacing(6)
        years_desc = list(reversed(PAST_PAPER_YEARS))
        for idx, yr in enumerate(years_desc):
            btn = QPushButton(str(yr))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumHeight(40)
            btn.clicked.connect(lambda _=False, y=yr: self._select_practice_year(y))
            self._year_btns[yr] = btn
            yr_grid.addWidget(btn, idx // 9, idx % 9)
        sl.addLayout(yr_grid)

        # 3. Question Type Selection Pills (Short=10 / Structured=4 / MCQ=50)
        type_row = QHBoxLayout()
        type_row.setSpacing(8)
        t_lbl = QLabel("3. Question Type:")
        t_lbl.setObjectName("mutedText")
        type_row.addWidget(t_lbl)
        self.type_btns_layout = QHBoxLayout()
        self.type_btns_layout.setSpacing(8)
        type_row.addLayout(self.type_btns_layout)
        type_row.addStretch(1)

        # Kept hidden combos for compatibility with CSV/modal helpers
        self.prac_year = QComboBox()
        for yr in reversed(PAST_PAPER_YEARS):
            self.prac_year.addItem(str(yr), yr)
        self.prac_year.setVisible(False)
        self.prac_type = QComboBox()
        self.prac_type.setVisible(False)

        sl.addLayout(type_row)
        vl.addWidget(subj_card)

        # 4. Numbered Tick Box Grid Card (50 MCQ / 10 Short / 4 Structured)
        self.box_card = QFrame()
        self.box_card.setObjectName("card")
        bcl = QVBoxLayout(self.box_card)
        bcl.setContentsMargins(16, 14, 16, 14)
        bcl.setSpacing(10)

        box_hdr = QHBoxLayout()
        self.box_title_lbl = QLabel("Questions")
        self.box_title_lbl.setObjectName("sectionTitle")
        self.box_remain_lbl = QLabel("0 remaining")
        self.box_remain_lbl.setObjectName("mutedText")
        tick_all_btn = QPushButton("Tick All")
        tick_all_btn.setObjectName("secondaryButton")
        tick_all_btn.clicked.connect(lambda: self._bulk_tick(True))
        clear_all_btn = QPushButton("Clear All")
        clear_all_btn.setObjectName("secondaryButton")
        clear_all_btn.clicked.connect(lambda: self._bulk_tick(False))
        box_hdr.addWidget(self.box_title_lbl)
        box_hdr.addStretch(1)
        box_hdr.addWidget(self.box_remain_lbl)
        box_hdr.addWidget(tick_all_btn)
        box_hdr.addWidget(clear_all_btn)
        bcl.addLayout(box_hdr)

        from ui.charts import AnimatedProgressBar
        self.box_progress = AnimatedProgressBar(height=10)
        bcl.addWidget(self.box_progress)

        self.box_grid = QGridLayout()
        self.box_grid.setSpacing(8)
        bcl.addLayout(self.box_grid)

        hint_lbl = QLabel("Click any numbered box above to instantly tick or untick it as completed.")
        hint_lbl.setObjectName("mutedText")
        bcl.addWidget(hint_lbl)
        vl.addWidget(self.box_card)

        # Detailed Questions & CSV Toolbar
        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        self.prac_search = QLineEdit()
        self.prac_search.setPlaceholderText("Search detailed questions or notes...")
        self.prac_search.textChanged.connect(self._render_practice_list)

        init_btn = QPushButton("Initialize Detailed Slots")
        init_btn.setObjectName("secondaryButton")
        init_btn.clicked.connect(self._init_slots)

        add_q_btn = QPushButton("+ Add Question Details")
        add_q_btn.setObjectName("primaryButton")
        add_q_btn.clicked.connect(self._add_question)

        imp_btn = QPushButton("Import CSV")
        imp_btn.setObjectName("secondaryButton")
        imp_btn.clicked.connect(self._import_questions_csv)

        exp_btn = QPushButton("Export CSV")
        exp_btn.setObjectName("secondaryButton")
        exp_btn.clicked.connect(self._export_questions_csv)

        tpl_btn = QPushButton("CSV Template")
        tpl_btn.setObjectName("presetButton")
        tpl_btn.clicked.connect(self._save_question_template)

        ctrl.addWidget(self.prac_search, 1)
        ctrl.addWidget(init_btn)
        ctrl.addWidget(add_q_btn)
        ctrl.addWidget(imp_btn)
        ctrl.addWidget(exp_btn)
        ctrl.addWidget(tpl_btn)
        vl.addLayout(ctrl)

        self.practice_list = QVBoxLayout()
        self.practice_list.setContentsMargins(0, 0, 0, 0)
        self.practice_list.setSpacing(10)
        vl.addLayout(self.practice_list)
        vl.addStretch(1)

        scroll.setWidget(container)
        outer.addWidget(scroll)

        self._sync_practice_types()
        self._style_practice_subject_buttons()
        return page

    def _style_practice_subject_buttons(self) -> None:
        for sid, btn in self._subject_btns.items():
            vis = get_subject_visual(sid, "", self._theme)
            active = sid == self._practice_subject_id
            if active:
                btn.setStyleSheet(
                    f"background-color: {vis['color']}; color: #FFFFFF; "
                    f"border: 1px solid {vis['color']}; border-radius: 10px; "
                    f"padding: 7px 14px; font-weight: 700;"
                )
            else:
                btn.setStyleSheet(
                    f"background-color: {vis['soft']}; color: {vis['text']}; "
                    f"border: 1px solid {vis['border']}; border-radius: 10px; "
                    f"padding: 7px 14px; font-weight: 600;"
                )

    def _style_year_buttons(self) -> None:
        vis = get_subject_visual(self._practice_subject_id, "", self._theme)
        summary = self.questions_repo.get_year_summary_map(self._practice_subject_id, self._practice_type)
        is_dark = self._theme == "dark"
        base_bg = "#121216" if is_dark else "#F8FAFC"
        base_fg = "#FAFAFA" if is_dark else "#1E293B"
        base_border = "#27272A" if is_dark else "#E2E8F0"
        for yr, btn in self._year_btns.items():
            done, target = summary.get(yr, (0, get_slot_count(self._practice_subject_id, self._practice_type)))
            btn.setText(f"{yr}\n{done}/{target}" if done > 0 else f"{yr}")
            active = yr == self._practice_year
            all_done = done >= target and target > 0
            if active:
                btn.setStyleSheet(
                    f"background-color: {vis['color']}; color: #FFFFFF; "
                    f"border: 2px solid {vis['color']}; border-radius: 10px; "
                    f"font-weight: 700; font-size: 12px; padding: 3px;"
                )
            elif all_done:
                btn.setStyleSheet(
                    f"background-color: {'#064E3B' if is_dark else '#ECFDF5'}; "
                    f"color: {'#6EE7B7' if is_dark else '#15803D'}; "
                    f"border: 1px solid #22C55E; border-radius: 10px; "
                    f"font-weight: 700; font-size: 11px; padding: 3px;"
                )
            elif done > 0:
                btn.setStyleSheet(
                    f"background-color: {vis['soft']}; color: {vis['text']}; "
                    f"border: 1px solid {vis['border']}; border-radius: 10px; "
                    f"font-weight: 700; font-size: 11px; padding: 3px;"
                )
            else:
                btn.setStyleSheet(
                    f"background-color: {base_bg}; color: {base_fg}; "
                    f"border: 1px solid {base_border}; border-radius: 10px; "
                    f"font-weight: 600; font-size: 12px; padding: 3px;"
                )

    def _rebuild_type_buttons(self) -> None:
        self._clear_layout(self.type_btns_layout)
        self._type_btns.clear()
        vis = get_subject_visual(self._practice_subject_id, "", self._theme)
        is_dark = self._theme == "dark"
        types = QUESTION_TYPES_BY_SUBJECT.get(self._practice_subject_id, [("short", "Short Questions")])
        for key, label in types:
            cnt = get_slot_count(self._practice_subject_id, key)
            btn = QPushButton(f"{label} ({cnt})")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            active = key == self._practice_type
            if active:
                btn.setStyleSheet(
                    f"background-color: {vis['color']}; color: #FFFFFF; "
                    f"border: 1px solid {vis['color']}; border-radius: 10px; "
                    f"padding: 7px 14px; font-weight: 700;"
                )
            else:
                btn.setStyleSheet(
                    f"background-color: {'#121216' if is_dark else '#F8FAFC'}; "
                    f"color: {'#FAFAFA' if is_dark else '#1E293B'}; "
                    f"border: 1px solid {'#27272A' if is_dark else '#CBD5E1'}; border-radius: 10px; "
                    f"padding: 7px 14px; font-weight: 600;"
                )
            btn.clicked.connect(lambda _=False, t_key=key: self._select_practice_type(t_key))
            self._type_btns[key] = btn
            self.type_btns_layout.addWidget(btn)

    def _select_practice_subject(self, subject_id: str) -> None:
        self._practice_subject_id = subject_id
        allowed = [k for k, _lbl in QUESTION_TYPES_BY_SUBJECT.get(subject_id, [("short", "Short Questions")])]
        if self._practice_type not in allowed:
            self._practice_type = allowed[0]
        self._sync_practice_types()
        self._style_practice_subject_buttons()
        self._render_practice_list()

    def _select_practice_year(self, year: int) -> None:
        self._practice_year = int(year)
        idx = self.prac_year.findData(self._practice_year)
        if idx >= 0:
            self.prac_year.setCurrentIndex(idx)
        self._render_practice_list()

    def _select_practice_type(self, qtype: str) -> None:
        self._practice_type = qtype
        idx = self.prac_type.findData(qtype)
        if idx >= 0:
            self.prac_type.setCurrentIndex(idx)
        self._render_practice_list()

    def _sync_practice_types(self) -> None:
        self.prac_type.blockSignals(True)
        self.prac_type.clear()
        for key, label in QUESTION_TYPES_BY_SUBJECT.get(self._practice_subject_id, [("short", "Short Questions")]):
            self.prac_type.addItem(label, key)
        idx = self.prac_type.findData(self._practice_type)
        if idx >= 0:
            self.prac_type.setCurrentIndex(idx)
        else:
            self._practice_type = str(self.prac_type.currentData() or "short")
        self.prac_type.blockSignals(False)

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
        self.title_lbl.setText(self.translator.t("nav_papers"))
        self.tabs.setTabText(0, self.translator.t("full_past_papers"))
        self.tabs.setTabText(1, self.translator.t("teacher_papers"))
        self.tabs.setTabText(2, self.translator.t("practice_papers"))

        # Tab 1: Full Past Papers
        p_year = self.past_year.currentData()
        self._past_items = self.papers_repo.list_papers(
            "past",
            subject_id=self.past_subject.currentData() or None,
            status=self.past_status.currentText(),
            search=self.past_search.text().strip(),
            year=int(p_year) if p_year is not None else None,
        )
        self.past_table.setRowCount(len(self._past_items))
        for i, p in enumerate(self._past_items):
            vis = get_subject_visual(p.get("subject_id"), p.get("subject_name", ""), self._theme)
            self.past_table.setItem(i, 0, QTableWidgetItem(str(p.get("year") or "—")))
            self.past_table.setItem(i, 1, QTableWidgetItem(p["paper_name"]))
            self.past_table.setItem(i, 2, QTableWidgetItem(p.get("paper_number") or "—"))
            subj_item = QTableWidgetItem(p.get("subject_name", "General"))
            subj_item.setForeground(QColor(vis["text"]))
            subj_item.setBackground(QColor(vis["soft"]))
            self.past_table.setItem(i, 3, subj_item)
            self.past_table.setItem(i, 4, QTableWidgetItem("Attached" if p.get("pdf_path") else "—"))
            self.past_table.setItem(i, 5, QTableWidgetItem(p["status"]))
            marks = "—" if p.get("marks_obtained") is None else f"{p['marks_obtained']}"
            self.past_table.setItem(i, 6, QTableWidgetItem(marks))

        # Tab 2: Teacher Papers
        self._teacher_items = self.papers_repo.list_papers(
            "teacher",
            subject_id=self.teacher_subject.currentData() or None,
            status=self.teacher_status.currentText(),
            search=self.teacher_search.text().strip(),
        )
        self.teacher_table.setRowCount(len(self._teacher_items))
        for i, p in enumerate(self._teacher_items):
            vis = get_subject_visual(p.get("subject_id"), p.get("subject_name", ""), self._theme)
            self.teacher_table.setItem(i, 0, QTableWidgetItem(p.get("date_received") or "—"))
            self.teacher_table.setItem(i, 1, QTableWidgetItem(p["paper_name"]))
            self.teacher_table.setItem(i, 2, QTableWidgetItem(p.get("teacher_name") or "—"))
            subj_item = QTableWidgetItem(p.get("subject_name", "General"))
            subj_item.setForeground(QColor(vis["text"]))
            subj_item.setBackground(QColor(vis["soft"]))
            self.teacher_table.setItem(i, 3, subj_item)
            self.teacher_table.setItem(i, 4, QTableWidgetItem("Attached" if p.get("pdf_path") else "—"))
            self.teacher_table.setItem(i, 5, QTableWidgetItem(p["status"]))
            marks = "—" if p.get("marks_obtained") is None else f"{p['marks_obtained']}"
            self.teacher_table.setItem(i, 6, QTableWidgetItem(marks))

        # Tab 3: Practice questions
        self._render_practice_list()

    def _render_practice_list(self) -> None:
        self._clear_layout(self.box_grid)
        self._clear_layout(self.practice_list)
        yr = int(self._practice_year)
        qtype = str(self._practice_type)
        search = self.prac_search.text().strip()
        vis = get_subject_visual(self._practice_subject_id, "", self._theme)
        is_dark = self._theme == "dark"

        self._style_year_buttons()
        self._rebuild_type_buttons()

        all_rows = self.questions_repo.list_questions(
            subject_id=self._practice_subject_id,
            year=yr,
            question_type=qtype,
        )
        by_num = {int(r["question_number"]): r for r in all_rows}
        default_cnt = get_slot_count(self._practice_subject_id, qtype)
        box_count = max(default_cnt, max(by_num.keys(), default=0))
        done_cnt = sum(1 for n in range(1, box_count + 1) if by_num.get(n) and int(by_num[n]["is_completed"]))
        rem_cnt = max(0, box_count - done_cnt)
        pct = round((done_cnt / box_count) * 100) if box_count else 0

        self.practice_stats_lbl.setText(f"{vis['short']} {yr}: {done_cnt} / {box_count} ({pct}%)")
        self.practice_stats_lbl.setStyleSheet(
            f"background-color: {vis['soft']}; color: {vis['text']}; "
            f"border: 1px solid {vis['border']}; border-radius: 10px; padding: 5px 12px; font-weight: 700;"
        )
        self.box_title_lbl.setText(f"{vis['short']} · {yr} · {qtype.upper()} — {done_cnt} / {box_count} Completed ({pct}%)")
        self.box_remain_lbl.setText(f"{rem_cnt} remaining" if rem_cnt else "All questions completed!")
        self.box_progress.set_theme(self._theme)
        self.box_progress.set_progress(done_cnt, box_count, vis["color"])

        # Numbered interactive boxes: 10 cols for MCQ (50), 5 cols for Short (10), 4 cols for Structured (4)
        cols = 10 if qtype == "mcq" else (4 if qtype == "structured" else 5)
        for n in range(1, box_count + 1):
            rec = by_num.get(n)
            checked = bool(rec and int(rec["is_completed"]))
            label = f"✓ {n}" if checked else str(n)
            if qtype == "structured":
                label = f"✓ Question {n}" if checked else f"Question {n}"
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumHeight(46 if qtype == "mcq" else 56)
            if checked:
                btn.setStyleSheet(
                    f"background-color: {vis['color']}; color: #FFFFFF; "
                    f"border: 2px solid {vis['color']}; border-radius: 10px; "
                    f"font-weight: 700; font-size: 13px;"
                )
            else:
                btn.setStyleSheet(
                    f"background-color: {'#121216' if is_dark else '#F8FAFC'}; "
                    f"color: {'#FAFAFA' if is_dark else '#1E293B'}; "
                    f"border: 1.5px solid {'#27272A' if is_dark else '#CBD5E1'}; border-radius: 10px; "
                    f"font-weight: 700; font-size: 13px;"
                )
            btn.setToolTip(
                f"{vis['short']} {yr} {qtype.upper()} Q{n} — {'Completed (click to untick)' if checked else 'Not done (click to tick)'}"
            )
            btn.clicked.connect(lambda _=False, num=n, cur=checked: self._toggle_box_number(num, not cur))
            self.box_grid.addWidget(btn, (n - 1) // cols, (n - 1) % cols)

        # Filtered detailed question cards (only rows with content or after initializing)
        rows = self.questions_repo.list_questions(
            subject_id=self._practice_subject_id,
            year=yr,
            question_type=qtype,
            search=search,
        )
        detailed_rows = [r for r in rows if r.get("title") or r.get("question_text") or r.get("pdf_path") or r.get("image_path") or r.get("correct_answer") or r.get("notes")]
        if detailed_rows or search:
            hdr = QLabel(f"Detailed Question Entries ({len(detailed_rows)})")
            hdr.setObjectName("sectionTitle")
            self.practice_list.addWidget(hdr)
            for q in (rows if search else detailed_rows):
                self.practice_list.addWidget(self._build_question_card(q, vis))

    def _toggle_box_number(self, number: int, checked: bool) -> None:
        self.questions_repo.toggle_number_slot(
            self._practice_subject_id,
            int(self._practice_year),
            str(self._practice_type),
            number,
            checked,
        )
        if checked:
            res = self.gamification.evaluate()
            if res["newly_unlocked"]:
                self._show_notice(f"Achievement unlocked: {', '.join(res['newly_unlocked'])}!")
        self._render_practice_list()
        self.data_changed.emit()

    def _bulk_tick(self, completed: bool) -> None:
        cnt = get_slot_count(self._practice_subject_id, self._practice_type)
        self.questions_repo.bulk_set_completed(
            self._practice_subject_id,
            int(self._practice_year),
            str(self._practice_type),
            cnt,
            completed,
        )
        self._show_notice(
            f"Marked all {cnt} questions for {self._practice_year} ({self._practice_type.upper()}) as {'completed' if completed else 'not done'}."
        )
        self._render_practice_list()
        self.data_changed.emit()

    def _build_question_card(self, q: dict, vis: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("questionCard")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(14, 10, 14, 10)
        outer.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(10)
        qid = str(q["id"])

        chk = QCheckBox()
        chk.setChecked(bool(q["is_completed"]))
        chk.toggled.connect(lambda checked, q_id=qid: self._toggle_question(q_id, checked))
        top.addWidget(chk)

        badge = QLabel(f"Q{q['question_number']}")
        badge.setStyleSheet(
            f"background-color: {vis['soft']}; color: {vis['text']}; "
            f"border: 1px solid {vis['border']}; border-radius: 8px; "
            f"padding: 3px 9px; font-weight: 700; font-size: 12px;"
        )
        top.addWidget(badge)

        display_title = q.get("title") or f"{vis['short']} {q['year']} {q['question_type'].upper()} #{q['question_number']}"
        title_lbl = QLabel(f"<b>{display_title}</b>")
        title_lbl.setWordWrap(True)
        top.addWidget(title_lbl, 1)

        if q.get("pdf_path"):
            pb = QPushButton("Open PDF")
            pb.setObjectName("secondaryButton")
            pb.clicked.connect(lambda _=False, p=q["pdf_path"]: self._open_attachment(p))
            top.addWidget(pb)
        if q.get("image_path"):
            ib = QPushButton("Image")
            ib.setObjectName("secondaryButton")
            ib.clicked.connect(lambda _=False, p=q["image_path"]: self._open_attachment(p))
            top.addWidget(ib)

        if q.get("correct_answer") or q.get("explanation"):
            ans_btn = QPushButton("Hide Answer" if qid in self._practice_revealed else "Show Answer")
            ans_btn.setObjectName("secondaryButton")
            ans_btn.clicked.connect(lambda _=False, q_id=qid: self._toggle_answer(q_id))
            top.addWidget(ans_btn)

        edit_btn = QPushButton("Edit")
        edit_btn.setObjectName("secondaryButton")
        edit_btn.clicked.connect(lambda _=False, rec=q: self._edit_question(rec))
        top.addWidget(edit_btn)

        del_btn = QPushButton("Delete")
        del_btn.setObjectName("dangerButton")
        del_btn.clicked.connect(lambda _=False, q_id=qid, t=display_title: self._delete_question(q_id, t))
        top.addWidget(del_btn)
        outer.addLayout(top)

        if q.get("question_text"):
            qt = QLabel(str(q["question_text"]))
            qt.setWordWrap(True)
            qt.setObjectName("mutedText")
            outer.addWidget(qt)

        if q["question_type"] == "mcq":
            mcq_row = QHBoxLayout()
            mcq_row.setSpacing(8)
            sel = str(q.get("selected_answer") or "").upper()
            for opt in ("A", "B", "C", "D"):
                opt_val = q.get(f"option_{opt.lower()}", "")
                btn = QPushButton(f"{opt}: {opt_val}" if opt_val else opt)
                btn.setObjectName("mcqOption")
                btn.setProperty("selected", "true" if sel == opt else "false")
                btn.clicked.connect(lambda _=False, q_id=qid, c=opt: self._pick_mcq(q_id, c))
                mcq_row.addWidget(btn)
            mcq_row.addStretch(1)
            outer.addLayout(mcq_row)

        if qid in self._practice_revealed and (q.get("correct_answer") or q.get("explanation")):
            ans = QLabel(
                f"<b>Correct Answer:</b> {q.get('correct_answer') or '—'}<br>"
                f"<b>Explanation:</b> {q.get('explanation') or '—'}"
            )
            ans.setWordWrap(True)
            ans.setObjectName("subtlePanel")
            ans.setContentsMargins(10, 8, 10, 8)
            outer.addWidget(ans)

        return card

    def _init_slots(self) -> None:
        yr = int(self.prac_year.currentData() or 2024)
        qtype = str(self.prac_type.currentData() or "short")
        count = DEFAULT_SLOT_COUNTS.get((self._practice_subject_id, qtype), 10)
        created = self.questions_repo.ensure_year_slots(self._practice_subject_id, yr, qtype, count)
        if created:
            self._show_notice(f"Created {created} blank {qtype.upper()} tracker slot(s) for {yr}.")
        else:
            self._show_notice(f"All {count} slots for {yr} already exist.")
        self._render_practice_list()
        self.data_changed.emit()

    def _add_question(self) -> None:
        yr = int(self.prac_year.currentData() or 2024)
        qtype = str(self.prac_type.currentData() or "short")
        existing = self.questions_repo.list_questions(
            subject_id=self._practice_subject_id, year=yr, question_type=qtype
        )
        next_num = max((int(r["question_number"]) for r in existing), default=0) + 1
        dlg = QuestionDialog(
            self.subjects_repo.list_all(),
            self.pdf_service,
            self._practice_subject_id,
            yr,
            qtype,
            next_number=next_num,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            self.questions_repo.upsert(vals)
            self._show_notice("Saved practice question.")
            self._render_practice_list()
            self.data_changed.emit()

    def _edit_question(self, q: dict) -> None:
        dlg = QuestionDialog(
            self.subjects_repo.list_all(),
            self.pdf_service,
            q.get("subject_id") or self._practice_subject_id,
            int(q["year"]),
            str(q["question_type"]),
            question=q,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            self.questions_repo.upsert(vals)
            self._show_notice("Updated practice question.")
            self._render_practice_list()
            self.data_changed.emit()

    def _toggle_question(self, question_id: str, checked: bool) -> None:
        self.questions_repo.set_completed(question_id, checked)
        if checked:
            res = self.gamification.evaluate()
            if res["newly_unlocked"]:
                self._show_notice(f"Achievement unlocked: {', '.join(res['newly_unlocked'])}!")
        self._render_practice_list()
        self.data_changed.emit()

    def _pick_mcq(self, question_id: str, choice: str) -> None:
        self.questions_repo.set_selected_answer(question_id, choice)
        self._render_practice_list()

    def _toggle_answer(self, question_id: str) -> None:
        if question_id in self._practice_revealed:
            self._practice_revealed.discard(question_id)
        else:
            self._practice_revealed.add(question_id)
        self._render_practice_list()

    def _delete_question(self, question_id: str, title: str) -> None:
        if QMessageBox.question(self, "Confirm Delete", f"Delete '{title}'?") == QMessageBox.StandardButton.Yes:
            self.questions_repo.delete(question_id)
            self._render_practice_list()
            self.data_changed.emit()

    def _open_attachment(self, file_path: str) -> None:
        try:
            self.pdf_service.open_file(file_path)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Open File", str(exc))

    def _import_questions_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Practice Questions CSV", "", "CSV Files (*.csv)")
        if not path:
            return
        try:
            preview = self.csv_service.preview_import("practice_questions", path)
            if preview.missing_columns:
                QMessageBox.warning(
                    self, "Missing Columns", f"Required columns missing: {', '.join(preview.missing_columns)}"
                )
                return
            summary = self.csv_service.apply_import(preview, mode="update")
            self._show_notice(
                f"CSV imported: {summary.inserted} added, {summary.updated} updated, "
                f"{summary.skipped_errors} error row(s) skipped."
            )
            self._render_practice_list()
            self.data_changed.emit()
        except Exception as exc:
            QMessageBox.warning(self, "CSV Import Error", str(exc))

    def _export_questions_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Practice Questions CSV", "practice_questions.csv", "CSV Files (*.csv)"
        )
        if not path:
            return
        try:
            count = self.csv_service.export_data("practice_questions", path)
            self._show_notice(f"Exported {count} question(s) to {Path(path).name} (UTF-8 BOM).")
        except Exception as exc:
            QMessageBox.warning(self, "CSV Export Error", str(exc))

    def _save_question_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Practice Question Template", "practice_questions_template.csv", "CSV Files (*.csv)"
        )
        if not path:
            return
        self.csv_service.write_sample_template("practice_questions", path)
        self._show_notice(f"Template saved to {Path(path).name}.")

    def _scan_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Papers Folder to Scan")
        if not folder:
            return
        subjects = self.subjects_repo.list_all()
        candidates = scan_pdf_folder(folder, subjects)
        if not candidates:
            QMessageBox.information(self, "Scan Complete", "No PDF files were found in the selected folder.")
            return

        auto_added = 0
        ambiguous: list[ScannedPdfCandidate] = []
        for item in candidates:
            if item.is_ambiguous:
                ambiguous.append(item)
                continue
            stored_path = self.pdf_service.store_pdf(item.source_path, item.category or "past")
            self.papers_repo.upsert(
                {
                    "category": item.category or "past",
                    "subject_id": item.subject_id,
                    "paper_name": item.paper_name,
                    "year": item.year,
                    "paper_number": item.paper_number,
                    "pdf_path": stored_path,
                    "status": "Not Started",
                }
            )
            auto_added += 1

        reviewed_added = 0
        if ambiguous:
            dlg = AmbiguousPdfDialog(ambiguous, subjects, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                for item, subj_id, cat in dlg.resolved():
                    stored_path = self.pdf_service.store_pdf(item.source_path, cat)
                    self.papers_repo.upsert(
                        {
                            "category": cat,
                            "subject_id": subj_id,
                            "paper_name": item.paper_name,
                            "year": item.year,
                            "paper_number": item.paper_number,
                            "pdf_path": stored_path,
                            "status": "Not Started",
                        }
                    )
                    reviewed_added += 1

        self.refresh()
        self.data_changed.emit()
        QMessageBox.information(
            self,
            "Folder Scan Complete",
            f"Automatically added: {auto_added}\nReviewed & added: {reviewed_added}",
        )

    def _selected_paper(self, category: str) -> dict | None:
        if category == "past":
            idx = self.past_table.currentRow()
            return self._past_items[idx] if 0 <= idx < len(self._past_items) else None
        idx = self.teacher_table.currentRow()
        return self._teacher_items[idx] if 0 <= idx < len(self._teacher_items) else None

    def _add_paper(self) -> None:
        if self.tabs.currentIndex() == 2:
            self._add_question()
            return
        cat = "past" if self.tabs.currentIndex() == 0 else "teacher"
        dlg = PaperDialog(cat, self.subjects_repo.list_all(), self.pdf_service, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            if not vals["paper_name"]:
                QMessageBox.warning(self, "Validation Error", "Paper name is required.")
                return
            self.papers_repo.upsert(vals)
            self.gamification.evaluate()
            self.refresh()
            self.data_changed.emit()

    def _edit_paper(self, category: str) -> None:
        paper = self._selected_paper(category)
        if not paper:
            return
        dlg = PaperDialog(paper["category"], self.subjects_repo.list_all(), self.pdf_service, paper=paper, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            if not vals["paper_name"]:
                QMessageBox.warning(self, "Validation Error", "Paper name is required.")
                return
            vals["id"] = paper["id"]
            self.papers_repo.upsert(vals)
            res = self.gamification.evaluate()
            if res["newly_unlocked"]:
                self._show_notice(f"Achievement unlocked: {', '.join(res['newly_unlocked'])}!")
            self.refresh()
            self.data_changed.emit()

    def _open_pdf(self, category: str) -> None:
        paper = self._selected_paper(category)
        if not paper:
            return
        try:
            self.pdf_service.open_pdf(paper.get("pdf_path", ""))
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Open PDF", str(exc))

    def _download_pdf(self, category: str) -> None:
        paper = self._selected_paper(category)
        if not paper or not paper.get("pdf_path"):
            QMessageBox.information(self, "No PDF", "No PDF is attached to the selected paper.")
            return
        src = Path(paper["pdf_path"])
        if not src.exists():
            QMessageBox.warning(self, "Missing File", "The attached PDF file could not be found on disk.")
            return
        dest, _ = QFileDialog.getSaveFileName(self, "Save Copy of PDF", src.name, "PDF Files (*.pdf)")
        if not dest:
            return
        try:
            shutil.copy2(src, dest)
            self._show_notice(f"Saved PDF copy to {Path(dest).name}.")
        except Exception as exc:
            QMessageBox.warning(self, "Save Failed", str(exc))

    def _delete_paper(self, category: str) -> None:
        paper = self._selected_paper(category)
        if not paper:
            return
        if QMessageBox.question(self, "Confirm Delete", f"Delete '{paper['paper_name']}'?") == QMessageBox.StandardButton.Yes:
            self.papers_repo.delete(paper["id"])
            self.refresh()
            self.data_changed.emit()
