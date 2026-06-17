"""Dark dynamic UI theme for the PySide6 interface."""

from __future__ import annotations


COLORS = {
    "bg": "#020716",
    "bg_2": "#071329",
    "panel": "rgba(8, 13, 25, 224)",
    "panel_strong": "rgba(4, 9, 19, 242)",
    "line": "rgba(236, 236, 241, 58)",
    "line_soft": "rgba(236, 236, 241, 22)",
    "text": "#ececf1",
    "muted": "#9ca3af",
    "accent": "#10a37f",
    "accent_soft": "#6ee7c8",
    "cyan": "#8fdcff",
    "seafoam": "#10a37f",
    "violet": "#a78bfa",
    "danger": "#ff6b6b",
}


APP_QSS = """
QWidget {
    color: #ececf1;
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 13px;
}
QFrame#GlassPanel {
    background: rgba(8, 13, 25, 226);
    border: 1px solid rgba(236, 236, 241, 38);
    border-radius: 8px;
}
QFrame#SurfacePanel {
    background: rgba(10, 17, 32, 216);
    border: 1px solid rgba(236, 236, 241, 32);
    border-radius: 8px;
}
QFrame#LoginPanel {
    background: rgba(4, 10, 22, 238);
    border: 1px solid rgba(244, 248, 255, 46);
    border-radius: 8px;
}
QFrame#DetailPopup {
    background: rgba(7, 13, 26, 246);
    border: 1px solid rgba(16, 163, 127, 120);
    border-radius: 8px;
}
QLabel#DetailTitle {
    font-size: 16px;
    font-weight: 700;
    color: #f7f7f8;
}
QFrame#SideRail {
    background: rgba(4, 9, 19, 240);
    border-right: 1px solid rgba(236, 236, 241, 28);
}
QLabel#Title {
    font-size: 24px;
    font-weight: 700;
    color: #f7f7f8;
}
QLabel#LoginTitle {
    font-size: 42px;
    font-weight: 800;
    color: #f7f7f8;
    letter-spacing: 0px;
}
QLabel#Subtle {
    color: #9ca3af;
}
QPushButton {
    background: rgba(32, 33, 35, 232);
    border: 1px solid rgba(236, 236, 241, 42);
    border-radius: 8px;
    padding: 10px 15px;
    color: #ececf1;
}
QPushButton:hover {
    background: rgba(46, 47, 53, 238);
    border-color: rgba(236, 236, 241, 74);
}
QPushButton:pressed {
    background: rgba(38, 39, 44, 245);
}
QPushButton#NavButton {
    text-align: left;
    padding: 12px 14px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: transparent;
    color: #aab0ba;
}
QPushButton#NavButton:hover {
    background: rgba(32, 33, 35, 220);
    border-color: rgba(236, 236, 241, 24);
}
QPushButton#NavButton:checked {
    color: #f7f7f8;
    background: rgba(16, 163, 127, 36);
    border-color: rgba(16, 163, 127, 118);
}
QPushButton#PrimaryButton {
    font-weight: 700;
    color: #ffffff;
    background: #10a37f;
    border-color: rgba(16, 163, 127, 180);
}
QPushButton#PrimaryButton:hover {
    background: #12b48d;
    border-color: rgba(110, 231, 200, 180);
}
QPushButton#SecondaryButton {
    background: rgba(244, 248, 255, 18);
    border: 1px solid rgba(244, 248, 255, 52);
    color: #f7f7f8;
}
QPushButton#SecondaryButton:hover {
    background: rgba(244, 248, 255, 30);
    border-color: rgba(255, 232, 168, 92);
}
QPushButton#DetailButton {
    text-align: left;
    min-height: 42px;
    padding: 12px 14px;
    background: rgba(13, 15, 18, 210);
    border: 1px solid rgba(236, 236, 241, 34);
    color: #ececf1;
}
QPushButton#DetailButton:hover {
    background: rgba(24, 28, 32, 235);
    border-color: rgba(16, 163, 127, 130);
}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: rgba(13, 15, 18, 235);
    border: 1px solid rgba(236, 236, 241, 40);
    border-radius: 8px;
    padding: 8px;
    selection-background-color: rgba(16, 163, 127, 118);
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: rgba(16, 163, 127, 150);
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QTextEdit#ChatView {
    background: rgba(13, 15, 18, 198);
    border: 1px solid rgba(236, 236, 241, 34);
    border-radius: 8px;
    padding: 12px;
}
QScrollArea#PageScroll {
    background: transparent;
    border: none;
}
QScrollArea#PageScroll > QWidget > QWidget {
    background: transparent;
}
QScrollBar:vertical {
    background: rgba(255, 255, 255, 10);
    width: 9px;
    margin: 2px 0 2px 0;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: rgba(236, 236, 241, 80);
    min-height: 34px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(236, 236, 241, 130);
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    height: 0px;
}
QTabWidget::pane {
    border: 1px solid rgba(236, 236, 241, 34);
    border-radius: 8px;
    background: rgba(18, 20, 24, 210);
}
QTabBar::tab {
    background: rgba(25, 27, 31, 225);
    border: 1px solid rgba(236, 236, 241, 32);
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 8px 14px;
    margin-right: 4px;
}
QTabBar::tab:selected {
    color: #f7f7f8;
    border-color: rgba(16, 163, 127, 125);
}
QTableWidget {
    background: rgba(13, 15, 18, 198);
    border: 1px solid rgba(236, 236, 241, 34);
    border-radius: 8px;
    gridline-color: rgba(236, 236, 241, 20);
}
QHeaderView::section {
    background: rgba(25, 27, 31, 235);
    color: #ececf1;
    border: none;
    padding: 8px;
}
"""
