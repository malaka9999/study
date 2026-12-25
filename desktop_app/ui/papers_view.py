"""Papers Management view with smart PDF folder scanning and strictly two categories."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import PAPER_STATUSES
from database.repositories import PaperRepository, SubjectRepository
from i18n.translations import Translator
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
        self.setMinimumWidth(460)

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
        self.year_input = QLineEdit(str(paper.get("year") or "") if paper else "")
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
        self.pdf_label = QLabel(self._pdf_path or "No PDF attached")
        self.pdf_label.setWordWrap(True)
        browse_btn = QPushButton("Attach PDF")
        browse_btn.clicked.connect(self._browse_pdf)
        pdf_row.addWidget(self.pdf_label, 1)
        pdf_row.addWidget(browse_btn)

        layout.addRow("Subject", self.subject_combo)
        layout.addRow("Paper Name *", self.name_input)
        if category == "past":
            layout.addRow("Year", self.year_input)
            layout.addRow("Paper Number", self.number_input)
        else:
            layout.addRow("Teacher Name *", self.teacher_input)
            layout.addRow("Date Received", self.received_input)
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
            self.pdf_label.setText(stored)
        except Exception as exc:
            QMessageBox.warning(self, "PDF Error", str(exc))

    def get_values(self) -> dict:
        return {
            "category": self.category,
            "subject_id": self.subject_combo.currentData(),
            "paper_name": self.name_input.text().strip(),
            "year": self.year_input.text().strip() or None,
            "paper_number": self.number_input.text().strip(),
            "teacher_name": self.teacher_input.text().strip(),
            "date_received": self.received_input.text().strip(),
            "pdf_path": self._pdf_path,
            "status": self.status_combo.currentText(),
            "marks_obtained": self.marks_input.text().strip() or None,
            "notes": self.notes_input.toPlainText().strip(),
        }


class PapersView(QWidget):
    def __init__(
        self,
        papers_repo: PaperRepository,
        subjects_repo: SubjectRepository,
        pdf_service: PdfService,
        translator: Translator,
    ) -> None:
        super().__init__()
        self.papers_repo = papers_repo
        self.subjects_repo = subjects_repo
        self.pdf_service = pdf_service
        self.translator = translator
        self._past_items: list[dict] = []
        self._teacher_items: list[dict] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        header = QHBoxLayout()
        self.title_lbl = QLabel(self.translator.t("nav_papers"))
        self.title_lbl.setObjectName("pageTitle")
        header.addWidget(self.title_lbl)
        header.addStretch(1)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(self.translator.t("search_papers"))
        self.search_input.setMinimumWidth(200)
        self.search_input.textChanged.connect(self.refresh)
        header.addWidget(self.search_input)

        self.status_filter = QComboBox()
        self.status_filter.addItems(["All"] + PAPER_STATUSES)
        self.status_filter.currentIndexChanged.connect(self.refresh)
        header.addWidget(self.status_filter)

        scan_btn = QPushButton("Scan PDF Folder")
        scan_btn.setObjectName("secondaryButton")
        scan_btn.clicked.connect(self._scan_folder)
        header.addWidget(scan_btn)

        add_btn = QPushButton("Add Paper")
        add_btn.setObjectName("primaryButton")
        add_btn.clicked.connect(self._add_paper)
        header.addWidget(add_btn)
        layout.addLayout(header)

        self.tabs = QTabWidget()
        self.past_table = QTableWidget(0, 6)
        self.past_table.setHorizontalHeaderLabels(["Year", "Paper Name", "Number", "Subject", "Status", "Marks"])
        self.past_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.past_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.past_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        self.teacher_table = QTableWidget(0, 6)
        self.teacher_table.setHorizontalHeaderLabels(["Received", "Paper Name", "Teacher", "Subject", "Status", "Marks"])
        self.teacher_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.teacher_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.teacher_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        self.tabs.addTab(self.past_table, self.translator.t("past_papers"))
        self.tabs.addTab(self.teacher_table, self.translator.t("teacher_papers"))
        layout.addWidget(self.tabs, 1)

        actions = QHBoxLayout()
        actions.addStretch(1)
        open_pdf_btn = QPushButton("Open Attached PDF")
        open_pdf_btn.setObjectName("secondaryButton")
        open_pdf_btn.clicked.connect(self._open_pdf)
        edit_btn = QPushButton(self.translator.t("edit"))
        edit_btn.setObjectName("secondaryButton")
        edit_btn.clicked.connect(self._edit_paper)
        del_btn = QPushButton(self.translator.t("delete"))
        del_btn.setObjectName("dangerButton")
        del_btn.clicked.connect(self._delete_paper)
        actions.addWidget(open_pdf_btn)
        actions.addWidget(edit_btn)
        actions.addWidget(del_btn)
        layout.addLayout(actions)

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
        QMessageBox.information(
            self,
            "Folder Scan Complete",
            f"Automatically added: {auto_added}\nReviewed & added: {reviewed_added}",
        )

    def _active_category(self) -> str:
        return "past" if self.tabs.currentIndex() == 0 else "teacher"

    def _selected_paper(self) -> dict | None:
        if self._active_category() == "past":
            idx = self.past_table.currentRow()
            return self._past_items[idx] if 0 <= idx < len(self._past_items) else None
        idx = self.teacher_table.currentRow()
        return self._teacher_items[idx] if 0 <= idx < len(self._teacher_items) else None

    def refresh(self) -> None:
        self.title_lbl.setText(self.translator.t("nav_papers"))
        self.tabs.setTabText(0, self.translator.t("past_papers"))
        self.tabs.setTabText(1, self.translator.t("teacher_papers"))
        search = self.search_input.text().strip()
        status = self.status_filter.currentText()

        self._past_items = self.papers_repo.list_papers("past", status=status, search=search)
        self.past_table.setRowCount(len(self._past_items))
        for i, p in enumerate(self._past_items):
            self.past_table.setItem(i, 0, QTableWidgetItem(str(p.get("year") or "—")))
            self.past_table.setItem(i, 1, QTableWidgetItem(p["paper_name"]))
            self.past_table.setItem(i, 2, QTableWidgetItem(p.get("paper_number") or "—"))
            self.past_table.setItem(i, 3, QTableWidgetItem(p.get("subject_name", "General")))
            self.past_table.setItem(i, 4, QTableWidgetItem(p["status"]))
            marks = "—" if p.get("marks_obtained") is None else f"{p['marks_obtained']}"
            self.past_table.setItem(i, 5, QTableWidgetItem(marks))

        self._teacher_items = self.papers_repo.list_papers("teacher", status=status, search=search)
        self.teacher_table.setRowCount(len(self._teacher_items))
        for i, p in enumerate(self._teacher_items):
            self.teacher_table.setItem(i, 0, QTableWidgetItem(p.get("date_received") or "—"))
            self.teacher_table.setItem(i, 1, QTableWidgetItem(p["paper_name"]))
            self.teacher_table.setItem(i, 2, QTableWidgetItem(p.get("teacher_name") or "—"))
            self.teacher_table.setItem(i, 3, QTableWidgetItem(p.get("subject_name", "General")))
            self.teacher_table.setItem(i, 4, QTableWidgetItem(p["status"]))
            marks = "—" if p.get("marks_obtained") is None else f"{p['marks_obtained']}"
            self.teacher_table.setItem(i, 5, QTableWidgetItem(marks))

    def _add_paper(self) -> None:
        cat = self._active_category()
        dlg = PaperDialog(cat, self.subjects_repo.list_all(), self.pdf_service, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            if not vals["paper_name"]:
                QMessageBox.warning(self, "Validation Error", "Paper name is required.")
                return
            self.papers_repo.upsert(vals)
            self.refresh()

    def _edit_paper(self) -> None:
        paper = self._selected_paper()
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
            self.refresh()

    def _open_pdf(self) -> None:
        paper = self._selected_paper()
        if not paper:
            return
        try:
            self.pdf_service.open_pdf(paper.get("pdf_path", ""))
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Open PDF", str(exc))

    def _delete_paper(self) -> None:
        paper = self._selected_paper()
        if not paper:
            return
        if QMessageBox.question(self, "Confirm Delete", f"Delete '{paper['paper_name']}'?") == QMessageBox.StandardButton.Yes:
            self.papers_repo.delete(paper["id"])
            self.refresh()
