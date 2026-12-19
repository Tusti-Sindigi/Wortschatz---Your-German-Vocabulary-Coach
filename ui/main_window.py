"""Main desktop window, sidebar navigation, system tray, and notifications."""

from __future__ import annotations

import ctypes
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from core.config import AppConfig
from core.db import (
    get_all_settings,
    get_latest_set,
    get_story_by_date,
    get_word_accuracy_stats,
    get_words_for_set,
    init_db,
    prune_old_stories,
)
from core.generator import generate_daily_story, generate_new_set
from core.scheduler import gauge_level_from_performance, get_schedule_state, get_theme_for_set, get_today
from ui.pages import FlashcardsPage, HistoryPage, RecapPage, SettingsPage, StoriesPage, TestPage, TodayPage
from ui.storage import (
    get_api_key,
    get_app_db_path,
    migrate_legacy_db,
    set_api_key,
)
from ui.theme import BROWN_PIXEL_STYLESHEET, load_pixel_pixmap
from ui.tts import GermanSpeechHelper
from ui.workers import FunctionWorker


class ApiKeyDialog(QDialog):
    """First-run guided dialog prompting the user to save their Gemini API key securely."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Welcome to Wortschatz — Set Up Your Gemini API Key")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        heading = QLabel("<h3>Welcome to Wortschatz!</h3>")
        layout.addWidget(heading)

        steps_lbl = QLabel(
            "Follow these quick steps to get your <b>free</b> Gemini API key:<br><br>"
            "<b>1.</b> Open <a href='https://aistudio.google.com/'>Google AI Studio (aistudio.google.com)</a><br>"
            "<b>2.</b> Sign in with your Google account<br>"
            "<b>3.</b> Click <b>Get API key</b> → <b>Create API key</b><br>"
            "<b>4.</b> Copy the key and paste it into the box below"
        )
        steps_lbl.setOpenExternalLinks(True)
        steps_lbl.setWordWrap(True)
        layout.addWidget(steps_lbl)

        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("Paste your GEMINI_API_KEY here...")
        layout.addWidget(self.key_input)

        show_cb = QCheckBox("Show key while pasting")
        show_cb.toggled.connect(
            lambda checked: self.key_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        layout.addWidget(show_cb)

        security_box = QFrame()
        security_box.setObjectName("exampleBox")
        sec_lay = QVBoxLayout(security_box)
        sec_lbl = QLabel(
            "<b>Your key stays completely private & local:</b><br>"
            "• Stored encrypted in your <b>Windows Credential Manager</b> (never in plain text).<br>"
            "• Used only on this laptop to talk directly to Google's Gemini API.<br>"
            "• Never uploaded to GitHub, never logged, and cannot be viewed by anyone else.<br>"
            "• Zero tracking, zero telemetry, zero login."
        )
        sec_lbl.setWordWrap(True)
        sec_lay.addWidget(sec_lbl)
        layout.addWidget(security_box)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Save & Start Learning")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Skip for now")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def api_key(self) -> str:
        return self.key_input.text().strip()


class MainWindow(QMainWindow):
    """Primary Wortschatz desktop window."""

    def __init__(
        self,
        config: AppConfig,
        db_path: Optional[Path] = None,
        icon_path: Optional[Path] = None,
        prompt_for_key: bool = True,
    ) -> None:
        super().__init__()
        self.config = config
        self.db_path = db_path if db_path is not None else get_app_db_path(config.db_path)

        # Migrate legacy project-local DB on first run if present
        migrate_legacy_db(Path("wortschatz.db"), self.db_path)
        init_db(self.db_path)

        self.setWindowTitle("Wortschatz — Your German Vocabulary Coach")
        self.resize(980, 720)

        self._icon = QIcon(str(icon_path)) if icon_path and icon_path.exists() else QIcon()
        if not self._icon.isNull():
            self.setWindowIcon(self._icon)

        self.thread_pool = QThreadPool.globalInstance()
        self.tts = GermanSpeechHelper()
        self._force_quit = False
        self._last_reminder_date: Optional[str] = None
        self._last_unlock_notified_set: Optional[int] = None
        self._bg_workers: list[FunctionWorker] = []
        self._bg_generating_date: Optional[str] = None
        self._last_new_day_notified_date: Optional[str] = None

        # Apply warm brown pixel-art theme globally + blend native Windows 11 title bar
        self.setStyleSheet(BROWN_PIXEL_STYLESHEET)
        self._apply_titlebar_theme()

        # Central layout: Sidebar (with pixel mascot) + Stacked Pages
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        sidebar_panel = QWidget()
        sidebar_panel.setFixedWidth(196)
        sidebar_panel.setStyleSheet("background-color: #3B2314; border-right: 3px solid #24140B;")
        sidebar_vbox = QVBoxLayout(sidebar_panel)
        sidebar_vbox.setContentsMargins(0, 14, 0, 0)
        sidebar_vbox.setSpacing(6)

        owl_pix = load_pixel_pixmap("pixel_owl.png", size=92)
        if not owl_pix.isNull():
            owl_lbl = QLabel()
            owl_lbl.setPixmap(owl_pix)
            owl_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            owl_lbl.setStyleSheet("background:transparent;border:none;")
            sidebar_vbox.addWidget(owl_lbl)

        brand_lbl = QLabel("WORTSCHATZ")
        brand_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_lbl.setStyleSheet(
            "color:#F5D061;font-size:15px;font-weight:bold;letter-spacing:2px;"
            "background:transparent;border:none;padding-bottom:8px;"
        )
        sidebar_vbox.addWidget(brand_lbl)

        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.addItems(["Today", "Stories", "Flashcards", "Recap", "Test", "History", "Settings"])
        sidebar_vbox.addWidget(self.sidebar, 1)

        main_layout.addWidget(sidebar_panel)

        self.stack = QStackedWidget()
        main_layout.addWidget(self.stack, 1)

        self.today_page = TodayPage(
            config=self.config,
            db_path=self.db_path,
            get_key_fn=self._current_api_key,
            tts=self.tts,
            thread_pool=self.thread_pool,
            on_data_changed=self._refresh_all_pages,
        )
        self.stories_page = StoriesPage(
            config=self.config,
            db_path=self.db_path,
            get_key_fn=self._current_api_key,
            tts=self.tts,
            thread_pool=self.thread_pool,
        )
        self.flashcards_page = FlashcardsPage(self.config, self.db_path, on_data_changed=self._refresh_all_pages)
        self.recap_page = RecapPage(self.config, self.db_path, on_data_changed=self._refresh_all_pages)
        self.test_page = TestPage(self.config, self.db_path, on_data_changed=self._refresh_all_pages)
        self.history_page = HistoryPage(self.config, self.db_path)
        self.settings_page = SettingsPage(
            self.config,
            self.db_path,
            on_settings_saved=self._refresh_all_pages,
            on_test_notification=self._send_test_notification,
        )

        self.stack.addWidget(self.today_page)
        self.stack.addWidget(self.stories_page)
        self.stack.addWidget(self.flashcards_page)
        self.stack.addWidget(self.recap_page)
        self.stack.addWidget(self.test_page)
        self.stack.addWidget(self.history_page)
        self.stack.addWidget(self.settings_page)

        self.sidebar.currentRowChanged.connect(self._on_page_changed)
        self.sidebar.setCurrentRow(0)

        self._setup_tray()
        self._setup_timers()

        if prompt_for_key and not self._current_api_key():
            self._prompt_first_run_key()

        self._refresh_all_pages()

    def _apply_titlebar_theme(self) -> None:
        """Tint the native Windows 11 title bar to match the espresso sidebar (#3B2314)."""
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            dwmapi = ctypes.windll.dwmapi
            # Windows COLORREF format is 0x00BBGGRR
            caption_color = ctypes.c_int(0x0014233B)  # #3B2314 (espresso)
            text_color = ctypes.c_int(0x00E0EBF4)     # #F4EBE0 (warm cream)
            border_color = ctypes.c_int(0x000B1424)   # #24140B (deep border)
            dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color))
            dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text_color), ctypes.sizeof(text_color))
            dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border_color), ctypes.sizeof(border_color))
        except Exception:
            pass

    def _current_api_key(self) -> str:
        return get_api_key(env_fallback=self.config.gemini_api_key)

    def _prompt_first_run_key(self) -> None:
        dlg = ApiKeyDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            key = dlg.api_key()
            if not key:
                QMessageBox.information(
                    self,
                    "Wortschatz",
                    "No key entered. You can add your Gemini API key anytime in Settings.",
                )
                return
            if not set_api_key(key):
                QMessageBox.warning(
                    self,
                    "Wortschatz",
                    "Could not save your key to Windows Credential Manager. "
                    "Please try again in Settings.",
                )

    def _on_page_changed(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        widget = self.stack.currentWidget()
        if hasattr(widget, "refresh"):
            widget.refresh()

    def _refresh_all_pages(self) -> None:
        self.today_page.refresh()
        self.stories_page.refresh()
        self.flashcards_page.refresh()
        self.recap_page.refresh()
        self.history_page.refresh()
        self.settings_page.refresh()
        self._check_notifications()

    def _setup_tray(self) -> None:
        self.tray: Optional[QSystemTrayIcon] = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray_icon = self._icon if not self._icon.isNull() else self.style().standardIcon(
            self.style().StandardPixmap.SP_ComputerIcon
        )
        self.tray = QSystemTrayIcon(tray_icon, self)
        menu = QMenu()
        open_act = QAction("Open Wortschatz", self)
        open_act.triggered.connect(self._show_from_tray)
        quit_act = QAction("Quit", self)
        quit_act.triggered.connect(self._quit_app)
        menu.addAction(open_act)
        menu.addSeparator()
        menu.addAction(quit_act)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _send_test_notification(self) -> None:
        if self.tray and self.tray.isVisible():
            self.tray.showMessage(
                "Wortschatz — Ready for a new day!",
                "Your fresh 5 German words & today's story are ready. Wanna start off for the day?",
                QSystemTrayIcon.MessageIcon.Information,
                6000,
            )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._show_from_tray()

    def _show_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _quit_app(self) -> None:
        self.tts.stop()
        self._force_quit = True
        if self.tray:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.tts.stop()
        s = get_all_settings(self.db_path)
        close_to_tray = s.get("close_to_tray", "1") == "1"
        if not self._force_quit and close_to_tray and self.tray and self.tray.isVisible():
            event.ignore()
            self.hide()
            self.tray.showMessage(
                "Wortschatz",
                "Wortschatz is still running in the system tray.",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
            return
        super().closeEvent(event)

    def _setup_timers(self) -> None:
        self._timer = QTimer(self)
        self._timer.setInterval(30_000)
        self._timer.timeout.connect(self._check_notifications)
        self._timer.start()

    def _run_daily_background_refresh(self, today_iso: str) -> dict:
        """Auto-generate today's 5 words + story in the background at midnight (00:00)."""
        api_key = self._current_api_key()
        if not api_key:
            return {"generated": False}

        today = get_today(self.config.timezone, self.config.app_today)
        s = get_all_settings(self.db_path)
        every_days = int(s.get("new_set_every_days", self.config.new_set_every_days))
        words_per_set = int(s.get("words_per_set", self.config.words_per_set))
        manual_level = s.get("manual_level")
        theme_override = s.get("theme_override")

        generated_words = False
        generated_story = False

        latest_set = get_latest_set(self.db_path)
        schedule = get_schedule_state(latest_set, today, every_days)
        word_stats = get_word_accuracy_stats(self.db_path)
        level, _ = gauge_level_from_performance(
            word_stats=word_stats,
            covered_words_count=len(word_stats),
            manual_level=manual_level,
            base_level=self.config.start_level,
        )

        if schedule.is_unlocked:
            theme = get_theme_for_set(schedule.next_set_number, level, theme_override=theme_override)
            generate_new_set(
                db_path=self.db_path,
                api_key=api_key,
                model_id=self.config.gemini_model,
                set_number=schedule.next_set_number,
                level=level,
                theme=theme,
                words_per_set=words_per_set,
                today=today,
            )
            generated_words = True

        prune_old_stories(self.db_path, keep_date=today)
        if get_story_by_date(self.db_path, today) is None:
            latest_set = get_latest_set(self.db_path)
            if latest_set is not None:
                today_objs = get_words_for_set(self.db_path, latest_set.id)
                today_words = [
                    f"{w.article} {w.lemma}" if w.article else w.lemma
                    for w in today_objs
                ]
                today_ids = {w.id for w in today_objs}
                all_stats = get_word_accuracy_stats(self.db_path)
                past_words = [
                    f"{w['article']} {w['lemma']}" if w["article"] else w["lemma"]
                    for w in all_stats
                    if w["id"] not in today_ids
                ][:20]
                generate_daily_story(
                    db_path=self.db_path,
                    api_key=api_key,
                    model_id=self.config.gemini_model,
                    level=level,
                    today=today,
                    today_words=today_words,
                    past_words=past_words,
                )
                generated_story = True

        return {"generated": generated_words or generated_story, "date": today_iso}

    def _on_bg_refresh_done(self, worker: FunctionWorker, result: dict) -> None:
        if worker in self._bg_workers:
            self._bg_workers.remove(worker)
        self.today_page.progress.hide()
        self.today_page.generate_btn.setEnabled(True)
        if result.get("generated"):
            self._refresh_all_pages()
            date_key = result.get("date")
            if self.tray and self.tray.isVisible() and self._last_new_day_notified_date != date_key:
                self._last_new_day_notified_date = date_key
                self.tray.showMessage(
                    "Wortschatz — Ready for a new day!",
                    "Your fresh 5 German words & today's story are ready. Wanna start off for the day?",
                    QSystemTrayIcon.MessageIcon.Information,
                    6000,
                )

    def _on_bg_refresh_error(self, worker: FunctionWorker, _err: str) -> None:
        if worker in self._bg_workers:
            self._bg_workers.remove(worker)
        self.today_page.progress.hide()
        self.today_page.generate_btn.setEnabled(True)

    def _check_notifications(self) -> None:
        s = get_all_settings(self.db_path)
        today = get_today(self.config.timezone, self.config.app_today)
        today_iso = today.isoformat()
        every_days = int(s.get("new_set_every_days", self.config.new_set_every_days))
        latest_set = get_latest_set(self.db_path)
        schedule = get_schedule_state(latest_set, today, every_days)
        missing_story = get_story_by_date(self.db_path, today) is None

        # Single coordinated background worker: generates 5 words FIRST, then today's story
        if (
            (schedule.is_unlocked or missing_story)
            and self._current_api_key()
            and self._bg_generating_date != today_iso
            and not self._bg_workers
        ):
            self._bg_generating_date = today_iso
            self.today_page.progress.show()
            self.today_page.generate_btn.setEnabled(False)
            worker = FunctionWorker(self._run_daily_background_refresh, today_iso)
            worker.signals.finished.connect(lambda res: self._on_bg_refresh_done(worker, res))
            worker.signals.error.connect(lambda err: self._on_bg_refresh_error(worker, err))
            self._bg_workers.append(worker)
            self.thread_pool.start(worker)
            return

        if self.tray is None or not self.tray.isVisible():
            return

        # Daily reminder notification at configured time
        if s.get("daily_reminder_enabled", "1") == "1":
            target_hhmm = s.get("daily_reminder_time", "19:00")
            try:
                tz = ZoneInfo(self.config.timezone)
            except ZoneInfoNotFoundError:
                tz = ZoneInfo("UTC")
            now_local = datetime.now(tz)
            if (
                self._last_reminder_date != today_iso
                and now_local.strftime("%H:%M") >= target_hhmm
            ):
                self._last_reminder_date = today_iso
                self.tray.showMessage(
                    "Wortschatz — Daily German Practice",
                    "Wanna start off with your 5 German words and today's story?",
                    QSystemTrayIcon.MessageIcon.Information,
                    5000,
                )
