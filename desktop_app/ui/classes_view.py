"""Classes section with two separate tabs: (1) Watch Class Recordings Player and (2) Add & Manage Classes."""

from __future__ import annotations

import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import DAYS_OF_WEEK, get_subject_visual
from database.repositories import ClassRepository, SubjectRepository
from i18n.translations import Translator
from ui.youtube_player import YouTubePlayerWidget


class ClassDialog(QDialog):
    def __init__(self, subjects: list[dict], cls: dict | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Online Class" if cls else "Add Online Class")
        self.setMinimumWidth(460)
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
        self.recording_url_input = QLineEdit(cls.get("recording_url", "") if cls else "")
        self.recording_url_input.setPlaceholderText("https://youtube.com/watch?v=... or https://youtu.be/...")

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
        layout.addRow("YouTube Recording URL", self.recording_url_input)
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
            "recording_url": self.recording_url_input.text().strip(),
            "reminder_minutes": self.reminder_spin.value(),
        }


class ClassesView(QWidget):
    def __init__(self, classes_repo: ClassRepository, subjects_repo: SubjectRepository, translator: Translator) -> None:
        super().__init__()
        self.classes_repo = classes_repo
        self.subjects_repo = subjects_repo
        self.translator = translator
        self._theme = "light"
        self._items: list[dict] = []
        self._active_tab = 0
        self._build_ui()

    def set_theme(self, theme: str) -> None:
        self._theme = "dark" if theme == "dark" else "light"
        self.youtube_player.set_theme(self._theme)
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # Top Header + Two Separate Sub-Tab Options:
        # 1) Watch Class Recordings (YouTube Player)  2) Add & Manage Classes
        header = QHBoxLayout()
        header.setSpacing(10)
        self.title_lbl = QLabel(self.translator.t("nav_classes"))
        self.title_lbl.setObjectName("pageTitle")
        header.addWidget(self.title_lbl)
        header.addSpacing(12)

        self.tab_watch_btn = QPushButton(self.translator.t("tab_watch_recordings"))
        self.tab_watch_btn.setObjectName("viewPill")
        self.tab_watch_btn.clicked.connect(lambda: self._switch_subtab(0))

        self.tab_manage_btn = QPushButton(self.translator.t("tab_manage_classes"))
        self.tab_manage_btn.setObjectName("viewPill")
        self.tab_manage_btn.clicked.connect(lambda: self._switch_subtab(1))

        header.addWidget(self.tab_watch_btn)
        header.addWidget(self.tab_manage_btn)
        header.addStretch(1)

        add_btn = QPushButton("+ Add Class")
        add_btn.setObjectName("primaryButton")
        add_btn.clicked.connect(self._add_class)
        header.addWidget(add_btn)
        layout.addLayout(header)

        self.sub_stack = QStackedWidget()

        # ---------- TAB 0: WATCH CLASS RECORDINGS (DISTRACTION-FREE YOUTUBE PLAYER) ----------
        rec_page = QWidget()
        rec_layout = QVBoxLayout(rec_page)
        rec_layout.setContentsMargins(0, 0, 0, 0)
        rec_layout.setSpacing(10)

        self.youtube_player = YouTubePlayerWidget(parent=self)
        rec_layout.addWidget(self.youtube_player, 1)

        saved_card = QFrame()
        saved_card.setObjectName("card")
        sc_layout = QVBoxLayout(saved_card)
        sc_layout.setContentsMargins(16, 12, 16, 12)
        sc_layout.setSpacing(6)
        sc_title = QLabel("Saved Class Recordings (Double-click or press Watch to play)")
        sc_title.setObjectName("sectionTitle")
        sc_layout.addWidget(sc_title)

        self.recordings_list = QListWidget()
        self.recordings_list.setMaximumHeight(130)
        self.recordings_list.itemDoubleClicked.connect(self._play_selected_saved_recording)
        sc_layout.addWidget(self.recordings_list)

        sc_bar = QHBoxLayout()
        sc_bar.addStretch(1)
        watch_saved_btn = QPushButton(self.translator.t("play_recording"))
        watch_saved_btn.setObjectName("primaryButton")
        watch_saved_btn.clicked.connect(self._play_selected_saved_recording)
        sc_bar.addWidget(watch_saved_btn)
        sc_layout.addLayout(sc_bar)
        rec_layout.addWidget(saved_card)

        self.sub_stack.addWidget(rec_page)

        # ---------- TAB 1: ADD & MANAGE CLASSES ----------
        mgr_page = QWidget()
        mgr_layout = QVBoxLayout(mgr_page)
        mgr_layout.setContentsMargins(0, 0, 0, 0)
        mgr_layout.setSpacing(10)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Day", "Time", "Class Name", "Subject", "Teacher", "Reminder", "Recording"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        mgr_layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.addStretch(1)
        play_rec_btn = QPushButton(self.translator.t("play_recording"))
        play_rec_btn.setObjectName("primaryButton")
        play_rec_btn.clicked.connect(self._play_recording)
        open_btn = QPushButton("Open Meeting URL")
        open_btn.setObjectName("secondaryButton")
        open_btn.clicked.connect(self._open_url)
        edit_btn = QPushButton(self.translator.t("edit"))
        edit_btn.setObjectName("secondaryButton")
        edit_btn.clicked.connect(self._edit_class)
        del_btn = QPushButton(self.translator.t("delete"))
        del_btn.setObjectName("dangerButton")
        del_btn.clicked.connect(self._delete_class)
        actions.addWidget(play_rec_btn)
        actions.addWidget(open_btn)
        actions.addWidget(edit_btn)
        actions.addWidget(del_btn)
        mgr_layout.addLayout(actions)

        self.sub_stack.addWidget(mgr_page)
        layout.addWidget(self.sub_stack, 1)

        self._switch_subtab(0)

    def _switch_subtab(self, idx: int) -> None:
        self._active_tab = 0 if idx == 0 else 1
        self.sub_stack.setCurrentIndex(self._active_tab)
        for btn, active in ((self.tab_watch_btn, self._active_tab == 0), (self.tab_manage_btn, self._active_tab == 1)):
            btn.setProperty("active", "true" if active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _selected(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._items):
            return None
        return self._items[row]

    def refresh(self) -> None:
        self.title_lbl.setText(self.translator.t("nav_classes"))
        self.tab_watch_btn.setText(self.translator.t("tab_watch_recordings"))
        self.tab_manage_btn.setText(self.translator.t("tab_manage_classes"))
        self._items = self.classes_repo.list_all()
        self.table.setRowCount(len(self._items))
        self.recordings_list.clear()

        for i, cls in enumerate(self._items):
            vis = get_subject_visual(cls.get("subject_id"), cls.get("subject_name", ""), self._theme)
            self.table.setItem(i, 0, QTableWidgetItem(cls["day_of_week"]))
            self.table.setItem(i, 1, QTableWidgetItem(f"{cls['start_time']} - {cls['end_time']}"))
            self.table.setItem(i, 2, QTableWidgetItem(cls["class_name"]))
            subj_item = QTableWidgetItem(cls.get("subject_name", "General"))
            subj_item.setForeground(QColor(vis["text"]))
            subj_item.setBackground(QColor(vis["soft"]))
            self.table.setItem(i, 3, subj_item)
            self.table.setItem(i, 4, QTableWidgetItem(cls["teacher_name"]))
            self.table.setItem(i, 5, QTableWidgetItem(f"{cls['reminder_minutes']} min before"))
            rec_url = (cls.get("recording_url") or "").strip()
            self.table.setItem(i, 6, QTableWidgetItem("Ready" if rec_url else "—"))

            if rec_url:
                item = QListWidgetItem(
                    f"{cls['class_name']}  ·  {cls.get('subject_name', 'General')}  ({rec_url})"
                )
                item.setData(100, rec_url)
                item.setData(101, cls["class_name"])
                self.recordings_list.addItem(item)

        if self.recordings_list.count() == 0:
            empty = QListWidgetItem("No class recording URLs saved yet — paste any YouTube link above or add one in 'Add & Manage Classes'.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.recordings_list.addItem(empty)

    def _play_selected_saved_recording(self) -> None:
        item = self.recordings_list.currentItem()
        if item is None:
            return
        url = str(item.data(100) or "").strip()
        title = str(item.data(101) or "Class Recording").strip()
        if url:
            self.youtube_player.load_url(url, title=title, auto_open=True)

    def _add_class(self) -> None:
        dlg = ClassDialog(self.subjects_repo.list_all(), parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            if not vals["class_name"]:
                QMessageBox.warning(self, "Validation Error", "Class name is required.")
                return
            self.classes_repo.upsert(vals)
            self.refresh()
            self._switch_subtab(1)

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

    def _play_recording(self) -> None:
        cls = self._selected()
        if not cls:
            return
        url = (cls.get("recording_url") or "").strip()
        if not url:
            QMessageBox.information(
                self,
                "No Recording Link",
                "This class does not have a YouTube recording link saved yet.\n"
                "You can paste any YouTube link in the 'Watch Class Recordings' tab or edit the class to save one.",
            )
            return
        self._switch_subtab(0)
        self.youtube_player.load_url(url, title=cls["class_name"], auto_open=True)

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

    def shutdown(self) -> None:
        self.youtube_player.shutdown()
