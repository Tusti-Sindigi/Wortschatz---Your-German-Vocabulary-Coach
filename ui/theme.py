"""Cozy brown / espresso / parchment pixel-art theme and asset helpers."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap


def resource_path(relative: str) -> Path:
    """Resolve asset paths in both source runs and PyInstaller bundles."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


def load_pixel_pixmap(filename: str, size: int = 48) -> QPixmap:
    """Load a pixel-art PNG preserving aspect ratio."""
    path = resource_path(f"assets/{filename}")
    if not path.exists():
        return QPixmap()
    pix = QPixmap(str(path))
    if pix.isNull():
        return QPixmap()
    return pix.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


BROWN_PIXEL_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #F4EBE0;
    color: #2B1810;
    font-family: "Consolas", "Courier New", "Segoe UI", monospace;
    font-size: 13px;
}

QDialog {
    background-color: #F4EBE0;
    color: #2B1810;
}

QLabel {
    background-color: transparent;
    color: #2B1810;
}

QLabel a {
    color: #8B4513;
    font-weight: bold;
    text-decoration: underline;
}

QScrollArea {
    background-color: #F4EBE0;
    border: none;
}

QScrollArea > QWidget > QWidget {
    background-color: #F4EBE0;
}

QListWidget#sidebar {
    background-color: #3B2314;
    color: #F4EBE0;
    border-right: 3px solid #24140B;
    font-size: 14px;
    font-weight: bold;
    outline: 0;
}

QListWidget#sidebar::item {
    padding: 12px 16px;
    border-bottom: 1px solid #4E301D;
}

QListWidget#sidebar::item:hover {
    background-color: #5C3824;
    color: #FFF8EE;
}

QListWidget#sidebar::item:selected {
    background-color: #C69462;
    color: #2B1810;
    border-left: 5px solid #F5D061;
}

QFrame#card {
    background-color: #FFF9F2;
    border: 2px solid #5C3824;
    border-bottom: 4px solid #3B2314;
    border-radius: 6px;
    padding: 14px;
}

QFrame#statCard {
    background-color: #EFE2D2;
    border: 2px solid #8B6B4E;
    border-bottom: 3px solid #5C3824;
    border-radius: 6px;
    padding: 8px 12px;
}

QFrame#exampleBox {
    background-color: #F6EDE2;
    border-left: 4px solid #C69462;
    border-radius: 3px;
    padding: 8px 10px;
}

QFrame#flashcardFront {
    background-color: #FFF8EE;
    border: 3px solid #5C3824;
    border-bottom: 6px solid #3B2314;
    border-right: 5px solid #3B2314;
    border-radius: 6px;
    padding: 28px;
}

QFrame#flashcardBack {
    background-color: #EBD8C3;
    border: 3px solid #8B4513;
    border-bottom: 6px solid #5C2C0C;
    border-right: 5px solid #5C2C0C;
    border-radius: 6px;
    padding: 28px;
}

QPushButton {
    background-color: #E6D5C3;
    color: #2B1810;
    border: 2px solid #6E4730;
    border-bottom: 3px solid #3B2314;
    border-radius: 4px;
    padding: 6px 14px;
    font-weight: bold;
}

QPushButton:hover {
    background-color: #D8C0A6;
}

QPushButton:pressed {
    background-color: #C6A98B;
    border-bottom: 2px solid #3B2314;
}

QPushButton:disabled {
    background-color: #D7CCC2;
    color: #8A796B;
    border-color: #A8988A;
}

QPushButton#primaryBtn {
    background-color: #8B4513;
    color: #FFF9F2;
    border: 2px solid #5C2C0C;
    border-bottom: 4px solid #3B1A06;
    padding: 8px 18px;
    font-weight: bold;
}

QPushButton#primaryBtn:hover {
    background-color: #A0522D;
}

QPushButton#primaryBtn:disabled {
    background-color: #B09A89;
    color: #EDE4DC;
    border-color: #8B7768;
}

QLineEdit, QSpinBox, QComboBox, QTimeEdit {
    background-color: #FFFDF9;
    color: #2B1810;
    border: 2px solid #8B6B4E;
    border-radius: 4px;
    padding: 5px 8px;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTimeEdit:focus {
    border: 2px solid #8B4513;
}

QProgressBar {
    background-color: #E6D5C3;
    border: 2px solid #5C3824;
    border-radius: 4px;
    height: 16px;
    text-align: center;
}

QProgressBar::chunk {
    background-color: #C69462;
}

QCheckBox, QRadioButton {
    color: #2B1810;
    spacing: 8px;
    font-weight: 500;
}

QRadioButton::indicator {
    width: 16px;
    height: 16px;
    border-radius: 9px;
    border: 2px solid #5C3824;
    background-color: #FFFDF9;
}

QRadioButton::indicator:hover {
    border: 2px solid #8B4513;
}

QRadioButton::indicator:checked {
    background-color: #3B2314;
    border: 2px solid #3B2314;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 2px solid #5C3824;
    background-color: #FFFDF9;
}

QCheckBox::indicator:checked {
    background-color: #3B2314;
    border: 2px solid #3B2314;
}

QMessageBox {
    background-color: #F4EBE0;
}

QScrollBar:vertical {
    background: #E6D5C3;
    width: 12px;
    border: 1px solid #C6A98B;
}

QScrollBar::handle:vertical {
    background: #8B6B4E;
    min-height: 24px;
    border-radius: 2px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""
