"""Tests for desktop storage path, legacy DB migration, and headless MainWindow smoke test."""

import os
import sqlite3
from pathlib import Path

from core.config import AppConfig
from ui.storage import get_app_db_path, migrate_legacy_db


def test_app_db_path_uses_data_dir(tmp_path):
    db_path = get_app_db_path(configured_db_path=Path("wortschatz.db"), data_dir=tmp_path)
    assert db_path == tmp_path / "wortschatz.db"

    custom = tmp_path / "custom.db"
    assert get_app_db_path(configured_db_path=custom, data_dir=tmp_path) == custom


def test_migrate_legacy_db_copies_once(tmp_path):
    legacy = tmp_path / "old" / "wortschatz.db"
    legacy.parent.mkdir(parents=True)
    conn = sqlite3.connect(legacy)
    conn.execute("CREATE TABLE demo (x INTEGER)")
    conn.execute("INSERT INTO demo VALUES (42)")
    conn.commit()
    conn.close()

    target = tmp_path / "appdata" / "wortschatz.db"
    assert migrate_legacy_db(legacy, target) is True
    assert target.exists()

    # Verify content copied
    conn2 = sqlite3.connect(target)
    row = conn2.execute("SELECT x FROM demo").fetchone()
    conn2.close()
    assert row[0] == 42

    # Second call must not overwrite
    assert migrate_legacy_db(legacy, target) is False


def test_headless_main_window_smoke(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtWidgets import QApplication
    from ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    cfg = AppConfig(
        gemini_api_key="",
        gemini_model="gemini-3.8-flash",
        new_set_every_days=3,
        words_per_set=5,
        timezone="Asia/Kolkata",
        start_level="A1",
        sets_per_level=20,
        app_today="2026-12-19",
        db_path=tmp_path / "smoke.db",
    )
    win = MainWindow(config=cfg, db_path=tmp_path / "smoke.db", prompt_for_key=False)
    win.show()

    assert win.isVisible()
    assert win.sidebar.count() == 6
    pages = [win.sidebar.item(i).text() for i in range(win.sidebar.count())]
    assert pages == ["Today", "Stories", "Flashcards", "Test", "History", "Settings"]

    for i in range(win.sidebar.count()):
        win.sidebar.setCurrentRow(i)
        assert win.stack.currentIndex() == i

    win._force_quit = True
    win.close()
    app.processEvents()


def test_flashcard_click_flips_german_to_english(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from datetime import date
    from PySide6.QtWidgets import QApplication
    from core.db import init_db, save_set_with_words
    from core.models import GeneratedWord
    from ui.pages import FlashcardsPage

    app = QApplication.instance() or QApplication([])
    db_path = tmp_path / "cards.db"
    init_db(db_path)
    save_set_with_words(
        db_path=db_path,
        set_number=1,
        theme="home",
        cefr="A1",
        start_date=date(2026, 12, 19),
        model_used="gemini-3.8-flash",
        words=[
            GeneratedWord(
                lemma="Tisch",
                article="der",
                pos="noun",
                plural="Tische",
                english="table",
                example_de="Der Tisch steht in der Küche.",
                example_en="The table is in the kitchen.",
                pronunciation_hint="TISH",
                memory_hook="Looks like dish",
                cefr="A1",
                theme="home",
            )
        ],
    )
    cfg = AppConfig(
        gemini_api_key="",
        gemini_model="gemini-3.8-flash",
        new_set_every_days=3,
        words_per_set=5,
        timezone="Asia/Kolkata",
        start_level="A1",
        sets_per_level=20,
        app_today="2026-12-19",
        db_path=db_path,
    )
    page = FlashcardsPage(config=cfg, db_path=db_path, on_data_changed=lambda: None)
    page.refresh()

    assert "Tisch" in page.card_widget.main_lbl.text()
    page.card_widget.clicked.emit()
    assert "table" in page.card_widget.main_lbl.text()
    page.card_widget.clicked.emit()
    assert "Tisch" in page.card_widget.main_lbl.text()
    app.processEvents()


def test_gauge_level_from_performance():
    from core.scheduler import gauge_level_from_performance

    # Early stage stays A2
    lvl, _ = gauge_level_from_performance([], covered_words_count=5)
    assert lvl == "A2"

    # Strong performance across 30 words promotes A2 -> B1
    strong_stats = [{"quiz_attempts": 1, "quiz_correct": 1, "box": 3} for _ in range(30)]
    lvl2, reason2 = gauge_level_from_performance(strong_stats, covered_words_count=30)
    assert lvl2 == "B1"
    assert "B1" in reason2

    # Manual override wins
    lvl3, _ = gauge_level_from_performance(strong_stats, covered_words_count=30, manual_level="A2")
    assert lvl3 == "A2"

    # A1 -> A2 and B1 -> B2 auto modes
    lvl_a1, _ = gauge_level_from_performance([], covered_words_count=2, manual_level="auto_a1_a2")
    assert lvl_a1 == "A1"
    lvl_a2_promo, _ = gauge_level_from_performance(strong_stats, covered_words_count=30, manual_level="auto_a1_a2")
    assert lvl_a2_promo == "A2"
    lvl_b2_promo, _ = gauge_level_from_performance(strong_stats, covered_words_count=30, manual_level="auto_b1_b2")
    assert lvl_b2_promo == "B2"
    lvl_c1_promo, _ = gauge_level_from_performance(strong_stats, covered_words_count=30, manual_level="auto_b2_c1")
    assert lvl_c1_promo == "C1"
    lvl_c2_promo, _ = gauge_level_from_performance(strong_stats, covered_words_count=30, manual_level="auto_c1_c2")
    assert lvl_c2_promo == "C2"


def test_generate_daily_story_persists(tmp_path):
    from datetime import date
    from types import SimpleNamespace
    from core.db import get_story_by_date, init_db
    from core.generator import generate_daily_story
    from core.models import GeneratedStory, StoryGrammarPoint, StoryVocabItem

    db_path = tmp_path / "story.db"
    init_db(db_path)
    fake_story = GeneratedStory(
        title_de="Ein Morgen im Café",
        title_en="A Morning in the Café",
        story_de="Lena geht morgens in ein kleines Café in Berlin.",
        story_en="Lena goes to a small café in Berlin in the morning.",
        vocab_highlights=[StoryVocabItem(german="das Café", english="the café")],
        difficult_words=[StoryVocabItem(german="morgens", english="in the morning")],
        grammar_notes=[
            StoryGrammarPoint(
                pattern="Accusative with in (direction)",
                example_from_story="in ein kleines Café",
                explanation="Movement into a place takes accusative (ein kleines Café).",
            )
        ],
        question="Wohin geht Lena morgens?",
        answer="In ein kleines Café. (To a small café.)",
    )

    class _Models:
        def generate_content(self, model, contents, config):
            return SimpleNamespace(parsed=fake_story, text=fake_story.model_dump_json())

    fake_client = SimpleNamespace(models=_Models())
    today = date(2026, 12, 19)
    saved = generate_daily_story(
        db_path=db_path,
        api_key="fake-key",
        model_id="gemini-3.8-flash",
        level="A2",
        today=today,
        recent_words=["der Kaffee"],
        client=fake_client,
        sleep_fn=lambda _: None,
    )
    assert saved.title_de == "Ein Morgen im Café"
    loaded = get_story_by_date(db_path, today)
    assert loaded is not None
    assert loaded.cefr == "A2"
    assert len(loaded.vocab_highlights) == 1
    assert len(loaded.difficult_words) == 1
    assert len(loaded.grammar_notes) == 1

    # Pruning with tomorrow's date clears yesterday's story
    from datetime import timedelta
    from core.db import prune_old_stories
    deleted = prune_old_stories(db_path, keep_date=today + timedelta(days=1))
    assert deleted == 1
    assert get_story_by_date(db_path, today) is None
