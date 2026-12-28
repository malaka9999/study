"""Settings view with Google Calendar OAuth 2.0, reminders, language, backup/restore, and subjects."""

from __future__ import annotations

from PySide6.QtCore import QDate, QThread, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from config import (
    APP_NAME,
    APP_VERSION,
    DB_PATH,
    GITHUB_REPO_NAME,
    GITHUB_REPO_OWNER,
    GOOGLE_CREDENTIALS_PATH,
    REMINDER_CHOICES,
    get_subject_visual,
)
from database.repositories import SettingsRepository, SubjectRepository
from i18n.translations import Translator
from services.backup_service import BackupService
from services.google_calendar_service import GoogleCalendarError, GoogleCalendarService
from services.sync_service import SyncService
from services.update_service import UpdateInfo, UpdateService
from ui.update_dialog import UpdateCheckWorker, UpdateDialog


class GoogleConnectWorker(QThread):
    """Runs OAuth local-server browser flow off the main Qt UI thread so the window never freezes."""

    completed = Signal(bool, str, str)  # ok, email_or_empty, error_message

    def __init__(self, google_service: GoogleCalendarService) -> None:
        super().__init__()
        self.google_service = google_service

    def run(self) -> None:
        try:
            res = self.google_service.connect()
            self.completed.emit(True, str(res.get("email") or ""), "")
        except GoogleCalendarError as exc:
            self.completed.emit(False, "", str(exc))
        except Exception as exc:
            self.completed.emit(False, "", f"Google sign-in failed: {exc}")


class SettingsView(QWidget):
    settings_changed = Signal()
    open_csv_requested = Signal()
    install_update_requested = Signal(str)

    def __init__(
        self,
        settings_repo: SettingsRepository,
        subjects_repo: SubjectRepository,
        backup_service: BackupService,
        sync_service: SyncService,
        google_service: GoogleCalendarService,
        translator: Translator,
        update_service: UpdateService | None = None,
    ) -> None:
        super().__init__()
        self.settings_repo = settings_repo
        self.subjects_repo = subjects_repo
        self.backup_service = backup_service
        self.sync_service = sync_service
        self.google_service = google_service
        self.translator = translator
        self.update_service = update_service
        self._theme = "light"
        self._update_worker: UpdateCheckWorker | None = None
        self._google_worker: GoogleConnectWorker | None = None
        self._build_ui()

    def set_theme(self, theme: str) -> None:
        self._theme = "dark" if theme == "dark" else "light"
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(18)

        self.title_lbl = QLabel(self.translator.t("nav_settings"))
        self.title_lbl.setObjectName("pageTitle")
        layout.addWidget(self.title_lbl)

        # === GOOGLE CALENDAR INTEGRATION CARD ===
        gcal_card = QFrame()
        gcal_card.setObjectName("card")
        gv = QVBoxLayout(gcal_card)
        gv.setContentsMargins(20, 18, 20, 18)
        gv.setSpacing(10)

        g_hdr = QHBoxLayout()
        self.gcal_title_lbl = QLabel(self.translator.t("google_calendar"))
        self.gcal_title_lbl.setObjectName("sectionTitle")
        self.gcal_badge = QLabel(self.translator.t("google_not_connected"))
        self.gcal_badge.setObjectName("statusBadge")
        g_hdr.addWidget(self.gcal_title_lbl)
        g_hdr.addStretch(1)
        g_hdr.addWidget(self.gcal_badge)
        gv.addLayout(g_hdr)

        self.gcal_status_lbl = QLabel("")
        self.gcal_status_lbl.setWordWrap(True)
        self.gcal_status_lbl.setObjectName("mutedText")
        gv.addWidget(self.gcal_status_lbl)

        self.gcal_cred_lbl = QLabel("")
        self.gcal_cred_lbl.setWordWrap(True)
        self.gcal_cred_lbl.setObjectName("mutedText")
        gv.addWidget(self.gcal_cred_lbl)

        g_btns = QHBoxLayout()
        g_btns.setSpacing(10)
        self.select_cred_btn = QPushButton("Select credentials.json")
        self.select_cred_btn.setObjectName("secondaryButton")
        self.select_cred_btn.clicked.connect(self._select_credentials)

        self.connect_gcal_btn = QPushButton(self.translator.t("connect_google"))
        self.connect_gcal_btn.setObjectName("primaryButton")
        self.connect_gcal_btn.clicked.connect(self._connect_google)

        self.sync_gcal_btn = QPushButton(self.translator.t("sync_now"))
        self.sync_gcal_btn.setObjectName("secondaryButton")
        self.sync_gcal_btn.clicked.connect(self._sync_google)

        self.disconnect_gcal_btn = QPushButton(self.translator.t("disconnect_google"))
        self.disconnect_gcal_btn.setObjectName("dangerButton")
        self.disconnect_gcal_btn.clicked.connect(self._disconnect_google)

        g_btns.addWidget(self.select_cred_btn)
        g_btns.addWidget(self.connect_gcal_btn)
        g_btns.addWidget(self.sync_gcal_btn)
        g_btns.addWidget(self.disconnect_gcal_btn)
        g_btns.addStretch(1)
        gv.addLayout(g_btns)

        # Reminder + Auto-sync row
        g_opts = QFormLayout()
        g_opts.setSpacing(8)
        self.default_rem_combo = QComboBox()
        for mins, label in REMINDER_CHOICES:
            self.default_rem_combo.addItem(label, mins)
        self.auto_sync_check = QCheckBox(self.translator.t("auto_sync"))
        g_opts.addRow(self.translator.t("default_reminder"), self.default_rem_combo)
        g_opts.addRow("Auto Sync", self.auto_sync_check)
        gv.addLayout(g_opts)

        # Android Phone Reminder instructions box
        phone_box = QFrame()
        phone_box.setObjectName("subtlePanel")
        pv = QVBoxLayout(phone_box)
        pv.setContentsMargins(14, 12, 14, 12)
        pv.setSpacing(4)
        pt = QLabel(f"<b>{self.translator.t('phone_reminders_title')}</b>")
        pm = QLabel(
            "1. Install the official Google Calendar app on your Android phone.\n"
            "2. Sign in with the same Google Account connected above.\n"
            "3. Enable notifications in Android Settings and inside the Google Calendar app.\n"
            "4. Synced classes and study events automatically trigger phone alerts at your chosen reminder time."
        )
        pm.setWordWrap(True)
        pm.setObjectName("mutedText")
        pv.addWidget(pt)
        pv.addWidget(pm)
        gv.addWidget(phone_box)

        layout.addWidget(gcal_card)

        # === GENERAL SETTINGS CARD ===
        gen_card = QFrame()
        gen_card.setObjectName("card")
        form = QFormLayout(gen_card)
        form.setContentsMargins(20, 18, 20, 18)
        form.setSpacing(12)

        self.exam_date_edit = QDateEdit()
        self.exam_date_edit.setCalendarPopup(True)
        self.exam_date_edit.setDisplayFormat("yyyy-MM-dd")

        self.lang_combo = QComboBox()
        self.lang_combo.addItem("English", "en")
        self.lang_combo.addItem("සිංහල (Sinhala)", "si")

        self.theme_combo = QComboBox()
        self.theme_combo.addItem(self.translator.t("theme_light"), "light")
        self.theme_combo.addItem(self.translator.t("theme_dark"), "dark")

        self.notify_check = QCheckBox("Enable local Windows desktop notifications")
        self.tray_check = QCheckBox("Keep running in system tray when minimized")

        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("primaryButton")
        save_btn.clicked.connect(self._save_general)

        form.addRow(self.translator.t("exam_date"), self.exam_date_edit)
        form.addRow(self.translator.t("language"), self.lang_combo)
        form.addRow(self.translator.t("theme"), self.theme_combo)
        form.addRow(self.translator.t("notifications"), self.notify_check)
        form.addRow("Background Tray", self.tray_check)
        form.addRow("", save_btn)
        layout.addWidget(gen_card)

        # === SUBJECT MANAGEMENT CARD ===
        subj_card = QFrame()
        subj_card.setObjectName("card")
        sv = QVBoxLayout(subj_card)
        sv.setContentsMargins(20, 18, 20, 18)
        sv.setSpacing(10)
        subj_title = QLabel(self.translator.t("subjects"))
        subj_title.setObjectName("sectionTitle")
        sv.addWidget(subj_title)

        self.subject_list = QListWidget()
        self.subject_list.setMaximumHeight(160)
        sv.addWidget(self.subject_list)

        sbtns = QHBoxLayout()
        add_s = QPushButton("Add Subject")
        add_s.setObjectName("secondaryButton")
        add_s.clicked.connect(self._add_subject)
        edit_s = QPushButton("Rename Subject")
        edit_s.setObjectName("secondaryButton")
        edit_s.clicked.connect(self._rename_subject)
        del_s = QPushButton("Remove Subject")
        del_s.setObjectName("dangerButton")
        del_s.clicked.connect(self._delete_subject)
        sbtns.addWidget(add_s)
        sbtns.addWidget(edit_s)
        sbtns.addWidget(del_s)
        sbtns.addStretch(1)
        sv.addLayout(sbtns)
        layout.addWidget(subj_card)

        # === BACKUP & RESTORE CARD ===
        data_card = QFrame()
        data_card.setObjectName("card")
        dv = QVBoxLayout(data_card)
        dv.setContentsMargins(20, 18, 20, 18)
        dv.setSpacing(10)
        dt = QLabel("Backup, Restore & CSV Management")
        dt.setObjectName("sectionTitle")
        dv.addWidget(dt)

        row = QHBoxLayout()
        bkp_btn = QPushButton(self.translator.t("backup_db"))
        bkp_btn.setObjectName("primaryButton")
        bkp_btn.clicked.connect(self._backup_db)
        rst_btn = QPushButton(self.translator.t("restore_db"))
        rst_btn.setObjectName("secondaryButton")
        rst_btn.clicked.connect(self._restore_db)
        csv_btn = QPushButton("Open CSV Data Management")
        csv_btn.setObjectName("secondaryButton")
        csv_btn.clicked.connect(self.open_csv_requested.emit)
        row.addWidget(bkp_btn)
        row.addWidget(rst_btn)
        row.addWidget(csv_btn)
        row.addStretch(1)
        dv.addLayout(row)

        self.sync_info_lbl = QLabel("")
        self.sync_info_lbl.setObjectName("mutedText")
        dv.addWidget(self.sync_info_lbl)
        layout.addWidget(data_card)

        # === SOFTWARE UPDATES (GITHUB RELEASES) CARD ===
        upd_card = QFrame()
        upd_card.setObjectName("card")
        uv = QVBoxLayout(upd_card)
        uv.setContentsMargins(20, 18, 20, 18)
        uv.setSpacing(10)

        u_hdr = QHBoxLayout()
        self.upd_title_lbl = QLabel(self.translator.t("updates_title"))
        self.upd_title_lbl.setObjectName("sectionTitle")
        self.upd_ver_badge = QLabel(f"v{APP_VERSION}")
        self.upd_ver_badge.setObjectName("statusBadge")
        u_hdr.addWidget(self.upd_title_lbl)
        u_hdr.addStretch(1)
        u_hdr.addWidget(self.upd_ver_badge)
        uv.addLayout(u_hdr)

        self.upd_status_lbl = QLabel(
            "Checks published GitHub Releases on startup and verifies installers with SHA-256."
        )
        self.upd_status_lbl.setWordWrap(True)
        self.upd_status_lbl.setObjectName("mutedText")
        uv.addWidget(self.upd_status_lbl)

        u_form = QFormLayout()
        u_form.setSpacing(8)
        self.gh_owner_edit = QLineEdit()
        self.gh_owner_edit.setPlaceholderText(GITHUB_REPO_OWNER or "e.g. your-github-username")
        self.gh_repo_edit = QLineEdit()
        self.gh_repo_edit.setPlaceholderText(GITHUB_REPO_NAME)
        self.auto_update_check = QCheckBox(self.translator.t("auto_check_updates"))
        u_form.addRow("GitHub Owner", self.gh_owner_edit)
        u_form.addRow("Repository Name", self.gh_repo_edit)
        u_form.addRow("Startup Check", self.auto_update_check)
        uv.addLayout(u_form)

        u_btns = QHBoxLayout()
        u_btns.setSpacing(10)
        self.save_upd_btn = QPushButton("Save Update Settings")
        self.save_upd_btn.setObjectName("secondaryButton")
        self.save_upd_btn.clicked.connect(self._save_update_settings)

        self.check_upd_btn = QPushButton(self.translator.t("check_updates"))
        self.check_upd_btn.setObjectName("primaryButton")
        self.check_upd_btn.clicked.connect(self._check_updates_now)
        u_btns.addWidget(self.save_upd_btn)
        u_btns.addWidget(self.check_upd_btn)
        u_btns.addStretch(1)
        uv.addLayout(u_btns)
        layout.addWidget(upd_card)

        # === APPLICATION INFO ===
        info_card = QFrame()
        info_card.setObjectName("subtlePanel")
        iv = QVBoxLayout(info_card)
        iv.setContentsMargins(18, 14, 18, 14)
        iv.addWidget(QLabel(f"<b>{APP_NAME}</b>  v{APP_VERSION}"))
        iv.addWidget(QLabel(f"Local SQLite Database: {DB_PATH}"))
        iv.addWidget(QLabel(f"Google OAuth credentials path: {GOOGLE_CREDENTIALS_PATH}"))
        layout.addWidget(info_card)
        layout.addStretch(1)

        scroll.setWidget(container)
        outer.addWidget(scroll)

    def refresh(self) -> None:
        self.title_lbl.setText(self.translator.t("nav_settings"))
        self.gcal_title_lbl.setText(self.translator.t("google_calendar"))
        self.connect_gcal_btn.setText(self.translator.t("connect_google"))
        self.sync_gcal_btn.setText(self.translator.t("sync_now"))
        self.disconnect_gcal_btn.setText(self.translator.t("disconnect_google"))

        gs = self.google_service.get_status()
        if gs["connected"]:
            self.gcal_badge.setText(self.translator.t("google_connected"))
            email = gs["email"] or "Authorized Google Account"
            last_sync = gs["last_sync_at"] or "Not yet synced"
            self.gcal_status_lbl.setText(
                f"Account: {email} · Pending queue: {gs['pending_count']} · Last sync: {last_sync}"
            )
            self.connect_gcal_btn.setEnabled(False)
            self.disconnect_gcal_btn.setEnabled(True)
            self.sync_gcal_btn.setEnabled(True)
        else:
            self.gcal_badge.setText(self.translator.t("google_not_connected"))
            if gs["has_credentials"]:
                detail = (
                    f"Credentials JSON loaded · Pending queue: {gs['pending_count']} change(s). "
                    "Click Connect Google Account to sign in via your browser."
                )
            else:
                detail = (
                    f"Pending offline queue: {gs['pending_count']} change(s). "
                    "Select your Google OAuth JSON file below, then click Connect Google Account."
                )
            if gs["last_error"]:
                detail += f"\nLast notice: {gs['last_error']}"
            self.gcal_status_lbl.setText(detail)
            self.connect_gcal_btn.setEnabled(True)
            self.disconnect_gcal_btn.setEnabled(False)
            self.sync_gcal_btn.setEnabled(False)

        self.gcal_cred_lbl.setText(
            f"Credentials file found: {gs['credentials_path']}"
            if gs["has_credentials"]
            else f"Credentials file missing. Download Desktop App OAuth JSON from Google Cloud Console and place at: {gs['credentials_path']}"
        )

        rem_idx = self.default_rem_combo.findData(gs["default_reminder_minutes"])
        if rem_idx >= 0:
            self.default_rem_combo.setCurrentIndex(rem_idx)
        self.auto_sync_check.setChecked(gs["auto_sync"])

        exam_str = self.settings_repo.get("exam_date", "2027-08-02")
        self.exam_date_edit.setDate(QDate.fromString(exam_str, "yyyy-MM-dd"))

        lang = self.settings_repo.get("language", "en")
        idx = self.lang_combo.findData(lang)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)

        theme = self.settings_repo.get("theme", "light")
        t_idx = self.theme_combo.findData(theme)
        if t_idx >= 0:
            self.theme_combo.setCurrentIndex(t_idx)

        self.notify_check.setChecked(self.settings_repo.get("notifications_enabled", "true").lower() == "true")
        self.tray_check.setChecked(self.settings_repo.get("minimize_to_tray", "true").lower() == "true")

        self._subjects = self.subjects_repo.list_all()
        self.subject_list.clear()
        for subj in self._subjects:
            vis = get_subject_visual(subj["id"], subj["name"], self._theme)
            label = f"{subj['parent_group']} — {subj['name']}" if subj["parent_group"] else subj["name"]
            item = QListWidgetItem(label)
            pix = QPixmap(14, 14)
            pix.fill(QColor(vis["color"]))
            item.setIcon(QIcon(pix))
            item.setForeground(QColor(vis["text"]))
            self.subject_list.addItem(item)

        status = self.sync_service.get_status()
        self.sync_info_lbl.setText(
            f"Local Sync Queue: {status['pending_count']} pending change(s) · Mode: {status['mode']}"
        )

        self.upd_title_lbl.setText(self.translator.t("updates_title"))
        self.check_upd_btn.setText(self.translator.t("check_updates"))
        self.auto_update_check.setText(self.translator.t("auto_check_updates"))
        if self.update_service is not None:
            owner, repo = self.update_service.get_repo_config()
            self.gh_owner_edit.setText(owner)
            self.gh_repo_edit.setText(repo)
            self.auto_update_check.setChecked(self.update_service.is_auto_check_enabled())
            last_checked = self.settings_repo.get("update_last_checked_at", "")
            last_txt = f"Last checked: {last_checked}" if last_checked else "Last checked: Not yet checked"
            repo_txt = f"{owner}/{repo}" if owner and repo else "Repository owner not configured yet"
            self.upd_status_lbl.setText(f"Source: {repo_txt} · {last_txt}")

    def _select_credentials(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Google OAuth credentials.json", "", "JSON Files (*.json)"
        )
        if not file_path:
            return
        try:
            dest = self.google_service.import_credentials_file(file_path)
            self.refresh()
            reply = QMessageBox.question(
                self,
                "Credentials Saved",
                f"Credentials validated & saved to:\n{dest}\n\nConnect your Google Account now?",
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._connect_google()
        except GoogleCalendarError as exc:
            QMessageBox.warning(self, "Invalid Credentials File", str(exc))

    def _connect_google(self) -> None:
        if self._google_worker is not None and self._google_worker.isRunning():
            return
        self.connect_gcal_btn.setEnabled(False)
        self.connect_gcal_btn.setText("Waiting for Google sign-in...")
        self.gcal_status_lbl.setText(
            "Opening your default browser for Google sign-in. Complete authorization in the browser to connect."
        )
        self._google_worker = GoogleConnectWorker(self.google_service)
        self._google_worker.completed.connect(self._on_google_connected)
        self._google_worker.start()

    def _on_google_connected(self, ok: bool, email: str, error_msg: str) -> None:
        self.connect_gcal_btn.setText(self.translator.t("connect_google"))
        if ok:
            self.refresh()
            self.settings_changed.emit()
            QMessageBox.information(
                self,
                "Google Calendar Connected",
                f"Connected successfully as: {email or 'Google Account'}\n\n"
                "You can now click Sync Now to push your classes and study events.",
            )
        else:
            self.refresh()
            QMessageBox.warning(self, "Google Calendar Connection", error_msg or "Connection cancelled or failed.")

    def _sync_google(self) -> None:
        self.google_service.materialize_recurring_schedule_events()
        res = self.google_service.sync_pending()
        self.refresh()
        self.settings_changed.emit()
        if res["errors"]:
            QMessageBox.warning(self, "Sync Notice", "\n".join(res["errors"][:3]))
        else:
            QMessageBox.information(self, "Sync Complete", f"Synchronized {res['synced']} event(s) with Google Calendar.")

    def _disconnect_google(self) -> None:
        if QMessageBox.question(
            self,
            "Disconnect Google Calendar?",
            "Local study records and calendar events will remain safely in SQLite. Disconnect Google Account?",
        ) == QMessageBox.StandardButton.Yes:
            self.google_service.disconnect()
            self.refresh()
            self.settings_changed.emit()

    def _save_general(self) -> None:
        self.settings_repo.set("exam_date", self.exam_date_edit.date().toString("yyyy-MM-dd"))
        lang = str(self.lang_combo.currentData())
        self.settings_repo.set("language", lang)
        self.translator.set_language(lang)
        theme = str(self.theme_combo.currentData())
        self.settings_repo.set("theme", theme)
        self.settings_repo.set("notifications_enabled", "true" if self.notify_check.isChecked() else "false")
        self.settings_repo.set("minimize_to_tray", "true" if self.tray_check.isChecked() else "false")
        self.settings_repo.set("default_reminder_minutes", str(int(self.default_rem_combo.currentData())))
        self.settings_repo.set("google_auto_sync", "true" if self.auto_sync_check.isChecked() else "false")
        self.settings_changed.emit()
        QMessageBox.information(self, "Saved", "Settings updated successfully.")

    def _add_subject(self) -> None:
        name, ok = QInputDialog.getText(self, "Add Subject", "Subject name:")
        if ok and name.strip():
            group, _ = QInputDialog.getText(self, "Parent Group", "Optional group (e.g. Combined Mathematics):")
            try:
                self.subjects_repo.create(name.strip(), parent_group=group.strip())
                self.refresh()
                self.settings_changed.emit()
            except Exception as exc:
                QMessageBox.warning(self, "Subject Error", str(exc))

    def _rename_subject(self) -> None:
        idx = self.subject_list.currentRow()
        if idx < 0 or idx >= len(self._subjects):
            return
        subj = self._subjects[idx]
        name, ok = QInputDialog.getText(self, "Rename Subject", "New name:", text=subj["name"])
        if ok and name.strip():
            self.subjects_repo.update(subj["id"], name.strip(), subj["parent_group"], subj["color_hex"])
            self.refresh()
            self.settings_changed.emit()

    def _delete_subject(self) -> None:
        idx = self.subject_list.currentRow()
        if idx < 0 or idx >= len(self._subjects):
            return
        subj = self._subjects[idx]
        if QMessageBox.question(self, "Confirm Remove", f"Remove subject '{subj['name']}'?") == QMessageBox.StandardButton.Yes:
            self.subjects_repo.delete(subj["id"])
            self.refresh()
            self.settings_changed.emit()

    def _backup_db(self) -> None:
        dest_dir = QFileDialog.getExistingDirectory(self, "Select Backup Folder")
        if not dest_dir:
            return
        try:
            path = self.backup_service.create_backup(dest_dir)
            QMessageBox.information(self, "Backup Created", f"Database backup saved to:\n{path}")
        except Exception as exc:
            QMessageBox.warning(self, "Backup Error", str(exc))

    def _restore_db(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Select SQLite Backup", "", "SQLite DB (*.db)")
        if not file_path:
            return
        if QMessageBox.question(self, "Confirm Restore", "Restore this backup? A safety copy of the current database will be created first.") == QMessageBox.StandardButton.Yes:
            try:
                self.backup_service.restore_backup(file_path)
                self.refresh()
                self.settings_changed.emit()
                QMessageBox.information(self, "Restored", "Database restored successfully.")
            except Exception as exc:
                QMessageBox.warning(self, "Restore Error", str(exc))

    def _save_update_settings(self) -> None:
        if self.update_service is None:
            return
        owner = self.gh_owner_edit.text().strip() or GITHUB_REPO_OWNER
        repo = self.gh_repo_edit.text().strip() or GITHUB_REPO_NAME
        self.update_service.set_repo_config(owner, repo, self.auto_update_check.isChecked())
        self.refresh()
        QMessageBox.information(
            self,
            self.translator.t("updates_title"),
            "Update settings saved. Startup checks use public GitHub Releases.",
        )

    def _check_updates_now(self) -> None:
        if self.update_service is None:
            return
        owner = self.gh_owner_edit.text().strip() or GITHUB_REPO_OWNER
        repo = self.gh_repo_edit.text().strip() or GITHUB_REPO_NAME
        self.update_service.set_repo_config(owner, repo, self.auto_update_check.isChecked())
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        self.check_upd_btn.setEnabled(False)
        self.upd_status_lbl.setText("Checking GitHub Releases for a newer version...")
        self._update_worker = UpdateCheckWorker(self.update_service, force=True)
        self._update_worker.completed.connect(self._on_update_check_done)
        self._update_worker.start()

    def _on_update_check_done(self, info: object, status: str) -> None:
        self.check_upd_btn.setEnabled(True)
        self.refresh()
        self.upd_status_lbl.setText(status)
        if isinstance(info, UpdateInfo):
            dlg = UpdateDialog(info, self.update_service, self.translator, parent=self)
            dlg.install_requested.connect(self.install_update_requested.emit)
            dlg.exec()
        else:
            QMessageBox.information(self, self.translator.t("updates_title"), status)
