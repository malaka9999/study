"""Dynamic Light (White & Blue) and Dark (Deep Navy & Blue) QSS stylesheet builder.

Supports English and Sinhala Windows fonts (Segoe UI / Nirmala UI / Iskoola Pota).
"""

from __future__ import annotations

from config import get_palette


def build_stylesheet(theme: str = "light") -> str:
    """Build the complete application QSS stylesheet for 'light' or 'dark' mode."""
    p = get_palette(theme)
    is_dark = theme == "dark"
    accent_text = "#60A5FA" if is_dark else p["primary"]
    list_bg = p["input_bg"]

    return f"""
* {{
    font-family: "Segoe UI", "Nirmala UI", "Iskoola Pota", sans-serif;
    font-size: 13px;
    color: {p["text_main"]};
}}

QMainWindow, QWidget#rootWindow {{
    background-color: {p["bg_main"]};
}}

QWidget {{
    background-color: transparent;
}}

QDialog, QMessageBox, QInputDialog, QMenu {{
    background-color: {p["card"]};
    color: {p["text_main"]};
    border: 1px solid {p["border"]};
}}

QMenu::item {{
    padding: 6px 18px;
    color: {p["text_main"]};
}}

QMenu::item:selected {{
    background-color: {p["light_blue"]};
    color: {accent_text};
}}

QFrame#appShell {{
    background-color: {p["shell"]};
    border: 1px solid {p["border"]};
    border-radius: 18px;
}}

QFrame#sidebar {{
    background-color: {p["sidebar"]};
    border: 1px solid {p["border"]};
    border-radius: 16px;
}}

QLabel#brandBadge {{
    background-color: {p["primary"]};
    color: #FFFFFF;
    border-radius: 12px;
    font-size: 15px;
    font-weight: 700;
}}

QLabel#appTitle {{
    font-size: 14px;
    font-weight: 700;
    color: {p["text_main"]};
}}

QLabel#welcomeTitle {{
    font-size: 22px;
    font-weight: 700;
    color: {p["text_main"]};
}}

QLabel#pageTitle {{
    font-size: 22px;
    font-weight: 700;
    color: {p["text_main"]};
}}

QLabel#calendarHeading {{
    font-size: 20px;
    font-weight: 700;
    color: {accent_text};
}}

QLabel#sectionTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {p["text_main"]};
}}

QLabel#statusBadge {{
    background-color: {p["light_blue"]};
    color: {accent_text};
    border: 1px solid {p["border"]};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}}

QLabel#mutedText {{
    font-size: 12px;
    color: {p["text_muted"]};
}}

QLabel#metricValue {{
    font-size: 26px;
    font-weight: 700;
    color: {p["text_main"]};
}}

QLabel#clockLabel {{
    font-size: 18px;
    font-weight: 700;
    font-family: "Consolas", "Segoe UI", monospace;
    color: {accent_text};
    background-color: {p["light_blue"]};
    border: 1px solid {p["border"]};
    border-radius: 12px;
    padding: 6px 14px;
}}

QPushButton#navButton {{
    text-align: left;
    padding: 10px 16px;
    border: none;
    border-radius: 18px;
    background-color: transparent;
    color: {p["text_main"]};
    font-size: 13px;
    font-weight: 500;
}}

QPushButton#navButton:hover {{
    background-color: {p["sidebar_hover"]};
    color: {accent_text};
}}

QPushButton#navButton[active="true"] {{
    background-color: {p["primary"]};
    color: #FFFFFF;
    font-weight: 600;
}}

QPushButton#themeToggleButton {{
    background-color: {p["card"]};
    color: {accent_text};
    border: 1px solid {p["border"]};
    border-radius: 16px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#themeToggleButton:hover {{
    background-color: {p["light_blue"]};
    border: 1px solid {p["primary"]};
}}

QPushButton#viewPill {{
    background-color: {p["light_blue"]};
    color: {accent_text};
    border: 1px solid {p["border"]};
    border-radius: 15px;
    padding: 6px 18px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#viewPill:hover {{
    background-color: {p["sidebar_hover"]};
}}

QPushButton#viewPill[active="true"] {{
    background-color: {p["primary"]};
    color: #FFFFFF;
    border: 1px solid {p["primary"]};
}}

QPushButton#roundAddButton {{
    background-color: {p["primary"]};
    color: #FFFFFF;
    border: none;
    border-radius: 15px;
    min-width: 30px;
    max-width: 30px;
    min-height: 30px;
    max-height: 30px;
    font-size: 18px;
    font-weight: 700;
}}

QPushButton#roundAddButton:hover {{
    background-color: {p["primary_hover"]};
}}

QPushButton#quickSubjectButton {{
    background-color: {p["soft_card"]};
    color: {p["text_main"]};
    border: 1px solid {p["border"]};
    border-radius: 14px;
    padding: 12px 14px;
    font-size: 13px;
    font-weight: 600;
    text-align: left;
}}

QPushButton#quickSubjectButton:hover {{
    background-color: {p["light_blue"]};
    border: 1px solid {p["primary"]};
    color: {accent_text};
}}

QPushButton#presetButton {{
    background-color: {p["light_blue"]};
    color: {accent_text};
    border: 1px solid {p["border"]};
    border-radius: 12px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#presetButton:hover {{
    background-color: {p["sidebar_hover"]};
}}

QPushButton#primaryButton {{
    background-color: {p["primary"]};
    color: #FFFFFF;
    border: 1px solid {p["primary"]};
    border-radius: 14px;
    padding: 8px 18px;
    font-weight: 600;
}}

QPushButton#primaryButton:hover {{
    background-color: {p["primary_hover"]};
    border: 1px solid {p["primary_hover"]};
}}

QPushButton#primaryButton:disabled {{
    background-color: {p["light_blue"]};
    color: {p["text_muted"]};
    border: 1px solid {p["border"]};
}}

QPushButton#secondaryButton {{
    background-color: {p["card"]};
    color: {p["text_main"]};
    border: 1px solid {p["border"]};
    border-radius: 14px;
    padding: 7px 14px;
    font-weight: 500;
}}

QPushButton#secondaryButton:hover {{
    background-color: {p["light_blue"]};
    color: {accent_text};
    border: 1px solid {p["primary"]};
}}

QPushButton#secondaryButton:disabled {{
    color: {p["text_muted"]};
}}

QPushButton#dangerButton {{
    background-color: {p["card"]};
    color: {p["text_muted"]};
    border: 1px solid {p["border"]};
    border-radius: 14px;
    padding: 7px 14px;
    font-weight: 500;
}}

QPushButton#dangerButton:hover {{
    background-color: {p["light_blue"]};
    color: {p["text_main"]};
    border: 1px solid {p["primary"]};
}}

QFrame#card {{
    background-color: {p["card"]};
    border: 1px solid {p["border"]};
    border-radius: 20px;
}}

QFrame#softCard {{
    background-color: {p["soft_card"]};
    border: 1px solid {p["border"]};
    border-radius: 16px;
}}

QFrame#subtlePanel {{
    background-color: {p["light_blue"]};
    border: 1px solid {p["border"]};
    border-radius: 16px;
}}

QLineEdit, QTextEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox, QDoubleSpinBox {{
    background-color: {p["input_bg"]};
    border: 1px solid {p["border"]};
    border-radius: 10px;
    padding: 7px 10px;
    color: {p["text_main"]};
}}

QComboBox QAbstractItemView {{
    background-color: {p["card"]};
    color: {p["text_main"]};
    border: 1px solid {p["border"]};
    selection-background-color: {p["light_blue"]};
    selection-color: {accent_text};
}}

QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus {{
    border: 1px solid {p["primary"]};
}}

QListWidget {{
    background-color: {list_bg};
    border: 1px solid {p["border"]};
    border-radius: 12px;
    color: {p["text_main"]};
    padding: 4px;
}}

QListWidget::item:selected {{
    background-color: {p["light_blue"]};
    color: {accent_text};
    border-radius: 6px;
}}

QTableWidget {{
    background-color: {p["card"]};
    border: 1px solid {p["border"]};
    border-radius: 14px;
    gridline-color: {p["gridline"]};
    selection-background-color: {p["light_blue"]};
    selection-color: {p["text_main"]};
    color: {p["text_main"]};
}}

QHeaderView::section {{
    background-color: {p["soft_card"]};
    color: {p["text_muted"]};
    font-weight: 600;
    font-size: 12px;
    padding: 9px 10px;
    border: none;
    border-bottom: 1px solid {p["border"]};
}}

QTabWidget::pane {{
    border: 1px solid {p["border"]};
    border-radius: 14px;
    background-color: {p["card"]};
}}

QTabBar::tab {{
    background-color: {p["soft_card"]};
    color: {p["text_muted"]};
    padding: 8px 16px;
    border: 1px solid {p["border"]};
    border-bottom: none;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    margin-right: 4px;
    font-weight: 500;
}}

QTabBar::tab:selected {{
    background-color: {p["card"]};
    color: {accent_text};
    font-weight: 600;
}}

QCheckBox {{
    color: {p["text_main"]};
    spacing: 9px;
}}

QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 2px solid {p["primary"]};
    background-color: {p["input_bg"]};
}}

QCheckBox::indicator:hover {{
    background-color: {p["light_blue"]};
}}

QCheckBox::indicator:checked {{
    background-color: {p["primary"]};
    border: 2px solid {p["primary"]};
}}

QCalendarWidget QWidget {{
    background-color: {p["card"]};
    color: {p["text_main"]};
}}

QCalendarWidget QAbstractItemView:enabled {{
    selection-background-color: {p["primary"]};
    selection-color: #FFFFFF;
    background-color: {p["card"]};
    color: {p["text_main"]};
}}

QCalendarWidget QWidget#qt_calendar_navigationbar {{
    background-color: {p["soft_card"]};
    border-bottom: 1px solid {p["border"]};
}}

QScrollArea {{
    background-color: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: {p["soft_card"]};
    width: 8px;
    border-radius: 4px;
}}

QScrollBar::handle:vertical {{
    background: {p["border"]};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: {p["primary"]};
}}

QScrollBar:horizontal {{
    background: {p["soft_card"]};
    height: 8px;
    border-radius: 4px;
}}

QScrollBar::handle:horizontal {{
    background: {p["border"]};
    border-radius: 4px;
    min-width: 24px;
}}

QFrame#statCard {{
    background-color: {p["card"]};
    border: 1px solid {p["border"]};
    border-radius: 18px;
}}

QFrame#statCard:hover {{
    border: 1px solid {p["primary"]};
}}

QFrame#questionCard {{
    background-color: {p["card"]};
    border: 1px solid {p["border"]};
    border-radius: 16px;
}}

QFrame#questionCard:hover {{
    border: 1px solid {p["primary"]};
}}

QFrame#badgeCard {{
    background-color: {p["soft_card"]};
    border: 1px solid {p["border"]};
    border-radius: 14px;
}}

QLabel#statValue {{
    font-size: 24px;
    font-weight: 700;
    color: {p["text_main"]};
}}

QLabel#statTitle {{
    font-size: 12px;
    font-weight: 600;
    color: {p["text_muted"]};
}}

QPushButton#mcqOption {{
    background-color: {p["soft_card"]};
    color: {p["text_main"]};
    border: 1px solid {p["border"]};
    border-radius: 10px;
    padding: 5px 12px;
    font-weight: 600;
    min-width: 38px;
}}

QPushButton#mcqOption:hover {{
    border: 1px solid {p["primary"]};
    background-color: {p["light_blue"]};
}}

QPushButton#mcqOption[selected="true"] {{
    background-color: {p["primary"]};
    color: #FFFFFF;
    border: 1px solid {p["primary"]};
}}
"""


LIGHT_QSS = build_stylesheet("light")
DARK_QSS = build_stylesheet("dark")


def get_stylesheet(theme: str = "light") -> str:
    return DARK_QSS if theme == "dark" else LIGHT_QSS
