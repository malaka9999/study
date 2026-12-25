"""Online Class Timetable view with browser launch and reminder controls."""

from __future__ import annotations

import webbrowser

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import DAYS_OF_WEEK
from database.repositories import ClassRepository, SubjectRepository
from i18n.translations import Translator


class ClassDialog(QDialog):
    def __init__(self, subjects: list[dict], cls: dict | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Online Class" if cls else "Add Online Class")
        self.setMinimumWidth(420)
        layout = QFormLayout(self)

        self.name_input = QLineEdit(cls["class_name"] if cls else "")
        self.subject_combo = QComboBox()
        self.subject_combo.addItem("General", "")
        for s in subjects:
            self.subject_combo.addItem(s["name"], s["id"])
        if cls and cls.get("subject_id"):
            idx = self.subject_combo.findData(cls["subject_id"])
            if idx >= 0:
                self.subject_combo.setCurrentIndex(idx)

        self.teacher_input = QLineEdit(cls.get("teacher_name", "") if cls else "")
        self.day_combo = QComboBox()
        self.day_combo.addItems(DAYS_OF_WEEK)
        if cls and cls.get("day_of_week"):
            self.day_combo.setCurrentText(cls["day_of_week"])

        self.start_input = QLineEdit(cls.get("start_time", "08:00") if cls else "08:00")
        self.end_input = QLineEdit(cls.get("end_time", "10:00") if cls else "10:00")
        self.url_input = QLineEdit(cls.get("meeting_url", "") if cls else "")
        self.url_input.setPlaceholderText("https://zoom.us/j/...")

        self.reminder_spin = QSpinBox()
        self.reminder_spin.setRange(0, 120)
        self.reminder_spin.setSuffix(" min before")
        self.reminder_spin.setValue(int(cls.get("reminder_minutes", 15)) if cls else 15)

        layout.addRow("Class Name *", self.name_input)
        layout.addRow("Subject", self.subject_combo)
        layout.addRow("Teacher Name", self.teacher_input)
        layout.addRow("Day", self.day_combo)
        layout.addRow("Start Time (HH:MM)", self.start_input)
        layout.addRow("End Time (HH:MM)", self.end_input)
        layout.addRow("Meeting URL", self.url_input)
        layout.addRow("Reminder", self.reminder_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def get_values(self) -> dict:
        return {
            "class_name": self.name_input.text().strip(),
            "subject_id": self.subject_combo.currentData(),
            "teacher_name": self.teacher_input.text().strip(),
            "day_of_week": self.day_combo.currentText(),
            "start_time": self.start_input.text().strip(),
            "end_time": self.end_input.text().strip(),
            "meeting_url": self.url_input.text().strip(),
            "reminder_minutes": self.reminder_spin.value(),
        }


class ClassesView(QWidget):
    def __init__(self, classes_repo: ClassRepository, subjects_repo: SubjectRepository, translator: Translator) -> None:
        super().__init__()
        self.classes_repo = classes_repo
        self.subjects_repo = subjects_repo
        self.translator = translator
        self._items: list[dict] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        header = QHBoxLayout()
        self.title_lbl = QLabel(self.translator.t("nav_classes"))
        self.title_lbl.setObjectName("pageTitle")
        header.addWidget(self.title_lbl)
        header.addStretch(1)

        add_btn = QPushButton("Add Class")
        add_btn.setObjectName("primaryButton")
        add_btn.clicked.connect(self._add_class)
        header.addWidget(add_btn)
        layout.addLayout(header)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Day", "Time", "Class Name", "Subject", "Teacher", "Reminder"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.addStretch(1)
        open_btn = QPushButton("Open Meeting URL")
        open_btn.setObjectName("primaryButton")
        open_btn.clicked.connect(self._open_url)
        edit_btn = QPushButton(self.translator.t("edit"))
        edit_btn.setObjectName("secondaryButton")
        edit_btn.clicked.connect(self._edit_class)
        del_btn = QPushButton(self.translator.t("delete"))
        del_btn.setObjectName("dangerButton")
        del_btn.clicked.connect(self._delete_class)
        actions.addWidget(open_btn)
        actions.addWidget(edit_btn)
        actions.addWidget(del_btn)
        layout.addLayout(actions)

    def _selected(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._items):
            return None
        return self._items[row]

    def refresh(self) -> None:
        self.title_lbl.setText(self.translator.t("nav_classes"))
        self._items = self.classes_repo.list_all()
        self.table.setRowCount(len(self._items))
        for i, cls in enumerate(self._items):
            self.table.setItem(i, 0, QTableWidgetItem(cls["day_of_week"]))
            self.table.setItem(i, 1, QTableWidgetItem(f"{cls['start_time']} - {cls['end_time']}"))
            self.table.setItem(i, 2, QTableWidgetItem(cls["class_name"]))
            self.table.setItem(i, 3, QTableWidgetItem(cls.get("subject_name", "General")))
            self.table.setItem(i, 4, QTableWidgetItem(cls["teacher_name"]))
            self.table.setItem(i, 5, QTableWidgetItem(f"{cls['reminder_minutes']} min before"))

    def _add_class(self) -> None:
        dlg = ClassDialog(self.subjects_repo.list_all(), parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            if not vals["class_name"]:
                QMessageBox.warning(self, "Validation Error", "Class name is required.")
                return
            self.classes_repo.upsert(vals)
            self.refresh()

    def _edit_class(self) -> None:
        cls = self._selected()
        if not cls:
            return
        dlg = ClassDialog(self.subjects_repo.list_all(), cls=cls, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            if not vals["class_name"]:
                QMessageBox.warning(self, "Validation Error", "Class name is required.")
                return
            vals["id"] = cls["id"]
            self.classes_repo.upsert(vals)
            self.refresh()

    def _open_url(self) -> None:
        cls = self._selected()
        if not cls:
            return
        url = (cls.get("meeting_url") or "").strip()
        if not url:
            QMessageBox.information(self, "No URL", "This class does not have a meeting URL configured.")
            return
        webbrowser.open(url)

    def _delete_class(self) -> None:
        cls = self._selected()
        if not cls:
            return
        if QMessageBox.question(self, "Confirm Delete", f"Delete '{cls['class_name']}'?") == QMessageBox.StandardButton.Yes:
            self.classes_repo.delete(cls["id"])
            self.refresh()
