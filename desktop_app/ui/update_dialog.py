"""Modern Light/Dark theme-aware update notification, download progress, and verification dialog."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from i18n.translations import Translator
from services.update_service import UpdateError, UpdateInfo, UpdateService, verify_installer


def _format_bytes(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "Unknown size"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


class UpdateCheckWorker(QThread):
    """Background worker that queries GitHub Releases without blocking the Qt UI."""

    completed = Signal(object, str)

    def __init__(self, update_service: UpdateService, *, force: bool = False) -> None:
        super().__init__()
        self._service = update_service
        self._force = force

    def run(self) -> None:
        info, status = self._service.check_for_update(force=self._force)
        self.completed.emit(info, status)


class UpdateDownloadWorker(QThread):
    """Background worker that downloads the Windows installer and verifies its SHA-256 checksum."""

    progress = Signal(int, int)
    status = Signal(str)
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, update_service: UpdateService, info: UpdateInfo) -> None:
        super().__init__()
        self._service = update_service
        self._info = info
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        dest_path: Path | None = None
        try:
            self.status.emit(f"Downloading {self._info.installer_name}...")
            dest_path = self._service.download_installer(
                self._info,
                progress_cb=lambda done, total: self.progress.emit(done, total),
                cancel_check=lambda: self._cancelled,
            )
            self.status.emit("Verifying SHA-256 checksum and installer signature...")
            ok, detail = verify_installer(dest_path, self._info.sha256_expected)
            if not ok:
                try:
                    dest_path.unlink(missing_ok=True)
                except OSError:
                    pass
                self.failed.emit(detail)
                return
            self.succeeded.emit(str(dest_path))
        except UpdateError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Unexpected update error: {exc}")


class UpdateDialog(QDialog):
    """Displays version comparison, release notes, download progress, and safe upgrade actions."""

    install_requested = Signal(str)

    def __init__(
        self,
        info: UpdateInfo,
        update_service: UpdateService,
        translator: Translator,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.info = info
        self.update_service = update_service
        self.translator = translator
        self._worker: UpdateDownloadWorker | None = None
        self._downloading = False

        self.setWindowTitle(self.translator.t("update_available"))
        self.setMinimumWidth(520)
        self.setModal(True)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(14)

        # Header + version comparison badge
        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(10)
        title = QLabel(self.translator.t("update_available"))
        title.setObjectName("pageTitle")
        badge = QLabel(f"v{self.info.current_version}  →  v{self.info.latest_version}")
        badge.setObjectName("statusBadge")
        hdr_row.addWidget(title)
        hdr_row.addStretch(1)
        hdr_row.addWidget(badge)
        root.addLayout(hdr_row)

        # Release summary card
        meta_card = QFrame()
        meta_card.setObjectName("subtlePanel")
        mv = QVBoxLayout(meta_card)
        mv.setContentsMargins(14, 12, 14, 12)
        mv.setSpacing(4)
        rel_name = QLabel(f"<b>{self.info.release_name}</b>")
        mv.addWidget(rel_name)

        size_text = _format_bytes(self.info.installer_size)
        checksum_note = (
            "SHA-256 checksum available"
            if self.info.sha256_expected
            else "SHA-256 checksum missing — automatic install will be blocked for safety"
        )
        meta_lbl = QLabel(
            f"Current: v{self.info.current_version}   ·   Latest: v{self.info.latest_version}   ·   "
            f"Installer: {self.info.installer_name} ({size_text})"
        )
        meta_lbl.setObjectName("mutedText")
        meta_lbl.setWordWrap(True)
        mv.addWidget(meta_lbl)

        safe_lbl = QLabel(
            f"{checksum_note}. Your study records, SQLite database, and Google Calendar links are preserved."
        )
        safe_lbl.setObjectName("mutedText")
        safe_lbl.setWordWrap(True)
        mv.addWidget(safe_lbl)
        root.addWidget(meta_card)

        # Scrollable release notes
        notes_label = QLabel("Release Notes")
        notes_label.setObjectName("sectionTitle")
        root.addWidget(notes_label)

        self.notes_box = QTextBrowser()
        self.notes_box.setOpenExternalLinks(True)
        self.notes_box.setPlainText(self.info.release_notes)
        self.notes_box.setMinimumHeight(150)
        self.notes_box.setMaximumHeight(240)
        root.addWidget(self.notes_box)

        # Progress bar & status (hidden until downloading)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setVisible(False)
        root.addWidget(self.progress_bar)

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("mutedText")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setVisible(False)
        root.addWidget(self.status_lbl)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.release_page_btn = QPushButton("Open Release Page")
        self.release_page_btn.setObjectName("secondaryButton")
        self.release_page_btn.clicked.connect(self._open_release_page)

        self.later_btn = QPushButton(self.translator.t("update_later"))
        self.later_btn.setObjectName("secondaryButton")
        self.later_btn.clicked.connect(self._on_later_or_cancel)

        self.update_btn = QPushButton(self.translator.t("update_now"))
        self.update_btn.setObjectName("primaryButton")
        self.update_btn.setDefault(True)
        self.update_btn.clicked.connect(self._start_download)

        btn_row.addWidget(self.release_page_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.later_btn)
        btn_row.addWidget(self.update_btn)
        root.addLayout(btn_row)

    def _open_release_page(self) -> None:
        if self.info.html_url:
            QDesktopServices.openUrl(QUrl(self.info.html_url))

    def _on_later_or_cancel(self) -> None:
        if self._downloading and self._worker is not None:
            self._worker.cancel()
            self.later_btn.setEnabled(False)
            self.status_lbl.setText("Cancelling download...")
            return
        self.update_service.dismiss_version(self.info.latest_version)
        self.reject()

    def _start_download(self) -> None:
        if self._downloading:
            return
        if not self.info.sha256_expected:
            self.status_lbl.setVisible(True)
            self.status_lbl.setText(
                "This GitHub release does not include a SHA-256 checksum yet. "
                "Please open the release page to inspect and download manually, "
                "or continue using your current version."
            )
            return

        self._downloading = True
        self.update_btn.setEnabled(False)
        self.release_page_btn.setEnabled(False)
        self.later_btn.setText("Cancel")
        self.later_btn.setEnabled(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_lbl.setVisible(True)
        self.status_lbl.setText("Preparing download...")

        self._worker = UpdateDownloadWorker(self.update_service, self.info)
        self._worker.progress.connect(self._on_progress)
        self._worker.status.connect(self.status_lbl.setText)
        self._worker.succeeded.connect(self._on_download_succeeded)
        self._worker.failed.connect(self._on_download_failed)
        self._worker.start()

    def _on_progress(self, downloaded: int, total: int) -> None:
        if total > 0:
            pct = max(0, min(100, int(downloaded * 100 / total)))
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(pct)
            self.status_lbl.setText(
                f"Downloading {self.info.installer_name}... {_format_bytes(downloaded)} / {_format_bytes(total)} ({pct}%)"
            )
        else:
            self.progress_bar.setRange(0, 0)
            self.status_lbl.setText(f"Downloading {self.info.installer_name}... {_format_bytes(downloaded)}")

    def _on_download_succeeded(self, installer_path: str) -> None:
        self._downloading = False
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.status_lbl.setText(
            "Verified with SHA-256. Closing A/L Study Manager safely and launching installer..."
        )
        self.accept()
        self.install_requested.emit(installer_path)

    def _on_download_failed(self, message: str) -> None:
        self._downloading = False
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        self.status_lbl.setVisible(True)
        self.status_lbl.setText(f"Update could not be completed: {message}\nYou can keep using v{self.info.current_version}.")
        self.update_btn.setEnabled(True)
        self.update_btn.setText("Retry Update")
        self.release_page_btn.setEnabled(True)
        self.later_btn.setText(self.translator.t("update_later"))
        self.later_btn.setEnabled(True)

    def closeEvent(self, event) -> None:
        if self._downloading and self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(2000)
        super().closeEvent(event)
