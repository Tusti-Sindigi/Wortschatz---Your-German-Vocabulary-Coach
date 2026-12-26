"""Local quiz generation and tolerant German answer grading."""

from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal, Optional

from core.models import VocabWord


QuestionType = Literal[
    "en_to_de",
    "de_to_en",
    "fill_blank",
    "article_choice",
    "plural_recall",
]

_ASCII_REPLACEMENTS = str.maketrans(
    {
        # German
        "ä": "ae",
        "ö": "oe",
        "ü": "ue",
        "ß": "ss",
        # French / Spanish accents
        "à": "a",
        "â": "a",
        "á": "a",
        "è": "e",
        "é": "e",
        "ê": "e",
        "ë": "e",
        "î": "i",
        "ï": "i",
        "í": "i",
        "ô": "o",
        "ó": "o",
        "ù": "u",
        "û": "u",
        "ú": "u",
        "ç": "c",
        "ñ": "n",
    }
)


@dataclass(frozen=True)
class QuizQuestion:
    """A single locally generated quiz question."""

    word_id: int
    question_type: QuestionType
    prompt: str
    expected_answers: list[str]
    display_answer: str
    choices: Optional[list[str]] = None
    hint: Optional[str] = None


@dataclass(frozen=True)
class AnswerResult:
    """Evaluation result for a user's quiz response."""

    correct: bool
    ascii_fallback_used: bool
    note: Optional[str] = None


def _clean_text(text: str) -> str:
    normalized = unicodedata.normalize("NFC", text or "").strip()
    normalized = " ".join(normalized.split())
    return normalized.lower()


def to_ascii_german(text: str) -> str:
    """Convert German umlauts and ß to ASCII digraphs after casefolding."""
    return _clean_text(text).translate(_ASCII_REPLACEMENTS)


def evaluate_answer(
    user_answer: str,
    expected_answers: list[str],
    canonical_display: str,
) -> AnswerResult:
    """Grade user answer tolerantly (case, ä/ae, ö/oe, ü/ue, ß/ss)."""
    cleaned_user = _clean_text(user_answer)
    if not cleaned_user:
        return AnswerResult(correct=False, ascii_fallback_used=False)

    cleaned_expected = [_clean_text(ans) for ans in expected_answers if ans.strip()]
    if cleaned_user in cleaned_expected:
        return AnswerResult(correct=True, ascii_fallback_used=False)

    ascii_user = to_ascii_german(user_answer)
    ascii_expected = [to_ascii_german(ans) for ans in expected_answers if ans.strip()]
    if ascii_user in ascii_expected:
        return AnswerResult(
            correct=True,
            ascii_fallback_used=True,
            note=f"Marked correct! (English keyboard spelling accepted — native spelling: {canonical_display})",
        )

    return AnswerResult(correct=False, ascii_fallback_used=False)


def _has_valid_plural(word: VocabWord) -> bool:
    if not word.plural:
        return False
    p = word.plural.strip()
    return p not in {"", "-", "—", "none", "None"}


def _make_en_to_de(word: VocabWord) -> QuizQuestion:
    if word.article:
        canonical = f"{word.article} {word.lemma}"
        prompt = f"Translate to German (include der/die/das): **{word.english}**"
        expected = [canonical]
    else:
        canonical = word.lemma
        prompt = f"Translate to German: **{word.english}**"
        expected = [canonical]
    return QuizQuestion(
        word_id=word.id,
        question_type="en_to_de",
        prompt=prompt,
        expected_answers=expected,
        display_answer=canonical,
    )


def _make_de_to_en(word: VocabWord) -> QuizQuestion:
    de_display = f"{word.article} {word.lemma}" if word.article else word.lemma
    parts = [p.strip() for p in re.split(r"[,;/]", word.english) if p.strip()]
    expected = [word.english] + parts
    return QuizQuestion(
        word_id=word.id,
        question_type="de_to_en",
        prompt=f"Translate to English: **{de_display}**",
        expected_answers=list(dict.fromkeys(expected)),
        display_answer=word.english,
    )


def _make_fill_blank(word: VocabWord) -> Optional[QuizQuestion]:
    pattern = re.compile(rf"\b({re.escape(word.lemma)}\w*)\b", re.IGNORECASE)
    match = pattern.search(word.example_de)
    if not match:
        return None
    matched_token = match.group(1)
    blanked = pattern.sub("______", word.example_de, count=1)
    return QuizQuestion(
        word_id=word.id,
        question_type="fill_blank",
        prompt=f"Fill in the blank:\n\n> {blanked}\n\n*Meaning: {word.example_en}*",
        expected_answers=list(dict.fromkeys([matched_token, word.lemma])),
        display_answer=matched_token,
        hint=f"English cue: {word.english}",
    )


def _make_article_choice(word: VocabWord) -> Optional[QuizQuestion]:
    if word.article in {"der", "die", "das"}:
        choices = ["der", "die", "das"]
    elif word.article in {"le", "la", "l'"}:
        choices = ["le", "la", "l'"]
    elif word.article == "el":
        choices = ["el", "la"]
    else:
        return None
    return QuizQuestion(
        word_id=word.id,
        question_type="article_choice",
        prompt=f"Choose the correct article for **{word.lemma}** ({word.english}):",
        expected_answers=[word.article],
        display_answer=word.article,
        choices=choices,
    )


def _make_plural_recall(word: VocabWord) -> Optional[QuizQuestion]:
    if not _has_valid_plural(word):
        return None
    plural = word.plural.strip()  # type: ignore[union-attr]
    label = f"{word.article} {word.lemma}" if word.article else word.lemma
    return QuizQuestion(
        word_id=word.id,
        question_type="plural_recall",
        prompt=f"What is the plural form of **{label}** ({word.english})?",
        expected_answers=[plural, f"die {plural}"],
        display_answer=f"die {plural}",
    )


def build_quiz(
    current_words: list[VocabWord],
    due_words: list[VocabWord],
    target_count: int = 10,
    seed: Optional[int] = None,
) -> list[QuizQuestion]:
    """Build a mixed local quiz (~10 questions) from current set + up to 5 due words."""
    rng = random.Random(seed)

    seen_ids: set[int] = set()
    pool: list[VocabWord] = []
    for w in list(current_words) + list(due_words[:5]):
        if w.id not in seen_ids:
            seen_ids.add(w.id)
            pool.append(w)

    if not pool:
        return []

    candidates: list[QuizQuestion] = []
    for w in pool:
        candidates.append(_make_en_to_de(w))
        candidates.append(_make_de_to_en(w))
        if q := _make_fill_blank(w):
            candidates.append(q)
        if q := _make_article_choice(w):
            candidates.append(q)
        if q := _make_plural_recall(w):
            candidates.append(q)

    rng.shuffle(candidates)

    # Prefer diversity of question types & words up to target_count
    selected: list[QuizQuestion] = []
    used_pairs: set[tuple[int, str]] = set()
    for q in candidates:
        key = (q.word_id, q.question_type)
        if key not in used_pairs:
            selected.append(q)
            used_pairs.add(key)
        if len(selected) >= target_count:
            break

    return selected
