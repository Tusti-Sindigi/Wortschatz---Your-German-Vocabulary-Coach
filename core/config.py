"""Configuration management for Wortschatz."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


CEFR_LEVELS = ("A1", "A2", "B1")

THEMES_BY_LEVEL: dict[str, list[str]] = {
    "A1": [
        "greetings and introductions",
        "family and relationships",
        "food and drink",
        "shopping and groceries",
        "numbers and money",
        "time and dates",
        "home and furniture",
        "transport and directions",
        "body and health",
        "weather and seasons",
        "work and study",
        "hobbies and free time",
        "places in town",
        "clothes and accessories",
        "colours and basic adjectives",
        "daily routine verbs",
    ],
    "A2": [
        "travel and holidays",
        "restaurants and ordering",
        "appointments and scheduling",
        "housing and renting",
        "technology and media",
        "feelings and opinions",
        "cooking and kitchen",
        "nature and environment",
        "celebrations and traditions",
        "errands and services",
        "sports and fitness",
        "school and learning",
        "city life vs countryside",
        "describing people",
        "connectors and time expressions",
        "everyday separable verbs",
    ],
    "B1": [
        "workplace and career",
        "news and current events",
        "health and lifestyle",
        "education and training",
        "culture, film and books",
        "environment and sustainability",
        "relationships and communication",
        "travel problems and complaints",
        "finances and banking",
        "society and volunteering",
        "science and innovation",
        "decision making and arguments",
        "idiomatic expressions",
        "abstract nouns",
        "reflexive and prepositional verbs",
        "expressing cause and contrast",
    ],
}


@dataclass(frozen=True)
class AppConfig:
    """Application configuration loaded from environment variables and .env."""

    gemini_api_key: str
    gemini_model: str
    new_set_every_days: int
    words_per_set: int
    timezone: str
    start_level: str
    sets_per_level: int
    app_today: Optional[str]
    db_path: Path


def _parse_int(value: Optional[str], default: int, minimum: int = 1) -> int:
    if not value:
        return default
    try:
        parsed = int(value.strip())
        return max(minimum, parsed)
    except ValueError:
        return default


def load_config(env_file: Optional[Path] = None, override_env: bool = True) -> AppConfig:
    """Load configuration from .env and process environment variables."""
    if env_file is not None:
        load_dotenv(dotenv_path=env_file, override=override_env)
    else:
        load_dotenv(override=False)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"
    new_set_every_days = _parse_int(os.getenv("NEW_SET_EVERY_DAYS"), default=1, minimum=1)
    words_per_set = _parse_int(os.getenv("WORDS_PER_SET"), default=5, minimum=1)
    timezone = os.getenv("TIMEZONE", "Asia/Kolkata").strip() or "Asia/Kolkata"

    start_level = os.getenv("START_LEVEL", "A2").strip().upper()
    if start_level not in CEFR_LEVELS:
        start_level = "A2"

    sets_per_level = _parse_int(os.getenv("SETS_PER_LEVEL"), default=20, minimum=1)

    app_today_raw = os.getenv("APP_TODAY", "").strip()
    app_today = app_today_raw if app_today_raw else None

    db_path_raw = os.getenv("DB_PATH", "wortschatz.db").strip() or "wortschatz.db"

    return AppConfig(
        gemini_api_key=api_key,
        gemini_model=model,
        new_set_every_days=new_set_every_days,
        words_per_set=words_per_set,
        timezone=timezone,
        start_level=start_level,
        sets_per_level=sets_per_level,
        app_today=app_today,
        db_path=Path(db_path_raw),
    )
