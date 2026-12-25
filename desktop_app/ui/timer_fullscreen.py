"""Distraction-free fullscreen focus timer using the strict White & Blue palette."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from config import get_palette
from database.repositories import StudySessionRepository, SubjectRepository
from i18n.translations import Translator


class FullscreenTimerWindow(QWidget):
    """Covers the entire screen with only the large digital timer and controls."""

    session_finished = Signal()

    def __init__(
        self,
        subjects_repo: SubjectRepository,
        sessions_repo: StudySessionRepository,
        translator: Translator,
    ) -> None:
        super().__init__()
        self.subjects_repo = subjects_repo
        self.sessions_repo = sessions_repo
        self.translator = translator

        self._elapsed_seconds = 0
        self._running = False
        self._active_session_id: str | None = None
        self._last_checkpoint_sec = 0

        self.setWindowTitle("A/L Study Manager - Focus Timer")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._on_tick)

        self._build_ui()

        esc_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc_shortcut.activated.connect(self.exit_and_save)

    def _build_ui(self) -> None:
        self.setStyleSheet("background-color: #FFFFFF; color: #1E293B;")
        root = QVBoxLayout(self)
        root.setContentsMargins(64, 48, 64, 48)
        root.setSpacing(24)

        root.addStretch(1)

        subject_row = QHBoxLayout()
        subject_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subject_label = QLabel(self.translator.t("select_subject") + ":")
        self.subject_label.setStyleSheet("font-size: 14px; color: #64748B;")
        self.subject_combo = QComboBox()
        self.subject_combo.setMinimumWidth(260)
        self.subject_combo.setStyleSheet(
            "font-size: 15px; padding: 8px 12px; background-color: #FFFFFF; color: #1E293B; border: 1px solid #DBEAFE; border-radius: 8px;"
        )
        subject_row.addWidget(self.subject_label)
        subject_row.addSpacing(8)
        subject_row.addWidget(self.subject_combo)
        root.addLayout(subject_row)

        self.timer_display = QLabel("00:00:00")
        self.timer_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timer_display.setStyleSheet(
            'font-family: "Consolas", "Segoe UI", monospace; font-size: 112px; font-weight: 700; color: #1E293B;'
        )
        root.addWidget(self.timer_display)

        self.status_label = QLabel("Ready")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet("font-size: 14px; color: #64748B;")
        root.addWidget(self.status_label)

        controls = QHBoxLayout()
        controls.setAlignment(Qt.AlignmentFlag.AlignCenter)
        controls.setSpacing(14)

        self.start_btn = QPushButton(self.translator.t("start"))
        self.start_btn.setMinimumSize(130, 44)
        self.start_btn.setStyleSheet(
            "font-size: 15px; font-weight: 600; background-color: #2563EB; color: #FFFFFF; border: 1px solid #2563EB; border-radius: 8px; padding: 8px 20px;"
        )
        self.start_btn.clicked.connect(self.start_timer)

        btn_outline = (
            "font-size: 15px; font-weight: 500; background-color: #FFFFFF; color: #1E293B; "
            "border: 1px solid #DBEAFE; border-radius: 8px; padding: 8px 20px;"
        )

        self.pause_btn = QPushButton(self.translator.t("pause"))
        self.pause_btn.setMinimumSize(130, 44)
        self.pause_btn.setStyleSheet(btn_outline)
        self.pause_btn.clicked.connect(self.pause_timer)

        self.reset_btn = QPushButton(self.translator.t("reset"))
        self.reset_btn.setMinimumSize(130, 44)
        self.reset_btn.setStyleSheet(btn_outline)
        self.reset_btn.clicked.connect(self.reset_timer)

        self.finish_btn = QPushButton(self.translator.t("finish_save"))
        self.finish_btn.setMinimumSize(140, 44)
        self.finish_btn.setStyleSheet(
            "font-size: 15px; font-weight: 500; background-color: #EFF6FF; color: #2563EB; "
            "border: 1px solid #DBEAFE; border-radius: 8px; padding: 8px 20px;"
        )
        self.finish_btn.clicked.connect(self.exit_and_save)

        controls.addWidget(self.start_btn)
        controls.addWidget(self.pause_btn)
        controls.addWidget(self.reset_btn)
        controls.addWidget(self.finish_btn)
        root.addLayout(controls)

        root.addStretch(1)

        self.hint_label = QLabel(self.translator.t("esc_hint"))
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.hint_label)
        self.apply_theme("light")

    def apply_theme(self, theme: str = "light") -> None:
        p = get_palette(theme)
        is_dark = theme == "dark"
        accent_text = "#60A5FA" if is_dark else p["primary"]
        self.setStyleSheet(f"background-color: {p['shell']}; color: {p['text_main']};")
        self.subject_label.setStyleSheet(f"font-size: 14px; color: {p['text_muted']}; background: transparent;")
        self.subject_combo.setStyleSheet(
            f"font-size: 15px; padding: 8px 12px; background-color: {p['input_bg']}; "
            f"color: {p['text_main']}; border: 1px solid {p['border']}; border-radius: 8px;"
        )
        self.timer_display.setStyleSheet(
            f'font-family: "Consolas", "Segoe UI", monospace; font-size: 112px; font-weight: 700; '
            f'color: {p["text_main"]}; background: transparent;'
        )
        self.status_label.setStyleSheet(f"font-size: 14px; color: {p['text_muted']}; background: transparent;")
        self.start_btn.setStyleSheet(
            f"font-size: 15px; font-weight: 600; background-color: {p['primary']}; color: #FFFFFF; "
            f"border: 1px solid {p['primary']}; border-radius: 8px; padding: 8px 20px;"
        )
        btn_outline = (
            f"font-size: 15px; font-weight: 500; background-color: {p['card']}; color: {p['text_main']}; "
            f"border: 1px solid {p['border']}; border-radius: 8px; padding: 8px 20px;"
        )
        self.pause_btn.setStyleSheet(btn_outline)
        self.reset_btn.setStyleSheet(btn_outline)
        self.finish_btn.setStyleSheet(
            f"font-size: 15px; font-weight: 500; background-color: {p['light_blue']}; color: {accent_text}; "
            f"border: 1px solid {p['border']}; border-radius: 8px; padding: 8px 20px;"
        )
        self.hint_label.setStyleSheet(f"font-size: 12px; color: {p['text_muted']}; background: transparent;")

    def refresh_subjects(self) -> None:
        current = self.subject_combo.currentData()
        self.subject_combo.clear()
        for subj in self.subjects_repo.list_all():
            label = f"{subj['parent_group']} — {subj['name']}" if subj["parent_group"] else subj["name"]
            self.subject_combo.addItem(label, subj["id"])
        if current:
            idx = self.subject_combo.findData(current)
            if idx >= 0:
                self.subject_combo.setCurrentIndex(idx)

    def open_fullscreen(self, subject_id: str | None = None, auto_start: bool = False) -> None:
        self.refresh_subjects()
        if subject_id:
            idx = self.subject_combo.findData(subject_id)
            if idx >= 0:
                self.subject_combo.setCurrentIndex(idx)
        self.subject_label.setText(self.translator.t("select_subject") + ":")
        self.start_btn.setText(self.translator.t("start"))
        self.pause_btn.setText(self.translator.t("pause"))
        self.reset_btn.setText(self.translator.t("reset"))
        self.finish_btn.setText(self.translator.t("finish_save"))
        self.hint_label.setText(self.translator.t("esc_hint"))
        self.showFullScreen()
        self.activateWindow()
        self.raise_()
        if auto_start:
            self.start_timer()

    def _format_seconds(self, total: int) -> str:
        hrs, rem = divmod(max(0, total), 3600)
        mins, secs = divmod(rem, 60)
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"

    def _on_tick(self) -> None:
        if not self._running:
            return
        self._elapsed_seconds += 1
        self.timer_display.setText(self._format_seconds(self._elapsed_seconds))
        if self._active_session_id and (self._elapsed_seconds - self._last_checkpoint_sec) >= 10:
            self.sessions_repo.checkpoint_session(self._active_session_id, self._elapsed_seconds, "active")
            self._last_checkpoint_sec = self._elapsed_seconds

    def start_timer(self) -> None:
        if self._running:
            return
        if self._active_session_id is None:
            subject_id = self.subject_combo.currentData()
            session = self.sessions_repo.start_session(subject_id)
            self._active_session_id = session["id"]
            self._last_checkpoint_sec = 0
        self.subject_combo.setEnabled(False)
        self._running = True
        self._tick_timer.start()
        self.status_label.setText("Studying (paused time is excluded)")

    def pause_timer(self) -> None:
        if not self._running:
            return
        self._running = False
        self._tick_timer.stop()
        if self._active_session_id:
            self.sessions_repo.checkpoint_session(self._active_session_id, self._elapsed_seconds, "paused")
        self.status_label.setText("Paused")

    def reset_timer(self) -> None:
        self._tick_timer.stop()
        self._running = False
        if self._active_session_id and self._elapsed_seconds > 0:
            self.sessions_repo.complete_session(self._active_session_id, self._elapsed_seconds, "Saved before reset")
        self._active_session_id = None
        self._elapsed_seconds = 0
        self._last_checkpoint_sec = 0
        self.subject_combo.setEnabled(True)
        self.timer_display.setText("00:00:00")
        self.status_label.setText("Ready")

    def persist_if_active(self) -> None:
        if self._active_session_id:
            if self._elapsed_seconds > 0:
                self.sessions_repo.complete_session(self._active_session_id, self._elapsed_seconds)
            self._active_session_id = None
            self._elapsed_seconds = 0
            self._running = False
            self._tick_timer.stop()
            self.subject_combo.setEnabled(True)
            self.timer_display.setText("00:00:00")

    def exit_and_save(self) -> None:
        self.persist_if_active()
        self.status_label.setText("Ready")
        self.hide()
        self.session_finished.emit()
