"""Dedicated CSV Data Management view for previewed imports, updates, exports, and templates."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pathlib import Path

from database.repositories import SettingsRepository
from i18n.translations import Translator
from services.csv_service import CsvService, ENTITY_SCHEMAS, ImportPreview


class CsvView(QWidget):
    EXPORT_TARGETS = [
        ("daily_tasks", "Daily Tasks"),
        ("online_classes", "Online Classes"),
        ("past_papers", "Past Papers"),
        ("teacher_papers", "Teacher Papers"),
        ("study_sessions", "Study Sessions"),
        ("weekly_study_hours", "Weekly Study Hours"),
        ("all_records", "All Application Records"),
    ]

    def __init__(
        self,
        csv_service: CsvService,
        translator: Translator,
        settings_repo: SettingsRepository | None = None,
    ) -> None:
        super().__init__()
        self.csv_service = csv_service
        self.translator = translator
        self.settings_repo = settings_repo
        self._preview: ImportPreview | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        self.title_lbl = QLabel(self.translator.t("nav_csv"))
        self.title_lbl.setObjectName("pageTitle")
        layout.addWidget(self.title_lbl)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_import_tab(), self.translator.t("import_csv"))
        self.tabs.addTab(self._build_export_tab(), self.translator.t("export_csv"))
        layout.addWidget(self.tabs, 1)

    def _build_import_tab(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        top = QHBoxLayout()
        top.addWidget(QLabel("Dataset:"))
        self.import_type_combo = QComboBox()
        for key, schema in ENTITY_SCHEMAS.items():
            self.import_type_combo.addItem(schema["label"], key)
        top.addWidget(self.import_type_combo)

        self.select_file_btn = QPushButton("Select CSV File")
        self.select_file_btn.setObjectName("primaryButton")
        self.select_file_btn.clicked.connect(self._select_and_preview_csv)
        top.addWidget(self.select_file_btn)

        self.template_btn = QPushButton(self.translator.t("download_template"))
        self.template_btn.setObjectName("secondaryButton")
        self.template_btn.clicked.connect(self._download_template)
        top.addWidget(self.template_btn)
        top.addStretch(1)
        layout.addLayout(top)

        mode_box = QFrame()
        mode_box.setObjectName("subtlePanel")
        mode_layout = QHBoxLayout(mode_box)
        mode_layout.setContentsMargins(14, 10, 14, 10)
        self.mode_add_radio = QRadioButton(self.translator.t("add_new_only"))
        self.mode_update_radio = QRadioButton(self.translator.t("update_existing"))
        self.mode_update_radio.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.mode_add_radio)
        group.addButton(self.mode_update_radio)
        mode_layout.addWidget(self.mode_add_radio)
        mode_layout.addWidget(self.mode_update_radio)
        mode_layout.addStretch(1)
        layout.addWidget(mode_box)

        self.preview_summary = QLabel("Select a CSV file to validate columns, check duplicates, and preview changes.")
        self.preview_summary.setObjectName("mutedText")
        layout.addWidget(self.preview_summary)

        self.preview_table = QTableWidget(0, 4)
        self.preview_table.setHorizontalHeaderLabels(["Row", "Action", "Record Preview", "Validation Errors"])
        self.preview_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.preview_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.preview_table, 1)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.confirm_btn = QPushButton(self.translator.t("confirm_import"))
        self.confirm_btn.setObjectName("primaryButton")
        self.confirm_btn.setEnabled(False)
        self.confirm_btn.clicked.connect(self._confirm_import)
        bottom.addWidget(self.confirm_btn)
        layout.addLayout(bottom)
        return panel

    def _build_export_tab(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        note = QLabel(
            "All exports use UTF-8 encoding with BOM for full Microsoft Excel and Sinhala Unicode compatibility."
        )
        note.setObjectName("mutedText")
        layout.addWidget(note)

        form_row = QHBoxLayout()
        form_row.addWidget(QLabel("Export Dataset:"))
        self.export_type_combo = QComboBox()
        for key, label in self.EXPORT_TARGETS:
            self.export_type_combo.addItem(label, key)
        form_row.addWidget(self.export_type_combo)
        form_row.addStretch(1)
        layout.addLayout(form_row)

        date_row = QHBoxLayout()
        date_row.addWidget(QLabel("Start Date (optional):"))
        self.start_date_input = QLineEdit()
        self.start_date_input.setPlaceholderText("YYYY-MM-DD")
        self.start_date_input.setMaximumWidth(160)
        date_row.addWidget(self.start_date_input)
        date_row.addSpacing(12)
        date_row.addWidget(QLabel("End Date (optional):"))
        self.end_date_input = QLineEdit()
        self.end_date_input.setPlaceholderText("YYYY-MM-DD")
        self.end_date_input.setMaximumWidth(160)
        date_row.addWidget(self.end_date_input)
        date_row.addStretch(1)
        layout.addLayout(date_row)

        export_btn = QPushButton("Export to CSV")
        export_btn.setObjectName("primaryButton")
        export_btn.setMaximumWidth(200)
        export_btn.clicked.connect(self._export_csv)
        layout.addWidget(export_btn)
        layout.addStretch(1)
        return panel

    def _last_dir(self) -> str:
        return self.settings_repo.get("last_csv_dir", "") if self.settings_repo else ""

    def _remember_dir(self, file_path: str) -> None:
        if self.settings_repo and file_path:
            self.settings_repo.set("last_csv_dir", str(Path(file_path).resolve().parent))

    def _select_and_preview_csv(self) -> None:
        entity_type = self.import_type_combo.currentData()
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select CSV File", self._last_dir(), "CSV Files (*.csv)"
        )
        if not file_path:
            return
        self._remember_dir(file_path)
        try:
            preview = self.csv_service.preview_import(entity_type, file_path)
            self._preview = preview
            self._render_preview(preview)
        except Exception as exc:
            QMessageBox.warning(self, "CSV Error", str(exc))

    def _render_preview(self, preview: ImportPreview) -> None:
        if preview.missing_columns:
            self.preview_summary.setText(
                f"Missing required columns: {', '.join(preview.missing_columns)}"
            )
            self.confirm_btn.setEnabled(False)
        else:
            self.preview_summary.setText(
                f"Rows: {len(preview.rows)}  |  Valid: {preview.valid_count}  |  "
                f"Existing IDs: {preview.duplicate_count}  |  Errors: {preview.error_count}"
            )
            self.confirm_btn.setEnabled(preview.valid_count > 0)

        self.preview_table.setRowCount(len(preview.rows))
        for i, row in enumerate(preview.rows):
            summary = " · ".join(f"{k}={v}" for k, v in list(row.data.items())[:4] if v)
            self.preview_table.setItem(i, 0, QTableWidgetItem(str(row.row_number)))
            self.preview_table.setItem(i, 1, QTableWidgetItem(row.action.upper()))
            self.preview_table.setItem(i, 2, QTableWidgetItem(summary))
            self.preview_table.setItem(i, 3, QTableWidgetItem("; ".join(row.errors) or "OK"))

    def _confirm_import(self) -> None:
        if not self._preview:
            return
        mode = "update" if self.mode_update_radio.isChecked() else "add_only"
        try:
            summary = self.csv_service.apply_import(self._preview, mode=mode)
            QMessageBox.information(
                self,
                "Import Summary",
                f"Inserted: {summary.inserted}\n"
                f"Updated: {summary.updated}\n"
                f"Skipped duplicates: {summary.skipped_duplicates}\n"
                f"Skipped errors: {summary.skipped_errors}",
            )
            self._preview = None
            self.preview_table.setRowCount(0)
            self.confirm_btn.setEnabled(False)
            self.preview_summary.setText("Import complete. Existing unrelated records were preserved.")
        except Exception as exc:
            QMessageBox.warning(self, "Import Failed", str(exc))

    def _download_template(self) -> None:
        entity_type = self.import_type_combo.currentData()
        default_name = f"{entity_type}_template.csv"
        initial = str(Path(self._last_dir()) / default_name) if self._last_dir() else default_name
        dest, _ = QFileDialog.getSaveFileName(self, "Save Sample CSV Template", initial, "CSV Files (*.csv)")
        if not dest:
            return
        self._remember_dir(dest)
        try:
            self.csv_service.write_sample_template(entity_type, dest)
            QMessageBox.information(self, "Template Saved", f"Sample CSV template saved to:\n{dest}")
        except Exception as exc:
            QMessageBox.warning(self, "Save Error", str(exc))

    def _export_csv(self) -> None:
        export_type = self.export_type_combo.currentData()
        default_name = f"{export_type}.csv"
        initial = str(Path(self._last_dir()) / default_name) if self._last_dir() else default_name
        dest, _ = QFileDialog.getSaveFileName(self, "Export CSV", initial, "CSV Files (*.csv)")
        if not dest:
            return
        self._remember_dir(dest)
        start_d = self.start_date_input.text().strip() or None
        end_d = self.end_date_input.text().strip() or None
        try:
            count = self.csv_service.export_data(export_type, dest, start_d, end_d)
            QMessageBox.information(self, "Export Complete", f"Exported {count} row(s) with UTF-8 BOM to:\n{dest}")
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))

    def refresh(self) -> None:
        self.title_lbl.setText(self.translator.t("nav_csv"))
