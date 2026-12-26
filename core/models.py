"""Pydantic schemas for Gemini structured output and application domain models."""

from __future__ import annotations

from datetime import date
import re
import unicodedata
from typing import Literal, Optional

from pydantic import BaseModel, Field


_ARTICLE_PREFIX_RE = re.compile(r"^(?:der|die|das|le|la|les|el|los|las)\s+|^l'\s*", re.IGNORECASE)


def normalize_lemma(text: str) -> str:
    """Normalise a German word form (NFC, strip leading article & whitespace, casefold)."""
    cleaned = unicodedata.normalize("NFC", text or "").strip()
    cleaned = _ARTICLE_PREFIX_RE.sub("", cleaned).strip()
    cleaned = " ".join(cleaned.split())
    return cleaned.casefold()


ArticleType = Optional[str]
CefrLevel = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
WordStatus = Literal["unverified", "self_checked", "user_verified", "flagged"]


class VerbExtraForms(BaseModel):
    """Extra conjugated forms for German verbs."""

    present_3rd: Optional[str] = Field(
        default=None,
        description="Present-tense er/sie/es form, e.g. 'spricht'. Null for non-verbs.",
    )
    partizip_ii: Optional[str] = Field(
        default=None,
        description="Partizip II form (with auxiliary if helpful, e.g. 'hat gesprochen' or 'ist gegangen'). Null for non-verbs.",
    )


class GeneratedWord(BaseModel):
    """Single German vocabulary entry returned by Gemini."""

    lemma: str = Field(
        description="Dictionary form of the German word WITHOUT article (e.g. 'Tisch', 'sprechen', 'schnell')."
    )
    article: Optional[str] = Field(
        default=None,
        description="Grammatical article for nouns (e.g. der/die/das, le/la/l', el/la); null for verbs, adjectives, etc.",
    )
    pos: str = Field(
        description="Part of speech: 'noun', 'verb', 'adjective', 'adverb', 'phrase', etc."
    )
    plural: Optional[str] = Field(
        default=None,
        description="Plural form for nouns (e.g. 'Tische', 'Äpfel', or '-' if uncountable). Null for non-nouns.",
    )
    english: str = Field(description="Clear, concise English translation.")
    example_de: str = Field(
        description="Natural German example sentence (6-10 words, A1-A2 grammar) using the target word."
    )
    example_en: str = Field(description="English translation of the example sentence.")
    pronunciation_hint: str = Field(
        description="Simple English-friendly respelling (e.g. 'SHPREH-khen')."
    )
    memory_hook: str = Field(
        description="Short memorable mnemonic, cognate, or vivid mental image."
    )
    cefr: CefrLevel = Field(description="CEFR level: A1, A2, or B1.")
    theme: str = Field(description="Theme name for this vocabulary set.")
    extra_forms: Optional[VerbExtraForms] = Field(
        default=None,
        description="For verbs: present_3rd and partizip_ii. Otherwise null.",
    )


class GeneratedWordSet(BaseModel):
    """Structured response for a vocabulary set."""

    words: list[GeneratedWord] = Field(
        description="List of generated German vocabulary words."
    )


class WordCorrection(BaseModel):
    """Correction item from the self-check audit pass."""

    original_lemma: str = Field(
        description="The lemma of the word being audited (must match input)."
    )
    changed: bool = Field(
        description="True if any field needed correction; false if already accurate."
    )
    change_summary: Optional[str] = Field(
        default=None,
        description="Brief note explaining what was corrected, or null if unchanged.",
    )
    corrected_word: GeneratedWord = Field(
        description="The verified or corrected word entry."
    )


class SelfCheckResponse(BaseModel):
    """Structured response for the Gemini self-check audit pass."""

    items: list[WordCorrection] = Field(
        description="Audited items, one per input word."
    )


class VocabSet(BaseModel):
    """Stored vocabulary set."""

    id: int
    set_number: int
    theme: str
    cefr: str
    start_date: date
    model_used: str
    created_at: str


class VocabWord(BaseModel):
    """Stored vocabulary word."""

    id: int
    set_id: int
    lemma: str
    lemma_norm: str
    article: Optional[str] = None
    pos: str
    plural: Optional[str] = None
    english: str
    example_de: str
    example_en: str
    pronunciation_hint: str
    memory_hook: str
    extra_forms: Optional[dict] = None
    theme: str
    cefr: str
    status: WordStatus = "unverified"
    created_at: str


class WordProgress(BaseModel):
    """Leitner spaced-repetition progress for a word."""

    word_id: int
    box: int = 1
    next_review_date: date
    times_seen: int = 0
    times_correct: int = 0


class StoryVocabItem(BaseModel):
    """Key vocabulary highlight inside a daily German short story."""

    german: str = Field(description="German word or phrase as used in the story (with article if noun).")
    english: str = Field(description="Concise English meaning in context.")


class StoryGrammarPoint(BaseModel):
    """Detailed explanation of a grammar structure used in the daily story."""

    pattern: str = Field(description="Name of the German grammar point (e.g. 'Separable verbs', 'Perfekt tense', 'weil subordinate clause').")
    example_from_story: str = Field(description="Exact sentence or phrase quoted from the story.")
    explanation: str = Field(description="Clear, detailed English explanation of how this grammar works here.")


class GeneratedStory(BaseModel):
    """Structured daily German short story returned by Gemini."""

    title_de: str = Field(description="Short engaging German title.")
    title_en: str = Field(description="English translation of the title.")
    story_de: str = Field(description="Natural German short story (~260-350 words, 3-5 paragraphs) at the requested CEFR level.")
    story_en: str = Field(description="Accurate, natural English translation of the story.")
    vocab_highlights: list[StoryVocabItem] = Field(
        description="4 to 6 key vocabulary words (including today's words) from the story."
    )
    difficult_words: list[StoryVocabItem] = Field(
        description="All potentially difficult, unfamiliar, or idiomatic words/phrases from the story (8-14 entries) with contextual English meanings."
    )
    grammar_notes: list[StoryGrammarPoint] = Field(
        description="4 to 6 detailed grammar explanations covering the key grammar structures used in the story."
    )
    question: str = Field(description="One short comprehension question in German about the story.")
    answer: str = Field(description="Brief model answer in German (with English in parentheses).")


class StoredStory(BaseModel):
    """Short story persisted in SQLite."""

    id: int
    story_date: date
    cefr: str
    title_de: str
    title_en: str
    story_de: str
    story_en: str
    vocab_highlights: list[StoryVocabItem]
    difficult_words: list[StoryVocabItem] = Field(default_factory=list)
    grammar_notes: list[StoryGrammarPoint] = Field(default_factory=list)
    question: str
    answer: str
    model_used: str
    created_at: str
