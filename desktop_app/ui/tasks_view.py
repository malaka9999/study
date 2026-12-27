"""Daily Task Manager with one-click preset task templates and minimal data entry."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import TASK_PRIORITIES, get_subject_visual
from database.repositories import SubjectRepository, TaskRepository, TaskTemplateRepository
from i18n.translations import Translator


class TaskDialog(QDialog):
    def __init__(self, subjects: list[dict], task: dict | None = None, title_override: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title_override or ("Edit Task" if task else "Add Task"))
        self.setMinimumWidth(420)
        layout = QFormLayout(self)

        self.title_input = QLineEdit(task["title"] if task else "")
        self.subject_combo = QComboBox()
        self.subject_combo.addItem("General", "")
        for s in subjects:
            self.subject_combo.addItem(s["name"], s["id"])
        if task and task.get("subject_id"):
            idx = self.subject_combo.findData(task["subject_id"])
            if idx >= 0:
                self.subject_combo.setCurrentIndex(idx)

        self.date_input = QDateEdit()
        self.date_input.setCalendarPopup(True)
        self.date_input.setDisplayFormat("yyyy-MM-dd")
        if task and task.get("task_date"):
            self.date_input.setDate(QDate.fromString(task["task_date"], "yyyy-MM-dd"))
        else:
            self.date_input.setDate(QDate.currentDate())

        self.priority_combo = QComboBox()
        self.priority_combo.addItems(TASK_PRIORITIES)
        if task and task.get("priority"):
            self.priority_combo.setCurrentText(task["priority"])

        self.reminder_input = QLineEdit(task.get("reminder_time", "") if task else "")
        self.reminder_input.setPlaceholderText("HH:MM (optional)")

        self.desc_input = QTextEdit(task.get("description", "") if task else "")
        self.desc_input.setMaximumHeight(80)

        self.completed_check = QCheckBox("Mark as completed")
        self.completed_check.setChecked(bool(task and task.get("is_completed")))

        layout.addRow("Title *", self.title_input)
        layout.addRow("Subject", self.subject_combo)
        if not title_override:
            layout.addRow("Date", self.date_input)
        layout.addRow("Priority", self.priority_combo)
        layout.addRow("Reminder Time", self.reminder_input)
        layout.addRow("Description", self.desc_input)
        if not title_override:
            layout.addRow("", self.completed_check)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def get_values(self) -> dict:
        return {
            "title": self.title_input.text().strip(),
            "subject_id": self.subject_combo.currentData(),
            "task_date": self.date_input.date().toString("yyyy-MM-dd"),
            "priority": self.priority_combo.currentText(),
            "reminder_time": self.reminder_input.text().strip(),
            "description": self.desc_input.toPlainText().strip(),
            "is_completed": 1 if self.completed_check.isChecked() else 0,
        }


class TasksView(QWidget):
    def __init__(
        self,
        tasks_repo: TaskRepository,
        templates_repo: TaskTemplateRepository,
        subjects_repo: SubjectRepository,
        translator: Translator,
    ) -> None:
        super().__init__()
        self.tasks_repo = tasks_repo
        self.templates_repo = templates_repo
        self.subjects_repo = subjects_repo
        self.translator = translator
        self._theme = "light"
        self._current_tasks: list[dict] = []
        self._build_ui()

    def set_theme(self, theme: str) -> None:
        self._theme = "dark" if theme == "dark" else "light"
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        header = QHBoxLayout()
        self.title_lbl = QLabel(self.translator.t("nav_tasks"))
        self.title_lbl.setObjectName("pageTitle")
        header.addWidget(self.title_lbl)
        header.addStretch(1)

        self.scope_combo = QComboBox()
        self.scope_combo.addItem("Today's Tasks", "today")
        self.scope_combo.addItem("Upcoming Tasks", "upcoming")
        self.scope_combo.addItem("Previous Tasks", "previous")
        self.scope_combo.addItem("All Tasks", "all")
        self.scope_combo.currentIndexChanged.connect(self.refresh)
        header.addWidget(self.scope_combo)

        self.new_preset_btn = QPushButton("New Preset")
        self.new_preset_btn.setObjectName("secondaryButton")
        self.new_preset_btn.clicked.connect(self._create_preset)
        header.addWidget(self.new_preset_btn)

        self.add_btn = QPushButton(self.translator.t("add_task"))
        self.add_btn.setObjectName("primaryButton")
        self.add_btn.clicked.connect(self._add_task)
        header.addWidget(self.add_btn)
        layout.addLayout(header)

        # One-click reusable preset strip
        preset_frame = QFrame()
        preset_frame.setObjectName("card")
        pf_layout = QVBoxLayout(preset_frame)
        pf_layout.setContentsMargins(14, 12, 14, 12)
        pf_layout.setSpacing(8)
        pf_lbl = QLabel("Quick Tasks — Click once to add to today's list")
        pf_lbl.setObjectName("mutedText")
        pf_layout.addWidget(pf_lbl)
        self.preset_buttons_layout = QHBoxLayout()
        self.preset_buttons_layout.setSpacing(8)
        pf_layout.addLayout(self.preset_buttons_layout)
        layout.addWidget(preset_frame)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Done", "Task", "Subject", "Date", "Priority", "Reminder"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.toggle_btn = QPushButton("Toggle Complete")
        self.toggle_btn.setObjectName("secondaryButton")
        self.toggle_btn.clicked.connect(self._toggle_selected)
        self.edit_btn = QPushButton(self.translator.t("edit"))
        self.edit_btn.setObjectName("secondaryButton")
        self.edit_btn.clicked.connect(self._edit_selected)
        self.delete_btn = QPushButton(self.translator.t("delete"))
        self.delete_btn.setObjectName("dangerButton")
        self.delete_btn.clicked.connect(self._delete_selected)
        actions.addWidget(self.toggle_btn)
        actions.addWidget(self.edit_btn)
        actions.addWidget(self.delete_btn)
        layout.addLayout(actions)

    def _clear_layout(self, target: QHBoxLayout) -> None:
        while target.count():
            item = target.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def _selected_task(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._current_tasks):
            return None
        return self._current_tasks[row]

    def refresh(self) -> None:
        self.title_lbl.setText(self.translator.t("nav_tasks"))
        self.add_btn.setText(self.translator.t("add_task"))

        self._clear_layout(self.preset_buttons_layout)
        for tpl in self.templates_repo.list_all():
            btn = QPushButton(f"+ {tpl['title']}")
            btn.setObjectName("presetButton")
            tid = tpl["id"]
            btn.clicked.connect(lambda _=False, t_id=tid: self._add_from_preset(t_id))
            self.preset_buttons_layout.addWidget(btn)
        self.preset_buttons_layout.addStretch(1)

        scope = self.scope_combo.currentData() or "today"
        self._current_tasks = self.tasks_repo.list_tasks(scope=scope, target_date=date.today().isoformat())
        self.table.setRowCount(len(self._current_tasks))
        for i, task in enumerate(self._current_tasks):
            vis = get_subject_visual(task.get("subject_id"), task.get("subject_name", ""), self._theme)
            status = "Yes" if task["is_completed"] else "No"
            self.table.setItem(i, 0, QTableWidgetItem(status))
            self.table.setItem(i, 1, QTableWidgetItem(task["title"]))
            subj_item = QTableWidgetItem(task.get("subject_name", "General"))
            subj_item.setForeground(QColor(vis["text"]))
            subj_item.setBackground(QColor(vis["soft"]))
            self.table.setItem(i, 2, subj_item)
            self.table.setItem(i, 3, QTableWidgetItem(task["task_date"]))
            self.table.setItem(i, 4, QTableWidgetItem(task["priority"]))
            self.table.setItem(i, 5, QTableWidgetItem(task.get("reminder_time") or "—"))

    def _add_from_preset(self, template_id: str) -> None:
        self.templates_repo.add_to_today(template_id, self.tasks_repo)
        self.refresh()

    def _create_preset(self) -> None:
        dialog = TaskDialog(self.subjects_repo.list_all(), title_override="New Quick Task Preset", parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            values = dialog.get_values()
            if not values["title"]:
                QMessageBox.warning(self, "Validation Error", "Please enter a preset title.")
                return
            self.templates_repo.create(
                title=values["title"],
                subject_id=values["subject_id"],
                description=values["description"],
                priority=values["priority"],
                reminder_time=values["reminder_time"],
            )
            self.refresh()

    def _add_task(self) -> None:
        dialog = TaskDialog(self.subjects_repo.list_all(), parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            values = dialog.get_values()
            if not values["title"]:
                QMessageBox.warning(self, "Validation Error", "Please enter a task title.")
                return
            self.tasks_repo.upsert(values)
            self.refresh()

    def _edit_selected(self) -> None:
        task = self._selected_task()
        if not task:
            return
        dialog = TaskDialog(self.subjects_repo.list_all(), task=task, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            values = dialog.get_values()
            if not values["title"]:
                QMessageBox.warning(self, "Validation Error", "Please enter a task title.")
                return
            values["id"] = task["id"]
            self.tasks_repo.upsert(values)
            self.refresh()

    def _toggle_selected(self) -> None:
        task = self._selected_task()
        if not task:
            return
        self.tasks_repo.set_completed(task["id"], not bool(task["is_completed"]))
        self.refresh()

    def _delete_selected(self) -> None:
        task = self._selected_task()
        if not task:
            return
        confirm = QMessageBox.question(self, "Confirm Delete", f"Delete task '{task['title']}'?")
        if confirm == QMessageBox.StandardButton.Yes:
            self.tasks_repo.delete(task["id"])
            self.refresh()
