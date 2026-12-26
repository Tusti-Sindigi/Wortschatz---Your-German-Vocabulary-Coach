"""Tests for 3-day unlock scheduling, APP_TODAY, and CEFR level progression."""

from datetime import date

from core.models import VocabSet
from core.scheduler import get_level_for_set, get_schedule_state, get_today


def test_get_today_honours_app_today():
    assert get_today("Asia/Kolkata", "2026-12-22") == date(2026, 12, 22)


def test_first_run_is_unlocked():
    today = get_today("Asia/Kolkata", "2026-12-19")
    state = get_schedule_state(latest_set=None, today=today, new_set_every_days=3)
    assert state.is_unlocked is True
    assert state.next_set_number == 1
    assert state.day_number == 0


def test_three_day_unlock_lifecycle():
    start = date(2026, 12, 19)
    latest = VocabSet(
        id=1,
        set_number=1,
        theme="greetings",
        cefr="A1",
        start_date=start,
        model_used="gemini-3.8-flash",
        created_at="2026-12-19T06:00:00+00:00",
    )

    # Day 1: locked, 3 days until unlock
    s1 = get_schedule_state(latest, date(2026, 12, 19), 3)
    assert s1.is_unlocked is False
    assert s1.day_number == 1
    assert s1.days_until_unlock == 3

    # Day 2: locked, 2 days until unlock
    s2 = get_schedule_state(latest, date(2026, 12, 20), 3)
    assert s2.is_unlocked is False
    assert s2.day_number == 2
    assert s2.days_until_unlock == 2

    # Day 3: locked, 1 day until unlock
    s3 = get_schedule_state(latest, date(2026, 12, 21), 3)
    assert s3.is_unlocked is False
    assert s3.day_number == 3
    assert s3.days_until_unlock == 1

    # Day 4 (3 days after start_date): unlocked!
    s4 = get_schedule_state(latest, date(2026, 12, 22), 3)
    assert s4.is_unlocked is True
    assert s4.days_until_unlock == 0
    assert s4.next_set_number == 2

    # Skipped days (e.g. 10 days later): still unlocks only 1 set, no backlog
    s_late = get_schedule_state(latest, date(2026, 12, 29), 3)
    assert s_late.is_unlocked is True
    assert s_late.next_set_number == 2


def test_level_auto_advances_and_supports_override():
    assert get_level_for_set(1, "A1", 20) == "A1"
    assert get_level_for_set(20, "A1", 20) == "A1"
    assert get_level_for_set(21, "A1", 20) == "A2"
    assert get_level_for_set(41, "A1", 20) == "B1"
    assert get_level_for_set(61, "A1", 20) == "B2"
    assert get_level_for_set(81, "A1", 20) == "C1"
    assert get_level_for_set(101, "A1", 20) == "C2"
    assert get_level_for_set(1, "A1", 20, manual_level="B1") == "B1"
