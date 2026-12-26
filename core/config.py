"""Configuration management for Wortschatz."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


CEFR_LEVELS = ("A1", "A2", "B1", "B2", "C1", "C2")

SUPPORTED_LANGUAGES: tuple[str, ...] = ("German", "French", "Spanish")

LANGUAGE_META: dict[str, dict] = {
    "German": {
        "display": "German (Deutsch)",
        "articles": ("der", "die", "das"),
        "article_note": "der, die, or das",
        "neural_voice": "de-DE-KatjaNeural",
        "locale_lang": "de",
        "locale_country": "DE",
        "article_prompt": "Nouns must include the correct article (der, die or das) and the correct plural.",
        "extra_forms_hint": "for verbs: present-tense er/sie/es form and Partizip II; otherwise null",
    },
    "French": {
        "display": "French (Français)",
        "articles": ("le", "la", "l'"),
        "article_note": "le, la, or l'",
        "neural_voice": "fr-FR-DeniseNeural",
        "locale_lang": "fr",
        "locale_country": "FR",
        "article_prompt": "Nouns must include the correct article (le, la or l') and the correct plural.",
        "extra_forms_hint": "for verbs: present-tense il/elle form and passé composé participle; otherwise null",
    },
    "Spanish": {
        "display": "Spanish (Español)",
        "articles": ("el", "la"),
        "article_note": "el or la",
        "neural_voice": "es-ES-ElviraNeural",
        "locale_lang": "es",
        "locale_country": "ES",
        "article_prompt": "Nouns must include the correct article (el or la) and the correct plural.",
        "extra_forms_hint": "for verbs: present-tense él/ella form and past participle; otherwise null",
    },
}

LEVEL_MODE_OPTIONS: list[tuple[str, str]] = [
    ("auto_a1_a2", "A1 → A2  (Auto: Beginner to Elementary)"),
    ("A1", "A1  (Beginner)"),
    ("auto_a2_b1", "A2 → B1  (Auto: Elementary to Intermediate)"),
    ("A2", "A2  (Elementary)"),
    ("auto_b1_b2", "B1 → B2  (Auto: Intermediate to Upper)"),
    ("B1", "B1  (Intermediate)"),
    ("auto_b2_c1", "B2 → C1  (Auto: Upper to Advanced)"),
    ("B2", "B2  (Upper Intermediate)"),
    ("auto_c1_c2", "C1 → C2  (Auto: Advanced to Mastery)"),
    ("C1", "C1  (Advanced)"),
    ("C2", "C2  (Mastery / Near-Native)"),
]

THEMES_BY_LEVEL: dict[str, list[str]] = {
    "A1": [
        "greetings and polite phrases",
        "introducing yourself and nationality",
        "family members and relatives",
        "friends and simple relationships",
        "breakfast foods and drinks",
        "fruits and vegetables",
        "supermarket shopping and groceries",
        "numbers, prices and paying",
        "clock time and telling the hour",
        "days, months and seasons",
        "rooms and furniture at home",
        "kitchen items and tableware",
        "getting around: bus, train and taxi",
        "asking for and giving directions",
        "parts of the body",
        "visiting the doctor (basic symptoms)",
        "weather and temperature",
        "classroom and basic study words",
        "common jobs and workplaces",
        "hobbies and weekend fun",
        "places in town (bakery, bank, park)",
        "everyday clothes and shoes",
        "colours, shapes and basic adjectives",
        "daily routine verbs (morning to night)",
        "pets and common animals",
        "café drinks and simple snacks",
    ],
    "A2": [
        "travel planning and booking hotels",
        "at the airport and train station",
        "restaurants, menus and ordering",
        "cooking, recipes and ingredients",
        "doctor appointments and pharmacy",
        "renting an apartment and furniture",
        "neighbourhood and living with flatmates",
        "phones, internet and everyday apps",
        "social media and messaging",
        "feelings, moods and reactions",
        "giving simple opinions and reasons",
        "nature, parks and outdoor walks",
        "birthdays, holidays and celebrations",
        "post office, bank and everyday errands",
        "sports, gym and staying active",
        "courses, exams and learning habits",
        "city life vs countryside",
        "describing appearance and personality",
        "time words and story connectors",
        "everyday separable verbs",
        "clothing sizes, styles and returns",
        "music, movies and concerts",
        "weather problems and packing",
        "making plans and cancelling politely",
        "office basics and simple emails",
        "recycling and household chores",
    ],
    "B1": [
        "job interviews and career goals",
        "teamwork and workplace communication",
        "remote work and productivity",
        "news headlines and current events",
        "healthy habits, sleep and stress",
        "mental wellbeing and work-life balance",
        "university, training and lifelong learning",
        "books, cinema and cultural reviews",
        "climate, energy and sustainability",
        "eco-friendly shopping and waste",
        "friendship, conflict and compromise",
        "travel complaints, delays and refunds",
        "personal budgeting, saving and banking",
        "online shopping, delivery and warranties",
        "volunteering and local community",
        "science, tech and everyday innovation",
        "privacy, passwords and digital safety",
        "making arguments and weighing pros/cons",
        "useful German idioms and sayings",
        "abstract nouns for expressing ideas",
        "reflexive and prepositional verbs",
        "cause, effect and contrast connectors",
        "public transport and urban mobility",
        "moving house and dealing with landlords",
        "German culture, traditions and etiquette",
        "goals, dreams and future plans",
    ],
    "B2": [
        "leadership, negotiation and meetings",
        "economics, inflation and job market",
        "media literacy and fact-checking",
        "ethics of AI and modern technology",
        "politics, elections and civic debate",
        "renewable energy and global climate policy",
        "psychology, bias and decision making",
        "literature, art criticism and theatre",
        "academic writing and structured essays",
        "complex connectors and formal phrasing",
        "nuanced emotions and subtle tones",
        "healthcare systems and medical ethics",
        "migration, diversity and integration",
        "entrepreneurship and start-up culture",
        "law, consumer rights and contracts",
        "architecture, design and city planning",
        "history, memory and social change",
        "advanced idiomatic expressions",
        "passive voice and indirect speech contexts",
        "formal emails and persuasive proposals",
    ],
    "C1": [
        "academic research and critical analysis",
        "corporate strategy and diplomacy",
        "subtle irony, humour and understatement",
        "jurisprudence, regulation and ethics",
        "macroeconomics and global markets",
        "advanced rhetoric and public speaking",
        "philosophy, epistemology and logic",
        "literary style and narrative devices",
        "scientific controversies and peer review",
        "urban sustainability and policy trade-offs",
        "cognitive biases and behavioural science",
        "nuanced modal particles and register",
        "functional verb constructions",
        "cultural critique and contemporary art",
    ],
    "C2": [
        "classic literature and archival prose",
        "high-level diplomatic and legal nuance",
        "fine stylistic synonyms and collocations",
        "philosophical discourse and abstraction",
        "idiomatic mastery and regional flair",
        "journalistic commentary and satire",
        "metaphor, allegory and poetic phrasing",
        "sociolinguistics and language evolution",
        "complex argumentation and rebuttal",
        "specialist register across disciplines",
    ],
}


def get_all_unique_themes() -> list[str]:
    """Return all built-in themes across all levels, deduplicated and sorted A-Z."""
    seen: set[str] = set()
    result: list[str] = []
    for themes in THEMES_BY_LEVEL.values():
        for t in themes:
            if t not in seen:
                seen.add(t)
                result.append(t)
    return sorted(result, key=str.casefold)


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
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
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
