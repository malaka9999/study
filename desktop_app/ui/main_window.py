"""Main application window matching Reference Screenshots 1 & 2 (floating rounded sidebar + white shell)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from config import APP_NAME, DEFAULT_THEME, ICON_PATH
from database.db import DatabaseManager
from database.repositories import (
    AnalyticsRepository,
    CalendarEventRepository,
    ClassRepository,
    DailyPracticeRepository,
    DailyQuestionBankRepository,
    PaperRepository,
    QuestionRepository,
    SettingsRepository,
    StudySessionRepository,
    SubjectRepository,
    TaskRepository,
    TaskTemplateRepository,
    TimetableRepository,
)
from i18n.translations import Translator
from services.backup_service import BackupService
from services.csv_service import CsvService
from services.gamification_service import GamificationService
from services.google_calendar_service import GoogleCalendarService
from services.notification_service import NotificationService
from services.pdf_service import PdfService
from services.sync_service import SyncService
from services.update_service import UpdateError, UpdateInfo, UpdateService
from ui.calendar_view import CalendarView
from ui.classes_view import ClassesView
from ui.csv_view import CsvView
from ui.daily_questions_view import DailyQuestionsView
from ui.dashboard_view import DashboardView
from ui.papers_view import PapersView
from ui.settings_view import SettingsView
from ui.styles import get_stylesheet
from ui.tasks_view import TasksView
from ui.timer_fullscreen import FullscreenTimerWindow
from ui.tracker_view import TrackerView
from ui.update_dialog import UpdateCheckWorker, UpdateDialog


class MainWindow(QMainWindow):
    def __init__(self, db: DatabaseManager) -> None:
        super().__init__()
        self.db = db
        self.subjects_repo = SubjectRepository(db)
        self.tasks_repo = TaskRepository(db)
        self.templates_repo = TaskTemplateRepository(db)
        self.sessions_repo = StudySessionRepository(db)
        self.classes_repo = ClassRepository(db)
        self.timetable_repo = TimetableRepository(db)
        self.calendar_repo = CalendarEventRepository(db)
        self.papers_repo = PaperRepository(db)
        self.questions_repo = QuestionRepository(db)
        self.daily_repo = DailyPracticeRepository(db)
        self.daily_bank_repo = DailyQuestionBankRepository(db)
        self.analytics_repo = AnalyticsRepository(db)
        self.settings_repo = SettingsRepository(db)

        self.sessions_repo.recover_interrupted_sessions()

        self.translator = Translator(self.settings_repo.get("language", "en"))
        self.csv_service = CsvService(db)
        self.backup_service = BackupService(db)
        self.pdf_service = PdfService()
        self.sync_service = SyncService(db)
        self.google_service = GoogleCalendarService(db)
        self.gamification = GamificationService(db)
        self.update_service = UpdateService(db)
        self._startup_update_worker: UpdateCheckWorker | None = None
        self._manual_update_worker: UpdateCheckWorker | None = None

        self.setWindowTitle(APP_NAME)
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.resize(min(1340, max(900, avail.width() - 24)), min(820, max(620, avail.height() - 24)))
        else:
            self.resize(1240, 760)
        self.setMinimumSize(780, 540)

        self._nav_buttons: dict[str, QPushButton] = {}
        self._build_ui()
        self._apply_theme(self.settings_repo.get("theme", DEFAULT_THEME))
        self._setup_tray()
        self._setup_notifications()
        self._switch_page("dashboard")
        QTimer.singleShot(2500, self._check_updates_on_startup)

    def _build_ui(self) -> None:
        # Outer background framing a clean rounded shell
        root = QWidget()
        root.setObjectName("rootWindow")
        self.setCentralWidget(root)

        frame_layout = QHBoxLayout(root)
        frame_layout.setContentsMargins(4, 4, 4, 4)

        shell = QFrame()
        shell.setObjectName("appShell")
        outer = QHBoxLayout(shell)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(8)
        frame_layout.addWidget(shell)

        # Floating rounded sidebar card
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(206)
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(12, 16, 12, 14)
        sb.setSpacing(5)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        badge = QLabel("A/L")
        badge.setObjectName("brandBadge")
        badge.setFixedSize(38, 38)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.brand_label = QLabel(self.translator.t("app_title"))
        self.brand_label.setObjectName("appTitle")
        self.brand_label.setWordWrap(True)
        brand_row.addWidget(badge)
        brand_row.addWidget(self.brand_label, 1)
        sb.addLayout(brand_row)
        sb.addSpacing(14)

        # Exact 7 sidebar sections requested in Part 3
        nav_items = [
            ("dashboard", "nav_dashboard"),
            ("daily_questions", "nav_daily_questions"),
            ("calendar", "nav_calendar"),
            ("tasks", "nav_tasks"),
            ("tracker", "nav_tracker"),
            ("classes", "nav_classes"),
            ("papers", "nav_papers"),
            ("settings", "nav_settings"),
        ]
        for key, label_key in nav_items:
            btn = QPushButton(self.translator.t(label_key))
            btn.setObjectName("navButton")
            btn.clicked.connect(lambda _=False, k=key: self._switch_page(k))
            sb.addWidget(btn)
            self._nav_buttons[key] = btn

        sb.addStretch(1)

        csv_btn = QPushButton(self.translator.t("nav_csv"))
        csv_btn.setObjectName("navButton")
        csv_btn.clicked.connect(lambda: self._switch_page("csv"))
        self._nav_buttons["csv"] = csv_btn
        sb.addWidget(csv_btn)

        self.theme_btn = QPushButton("")
        self.theme_btn.setObjectName("themeToggleButton")
        self.theme_btn.clicked.connect(self._toggle_theme)
        sb.addWidget(self.theme_btn)

        self.timer_shortcut_btn = QPushButton(self.translator.t("open_timer"))
        self.timer_shortcut_btn.setObjectName("primaryButton")
        self.timer_shortcut_btn.clicked.connect(lambda: self._open_fullscreen_timer("", False))
        sb.addWidget(self.timer_shortcut_btn)

        outer.addWidget(sidebar)

        self.stack = QStackedWidget()
        self.dashboard_view = DashboardView(
            self.subjects_repo,
            self.tasks_repo,
            self.templates_repo,
            self.sessions_repo,
            self.classes_repo,
            self.settings_repo,
            self.calendar_repo,
            self.google_service,
            self.translator,
            papers_repo=self.papers_repo,
            questions_repo=self.questions_repo,
            daily_repo=self.daily_repo,
            analytics_repo=self.analytics_repo,
            gamification=self.gamification,
        )
        self.dashboard_view.open_timer_requested.connect(self._open_fullscreen_timer)
        self.dashboard_view.open_calendar_requested.connect(lambda: self._switch_page("calendar"))
        self.dashboard_view.open_settings_requested.connect(lambda: self._switch_page("settings"))
        self.dashboard_view.open_papers_requested.connect(lambda: self._switch_page("papers"))
        self.dashboard_view.open_daily_questions_requested.connect(lambda: self._switch_page("daily_questions"))
        self.dashboard_view.open_tasks_requested.connect(lambda: self._switch_page("tasks"))

        self.daily_questions_view = DailyQuestionsView(self.daily_bank_repo, self.translator)
        self.daily_questions_view.data_changed.connect(self.dashboard_view.refresh)

        self.calendar_view = CalendarView(
            self.calendar_repo,
            self.classes_repo,
            self.timetable_repo,
            self.tasks_repo,
            self.subjects_repo,
            self.settings_repo,
            self.google_service,
            self.translator,
        )
        self.calendar_view.data_changed.connect(self.dashboard_view.refresh)

        self.tasks_view = TasksView(self.tasks_repo, self.templates_repo, self.subjects_repo, self.translator)
        self.tracker_view = TrackerView(self.sessions_repo, self.translator)
        self.classes_view = ClassesView(self.classes_repo, self.subjects_repo, self.translator)
        self.papers_view = PapersView(
            self.papers_repo,
            self.subjects_repo,
            self.pdf_service,
            self.translator,
            questions_repo=self.questions_repo,
            csv_service=self.csv_service,
            gamification=self.gamification,
        )
        self.papers_view.data_changed.connect(self.dashboard_view.refresh)
        self.csv_view = CsvView(self.csv_service, self.translator, self.settings_repo)
        self.settings_view = SettingsView(
            self.settings_repo,
            self.subjects_repo,
            self.backup_service,
            self.sync_service,
            self.google_service,
            self.translator,
            update_service=self.update_service,
        )
        self.settings_view.settings_changed.connect(self._on_settings_changed)
        self.settings_view.open_csv_requested.connect(lambda: self._switch_page("csv"))
        self.settings_view.install_update_requested.connect(self._install_downloaded_update)

        self.views: dict[str, QWidget] = {
            "dashboard": self.dashboard_view,
            "daily_questions": self.daily_questions_view,
            "calendar": self.calendar_view,
            "tasks": self.tasks_view,
            "tracker": self.tracker_view,
            "classes": self.classes_view,
            "papers": self.papers_view,
            "csv": self.csv_view,
            "settings": self.settings_view,
        }
        for view in self.views.values():
            self.stack.addWidget(view)

        outer.addWidget(self.stack, 1)

        self.timer_window = FullscreenTimerWindow(self.subjects_repo, self.sessions_repo, self.translator)
        self.timer_window.session_finished.connect(self._after_timer_exit)

    def _setup_tray(self) -> None:
        icon = QIcon(str(ICON_PATH)) if ICON_PATH.exists() else self.style().standardIcon(QStyle.StandardPixmap.SP_DesktopIcon)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        show_action = QAction("Open A/L Study Manager", self)
        show_action.triggered.connect(self.showNormal)
        timer_action = QAction("Open Focus Timer", self)
        timer_action.triggered.connect(lambda: self._open_fullscreen_timer("", False))
        update_action = QAction(self.translator.t("check_updates"), self)
        update_action.triggered.connect(self._manual_check_updates)
        quit_action = QAction("Exit", self)
        quit_action.triggered.connect(self._force_quit)
        menu.addAction(show_action)
        menu.addAction(timer_action)
        menu.addAction(update_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def _setup_notifications(self) -> None:
        self.notifier = NotificationService(self.db, self._show_notification)
        self.notify_timer = QTimer(self)
        self.notify_timer.setInterval(30_000)
        self.notify_timer.timeout.connect(self.notifier.check_and_dispatch)
        self.notify_timer.start()

    def _show_notification(self, title: str, message: str) -> None:
        if self.tray.isVisible():
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 6000)

    def _switch_page(self, key: str) -> None:
        target = self.views.get(key)
        if not target:
            return
        self.stack.setCurrentWidget(target)
        for k, btn in self._nav_buttons.items():
            btn.setProperty("active", "true" if k == key else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if hasattr(target, "refresh"):
            target.refresh()

    def _open_fullscreen_timer(self, subject_id: str = "", auto_start: bool = False) -> None:
        self.timer_window.open_fullscreen(subject_id=subject_id or None, auto_start=auto_start)

    def _after_timer_exit(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.dashboard_view.refresh()
        self.tracker_view.refresh()

    def _apply_theme(self, theme: str) -> None:
        normalized = "dark" if theme == "dark" else "light"
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(get_stylesheet(normalized))
        self.theme_btn.setText(
            self.translator.t("theme_light") if normalized == "dark" else self.translator.t("theme_dark")
        )
        self.calendar_view.grid_canvas.set_theme(normalized)
        self.dashboard_view.set_theme(normalized)
        self.daily_questions_view.set_theme(normalized)
        self.papers_view.set_theme(normalized)
        self.tasks_view.set_theme(normalized)
        self.classes_view.set_theme(normalized)
        self.tracker_view.set_theme(normalized)
        self.settings_view.set_theme(normalized)
        self.timer_window.apply_theme(normalized)

    def _toggle_theme(self) -> None:
        current = self.settings_repo.get("theme", DEFAULT_THEME)
        next_theme = "light" if current == "dark" else "dark"
        self.settings_repo.set("theme", next_theme)
        self._apply_theme(next_theme)
        self.calendar_view.refresh()
        self.settings_view.refresh()

    def _on_settings_changed(self) -> None:
        self.brand_label.setText(self.translator.t("app_title"))
        labels = {
            "dashboard": "nav_dashboard",
            "daily_questions": "nav_daily_questions",
            "calendar": "nav_calendar",
            "tasks": "nav_tasks",
            "tracker": "nav_tracker",
            "classes": "nav_classes",
            "papers": "nav_papers",
            "csv": "nav_csv",
            "settings": "nav_settings",
        }
        for key, label_key in labels.items():
            self._nav_buttons[key].setText(self.translator.t(label_key))
        self.timer_shortcut_btn.setText(self.translator.t("open_timer"))
        self._apply_theme(self.settings_repo.get("theme", DEFAULT_THEME))
        self.dashboard_view.refresh()
        self.daily_questions_view.refresh()
        self.papers_view.refresh()
        self.calendar_view.refresh()
        self.tracker_view.refresh()

    def _check_updates_on_startup(self) -> None:
        if self._startup_update_worker is not None and self._startup_update_worker.isRunning():
            return
        self._startup_update_worker = UpdateCheckWorker(self.update_service, force=False)
        self._startup_update_worker.completed.connect(self._on_startup_update_result)
        self._startup_update_worker.start()

    def _on_startup_update_result(self, info: object, _status: str) -> None:
        if isinstance(info, UpdateInfo):
            self._open_update_dialog(info)

    def _manual_check_updates(self) -> None:
        if self._manual_update_worker is not None and self._manual_update_worker.isRunning():
            return
        self._manual_update_worker = UpdateCheckWorker(self.update_service, force=True)
        self._manual_update_worker.completed.connect(self._on_manual_update_result)
        self._manual_update_worker.start()

    def _on_manual_update_result(self, info: object, status: str) -> None:
        self.showNormal()
        self.activateWindow()
        if isinstance(info, UpdateInfo):
            self._open_update_dialog(info)
        else:
            QMessageBox.information(self, self.translator.t("updates_title"), status)

    def _open_update_dialog(self, info: UpdateInfo) -> None:
        dlg = UpdateDialog(info, self.update_service, self.translator, parent=self)
        dlg.install_requested.connect(self._install_downloaded_update)
        dlg.exec()

    def _install_downloaded_update(self, installer_path_str: str) -> None:
        installer_path = Path(installer_path_str)
        self.timer_window.persist_if_active()
        try:
            self.update_service.launch_installer(installer_path)
        except (UpdateError, OSError) as exc:
            QMessageBox.warning(
                self,
                self.translator.t("updates_title"),
                f"Could not launch the verified installer automatically:\n{exc}\n\n"
                f"You can run it manually from:\n{installer_path}",
            )
            return
        self._allow_close = True
        self.classes_view.shutdown()
        self.update_service.close()
        self.db.close()
        if self.tray.isVisible():
            self.tray.hide()
        QTimer.singleShot(150, QApplication.quit)

    def _force_quit(self) -> None:
        self.timer_window.persist_if_active()
        self._allow_close = True
        self.classes_view.shutdown()
        self.update_service.close()
        self.db.close()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.timer_window.persist_if_active()
        minimize = self.settings_repo.get("minimize_to_tray", "true").lower() == "true"
        if minimize and not getattr(self, "_allow_close", False) and self.tray.isVisible():
            event.ignore()
            self.hide()
            self._show_notification(APP_NAME, "Running in background for local study reminders.")
            return
        self.classes_view.shutdown()
        self.update_service.close()
        self.db.close()
        event.accept()
