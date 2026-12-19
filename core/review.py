"""Leitner spaced-repetition review scheduling (boxes 1-5)."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from core.db import get_word_progress, upsert_word_progress
from core.models import WordProgress


LEITNER_INTERVALS: dict[int, int] = {
    1: 1,
    2: 2,
    3: 4,
    4: 8,
    5: 16,
}


def compute_next_box(current_box: int, correct: bool) -> int:
    """Move up one box (max 5) on correct answer; reset to box 1 on wrong answer."""
    if correct:
        return min(5, max(1, current_box) + 1)
    return 1


def apply_review_result(
    db_path: Path | str,
    word_id: int,
    correct: bool,
    today: date,
) -> WordProgress:
    """Update a word's Leitner box, review date, and counters in SQLite."""
    existing = get_word_progress(db_path, word_id)
    current_box = existing.box if existing else 1
    times_seen = (existing.times_seen if existing else 0) + 1
    times_correct = (existing.times_correct if existing else 0) + (1 if correct else 0)

    new_box = compute_next_box(current_box, correct)
    interval_days = LEITNER_INTERVALS[new_box]
    next_review = today + timedelta(days=interval_days)

    upsert_word_progress(
        db_path=db_path,
        word_id=word_id,
        box=new_box,
        next_review_date=next_review,
        times_seen=times_seen,
        times_correct=times_correct,
    )

    return WordProgress(
        word_id=word_id,
        box=new_box,
        next_review_date=next_review,
        times_seen=times_seen,
        times_correct=times_correct,
    )
