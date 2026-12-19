"""Desktop application entry point for Wortschatz."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from core.config import load_config
from ui.main_window import MainWindow


def _resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def main() -> int:
    # Give the app its own Windows taskbar identity & icon instead of Python's
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Wortschatz.GermanVocab.App")

    app = QApplication(sys.argv)
    app.setApplicationName("Wortschatz")
    app.setOrganizationName("Wortschatz")

    config = load_config()
    icon_path = _resource_path("assets/wortschatz.ico")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow(config=config, icon_path=icon_path)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
