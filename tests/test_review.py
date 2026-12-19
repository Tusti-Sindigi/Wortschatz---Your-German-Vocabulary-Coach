"""Tests for Leitner spaced-repetition box transitions."""

from datetime import date, timedelta

from core.db import get_due_words, init_db, save_set_with_words
from core.models import GeneratedWord
from core.review import LEITNER_INTERVALS, apply_review_result


def test_leitner_box_transitions_and_due_words(tmp_path):
    db_path = tmp_path / "review.db"
    init_db(db_path)

    today = date(2026, 12, 19)
    word = GeneratedWord(
        lemma="Buch",
        article="das",
        pos="noun",
        plural="Bücher",
        english="book",
        example_de="Ich lese ein Buch am Abend.",
        example_en="I read a book in the evening.",
        pronunciation_hint="BOOKH",
        memory_hook="Looks like book",
        cefr="A1",
        theme="home",
    )
    _, saved_words = save_set_with_words(
        db_path=db_path,
        set_number=1,
        theme="home",
        cefr="A1",
        start_date=today,
        model_used="gemini-3.8-flash",
        words=[word],
    )
    wid = saved_words[0].id

    # Box 1 -> Box 2 (interval 2 days)
    p1 = apply_review_result(db_path, wid, correct=True, today=today)
    assert p1.box == 2
    assert p1.next_review_date == today + timedelta(days=LEITNER_INTERVALS[2])

    # Box 2 -> Box 3 (interval 4 days)
    p2 = apply_review_result(db_path, wid, correct=True, today=today)
    assert p2.box == 3
    assert p2.next_review_date == today + timedelta(days=LEITNER_INTERVALS[3])

    # Box 3 -> Box 4 -> Box 5 (capped at 5)
    p3 = apply_review_result(db_path, wid, correct=True, today=today)
    assert p3.box == 4
    p4 = apply_review_result(db_path, wid, correct=True, today=today)
    assert p4.box == 5
    p5 = apply_review_result(db_path, wid, correct=True, today=today)
    assert p5.box == 5
    assert p5.next_review_date == today + timedelta(days=16)

    # Wrong answer resets to Box 1 (interval 1 day)
    p_wrong = apply_review_result(db_path, wid, correct=False, today=today)
    assert p_wrong.box == 1
    assert p_wrong.next_review_date == today + timedelta(days=1)

    # Not due on `today`, due on `today + 1 day`
    assert get_due_words(db_path, today=today) == []
    due_tomorrow = get_due_words(db_path, today=today + timedelta(days=1))
    assert len(due_tomorrow) == 1
    assert due_tomorrow[0].id == wid
