"""Set scheduling, date/timezone handling, and CEFR level/theme progression."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone as dt_timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core.config import CEFR_LEVELS, THEMES_BY_LEVEL
from core.models import VocabSet


@dataclass(frozen=True)
class ScheduleState:
    """Computed scheduling state for the current day."""

    today: date
    current_set: Optional[VocabSet]
    is_unlocked: bool
    day_number: int
    days_until_unlock: int
    unlock_date: Optional[date]
    next_set_number: int


def get_today(timezone_name: str, app_today: Optional[str] = None) -> date:
    """Return today's date in the configured timezone, or APP_TODAY if set."""
    if app_today and app_today.strip():
        return date.fromisoformat(app_today.strip())
    try:
        tz = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, Exception):
        try:
            tz = ZoneInfo("UTC")
        except (ZoneInfoNotFoundError, Exception):
            tz = dt_timezone.utc
    return datetime.now(tz).date()


def get_schedule_state(
    latest_set: Optional[VocabSet],
    today: date,
    new_set_every_days: int,
) -> ScheduleState:
    """Compute unlock status, day number, and days until next set unlocks."""
    if latest_set is None:
        return ScheduleState(
            today=today,
            current_set=None,
            is_unlocked=True,
            day_number=0,
            days_until_unlock=0,
            unlock_date=today,
            next_set_number=1,
        )

    unlock_date = latest_set.start_date + timedelta(days=new_set_every_days)
    is_unlocked = today >= unlock_date
    day_number = max(1, (today - latest_set.start_date).days + 1)
    days_until_unlock = max(0, (unlock_date - today).days)

    return ScheduleState(
        today=today,
        current_set=latest_set,
        is_unlocked=is_unlocked,
        day_number=day_number,
        days_until_unlock=days_until_unlock,
        unlock_date=unlock_date,
        next_set_number=latest_set.set_number + 1,
    )


def get_level_for_set(
    set_number: int,
    start_level: str = "A2",
    sets_per_level: int = 20,
    manual_level: Optional[str] = None,
) -> str:
    """Determine CEFR level for a set, honouring manual override or auto-advancing."""
    if manual_level and manual_level.upper() in CEFR_LEVELS:
        return manual_level.upper()

    start_idx = CEFR_LEVELS.index(start_level) if start_level in CEFR_LEVELS else 0
    steps = max(0, (set_number - 1) // max(1, sets_per_level))
    target_idx = min(len(CEFR_LEVELS) - 1, start_idx + steps)
    return CEFR_LEVELS[target_idx]


_AUTO_PAIR_MAP = {
    "auto_a1_a2": ("A1", "A2"),
    "auto_a2_b1": ("A2", "B1"),
    "auto_b1_b2": ("B1", "B2"),
    "auto_b2_c1": ("B2", "C1"),
    "auto_c1_c2": ("C1", "C2"),
}


def gauge_level_from_performance(
    word_stats: list[dict],
    covered_words_count: int,
    manual_level: Optional[str] = None,
    base_level: str = "A2",
) -> tuple[str, str]:
    """Gauge level from quiz accuracy, Leitner mastery, and words covered.

    Supports fixed levels ('A1'..'C2') as well as auto-progression
    modes ('auto_a1_a2', 'auto_a2_b1', 'auto_b1_b2', 'auto_b2_c1', 'auto_c1_c2').
    """
    if manual_level:
        key = manual_level.strip()
        upper = key.upper()
        if upper in {"A1", "A2", "B1", "B2", "C1", "C2"}:
            return upper, f"Locked at {upper}"
        if key.lower() in _AUTO_PAIR_MAP:
            low_lvl, high_lvl = _AUTO_PAIR_MAP[key.lower()]
            total_attempts = sum(int(s.get("quiz_attempts", 0)) for s in word_stats)
            total_correct = sum(int(s.get("quiz_correct", 0)) for s in word_stats)
            accuracy = (total_correct / total_attempts) if total_attempts else 0.0
            avg_box = (
                sum(int(s.get("box", 1)) for s in word_stats) / len(word_stats)
                if word_stats
                else 1.0
            )
            if covered_words_count >= 30 and total_attempts >= 15 and accuracy >= 0.80:
                return high_lvl, f"Promoted to {high_lvl} ({covered_words_count} words · {accuracy:.0%} accuracy)"
            if covered_words_count >= 25 and avg_box >= 2.5:
                return high_lvl, f"Promoted to {high_lvl} ({covered_words_count} words · avg box {avg_box:.1f})"
            if total_attempts > 0:
                return low_lvl, f"{low_lvl} → {high_lvl} ({covered_words_count} words · {accuracy:.0%} accuracy)"
            return low_lvl, f"{low_lvl} → {high_lvl} ({covered_words_count} words covered)"

    # Default auto mode based on configured base_level
    start_lvl = base_level.upper() if base_level.upper() in {"A1", "A2", "B1", "B2", "C1", "C2"} else "A2"
    total_attempts = sum(int(s.get("quiz_attempts", 0)) for s in word_stats)
    total_correct = sum(int(s.get("quiz_correct", 0)) for s in word_stats)
    accuracy = (total_correct / total_attempts) if total_attempts else 0.0
    avg_box = (
        sum(int(s.get("box", 1)) for s in word_stats) / len(word_stats)
        if word_stats
        else 1.0
    )

    pair_next = {"A1": "A2", "A2": "B1", "B1": "B2", "B2": "C1", "C1": "C2", "C2": "C2"}
    next_lvl = pair_next[start_lvl]
    if start_lvl != next_lvl:
        if covered_words_count >= 30 and total_attempts >= 15 and accuracy >= 0.80:
            return next_lvl, f"Promoted to {next_lvl} ({covered_words_count} words · {accuracy:.0%} accuracy)"
        if covered_words_count >= 25 and avg_box >= 2.5:
            return next_lvl, f"Promoted to {next_lvl} ({covered_words_count} words · avg box {avg_box:.1f})"

    if total_attempts > 0:
        return start_lvl, f"{start_lvl} ({covered_words_count} words · {accuracy:.0%} accuracy)"
    return start_lvl, f"{start_lvl} ({covered_words_count} words covered)"


def get_theme_for_set(
    set_number: int,
    cefr: str,
    theme_override: Optional[str] = None,
) -> str:
    """Select the rotating theme for the given set number and CEFR level."""
    if theme_override and theme_override.strip():
        return theme_override.strip()
    themes = THEMES_BY_LEVEL.get(cefr, THEMES_BY_LEVEL["A1"])
    return themes[(set_number - 1) % len(themes)]
