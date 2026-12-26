"""Desktop application entry point for Wortschatz."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from core.config import load_config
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
from ui.storage import get_api_key, get_app_db_path, migrate_legacy_db


def _resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def run_silent_background_refresh() -> int:
    """Refresh today's 5 words and daily story silently without opening a window."""
    config = load_config()
    db_path = get_app_db_path(config.db_path)
    migrate_legacy_db(Path("wortschatz.db"), db_path)
    init_db(db_path)

    api_key = get_api_key(env_fallback=config.gemini_api_key)
    if not api_key:
        return 0

    today = get_today(config.timezone, config.app_today)
    s = get_all_settings(db_path)
    every_days = int(s.get("new_set_every_days", config.new_set_every_days))
    words_per_set = int(s.get("words_per_set", config.words_per_set))
    manual_level = s.get("manual_level")
    theme_override = s.get("theme_override")

    latest_set = get_latest_set(db_path)
    schedule = get_schedule_state(latest_set, today, every_days)
    word_stats = get_word_accuracy_stats(db_path)
    level, _ = gauge_level_from_performance(
        word_stats=word_stats,
        covered_words_count=len(word_stats),
        manual_level=manual_level,
        base_level=config.start_level,
    )

    # Apply any pending language change when a new day starts
    chosen_lang = s.get("language", "German")
    active_lang = s.get("active_language", chosen_lang)
    if schedule.is_unlocked:
        active_lang = chosen_lang
        from core.db import set_setting
        set_setting(db_path, "active_language", active_lang)
        theme = get_theme_for_set(schedule.next_set_number, level, theme_override=theme_override)
        generate_new_set(
            db_path=db_path,
            api_key=api_key,
            model_id=config.gemini_model,
            set_number=schedule.next_set_number,
            level=level,
            theme=theme,
            words_per_set=words_per_set,
            today=today,
            language=active_lang,
        )

    prune_old_stories(db_path, keep_date=today)
    if get_story_by_date(db_path, today) is None:
        latest_set = get_latest_set(db_path)
        if latest_set is not None:
            today_objs = get_words_for_set(db_path, latest_set.id)
            today_words = [
                f"{w.article} {w.lemma}" if w.article else w.lemma
                for w in today_objs
            ]
            today_ids = {w.id for w in today_objs}
            all_stats = get_word_accuracy_stats(db_path)
            past_words = [
                f"{w['article']} {w['lemma']}" if w["article"] else w["lemma"]
                for w in all_stats
                if w["id"] not in today_ids
            ][:20]
            generate_daily_story(
                db_path=db_path,
                api_key=api_key,
                model_id=config.gemini_model,
                level=level,
                today=today,
                today_words=today_words,
                past_words=past_words,
                language=active_lang,
                theme=latest_set.theme,
            )
    return 0


def main() -> int:
    if "--background-refresh" in sys.argv:
        try:
            return run_silent_background_refresh()
        except Exception:
            return 1

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QIcon, QPixmap
    from PySide6.QtWidgets import QApplication, QSplashScreen

    # Give the app its own Windows taskbar identity & icon instead of Python's
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Wortschatz.GermanVocab.App")

    app = QApplication(sys.argv)
    app.setApplicationName("Wortschatz")
    app.setOrganizationName("Tusti Sindigi")
    app.setDesktopFileName("Wortschatz")

    if sys.platform == "darwin":
        icon_path = _resource_path("assets/wortschatz.icns")
    elif sys.platform == "win32":
        icon_path = _resource_path("assets/wortschatz.ico")
    else:
        icon_path = _resource_path("assets/wortschatz.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    # Show instant cozy brown splash screen so the user knows the app is starting
    splash_pix = QPixmap(340, 200)
    splash_pix.fill(QColor("#3B2314"))
    splash = QSplashScreen(splash_pix, Qt.WindowType.WindowStaysOnTopHint)
    splash.showMessage(
        "Wortschatz\nStarting up...",
        Qt.AlignmentFlag.AlignCenter,
        QColor("#F5D061"),
    )
    splash.show()
    app.processEvents()

    from ui.main_window import MainWindow

    config = load_config()
    window = MainWindow(config=config, icon_path=icon_path)
    window.show()
    splash.finish(window)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
