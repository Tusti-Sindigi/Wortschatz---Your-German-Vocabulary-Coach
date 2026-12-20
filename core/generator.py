"""Gemini-powered German vocabulary generator with no-repetition enforcement and self-check."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Optional

from google import genai
from google.genai import types

from core.db import (
    get_all_used_forms,
    replace_word_in_db,
    save_set_with_words,
    save_story,
)
from core.models import (
    GeneratedStory,
    GeneratedWord,
    GeneratedWordSet,
    SelfCheckResponse,
    StoredStory,
    VocabSet,
    VocabWord,
    normalize_lemma,
)


SYSTEM_PROMPT_TEMPLATE = (
    "You are an experienced German teacher creating a vocabulary set for an English-speaking learner at CEFR level {level}. "
    "Choose {n} useful, high-frequency words around the theme '{theme}'. "
    "Mix parts of speech (mostly nouns, plus at least one verb or adjective when natural). "
    "Nouns must include the correct article (der, die or das) and the correct plural. "
    "Example sentences must be natural, use only A1-A2 grammar, use the target word, and be 6-10 words long. "
    "Give each word a short, memorable hook. "
    "Do NOT use any of these already-used words: {exclusion_list}. "
    "Return only valid JSON that matches the schema."
)

SELF_CHECK_SYSTEM_PROMPT = (
    "You are a strict German linguistics editor. Audit each vocabulary entry for: "
    "(1) correct grammatical article (der/die/das) for nouns and null for non-nouns, "
    "(2) accurate plural form for nouns, "
    "(3) accurate English translation, "
    "(4) natural A1-A2 German example sentence (6-10 words) that actually uses the target word, and "
    "(5) accurate English translation of the example sentence. "
    "Return every item in the same order. Set changed=true and provide a brief change_summary if you fixed anything."
)

_LEADING_ARTICLE_RE = re.compile(r"^(der|die|das)\s+(.+)$", re.IGNORECASE)


class GenerationError(Exception):
    """Raised when vocabulary generation fails or cannot satisfy uniqueness rules."""


@dataclass
class GenerationResult:
    """Result of generating and auditing a new vocabulary set."""

    vocab_set: VocabSet
    words: list[VocabWord]
    audit_changes: list[str]


def _is_retryable_api_error(exc: Exception) -> bool:
    """Return True if an exception looks like an HTTP 429 or 5xx transient error."""
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if isinstance(status_code, int) and (status_code == 429 or 500 <= status_code < 600):
        return True
    msg = str(exc).upper()
    return any(
        token in msg
        for token in ("429", "500", "502", "503", "504", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "RATE LIMIT")
    )


def _call_with_backoff(
    fn: Callable[[], Any],
    max_attempts: int = 3,
    base_delay: float = 4.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Any:
    """Invoke a Gemini API call with exponential backoff on 429/5xx errors."""
    last_exc: Optional[Exception] = None
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt == max_attempts - 1 or not _is_retryable_api_error(exc):
                raise GenerationError(_format_api_error(exc)) from exc
            sleep_fn(base_delay * (2**attempt))
    raise GenerationError(f"Gemini request failed: {last_exc}")


def _format_api_error(exc: Exception) -> str:
    """Convert raw SDK errors into friendly user-facing messages without leaking secrets."""
    msg = str(exc)
    upper = msg.upper()
    if "429" in upper or "RESOURCE_EXHAUSTED" in upper:
        if "DAY" in upper or "PERDAY" in upper or "DAILY" in upper or "QUOTA" in upper:
            return (
                "Gemini free-tier quota reached (429). Daily quotas reset at midnight Pacific Time "
                "(~1:30 PM IST). You can wait for the reset, check usage at aistudio.google.com/rate-limit, "
                "or switch GEMINI_MODEL=gemini-3.5-flash-lite in .env."
            )
        return (
            "Gemini per-minute rate limit reached (429). Please wait about 60 seconds and try again."
        )
    if "API_KEY" in upper or "401" in upper or "403" in upper or "PERMISSION_DENIED" in upper:
        return "Gemini API authentication failed. Please check GEMINI_API_KEY in your .env file."
    if any(code in upper for code in ("500", "502", "503", "504", "UNAVAILABLE")):
        return "Gemini service is temporarily unavailable (5xx). Please try again shortly."
    return f"Gemini API error: {msg}"


def _clean_generated_word(word: GeneratedWord, theme: str, cefr: str) -> GeneratedWord:
    """Ensure dictionary form has no duplicated article in lemma and consistent metadata."""
    lemma = word.lemma.strip()
    article = word.article
    match = _LEADING_ARTICLE_RE.match(lemma)
    if match and word.pos.strip().lower() == "noun":
        extracted_article = match.group(1).lower()
        lemma = match.group(2).strip()
        if article is None:
            article = extracted_article  # type: ignore[assignment]

    return word.model_copy(
        update={
            "lemma": lemma,
            "article": article,
            "theme": theme,
            "cefr": cefr,
        }
    )


def _extract_candidate_norms(word: GeneratedWord) -> set[str]:
    """Return all normalized forms associated with a candidate word."""
    norms: set[str] = set()
    lemma_norm = normalize_lemma(word.lemma)
    if lemma_norm:
        norms.add(lemma_norm)
    if word.plural and word.plural.strip() not in {"-", "—", "none", "None"}:
        plural_norm = normalize_lemma(word.plural)
        if plural_norm:
            norms.add(plural_norm)
    return norms


def _parse_structured_response(response: Any, schema_cls: type) -> Any:
    """Extract parsed Pydantic object from a google-genai response."""
    parsed = getattr(response, "parsed", None)
    if parsed is not None:
        return parsed
    text = getattr(response, "text", None)
    if text:
        return schema_cls.model_validate_json(text)
    raise GenerationError("Gemini returned an empty response.")


def _generate_unique_words(
    client: Any,
    model_id: str,
    count: int,
    level: str,
    theme: str,
    exclusion_display: list[str],
    blocked_norms: set[str],
    max_retries: int = 3,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[GeneratedWord]:
    """Request `count` unique words, retrying rejected slots up to `max_retries` times."""
    accepted: list[GeneratedWord] = []
    working_exclusions = list(exclusion_display)
    working_blocked = set(blocked_norms)

    for attempt in range(max_retries + 1):
        needed = count - len(accepted)
        if needed <= 0:
            break

        exclusion_text = ", ".join(working_exclusions) if working_exclusions else "(none yet)"
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            level=level,
            n=needed,
            theme=theme,
            exclusion_list=exclusion_text,
        )
        user_prompt = (
            f"Generate exactly {needed} German vocabulary words for CEFR {level} "
            f"on the theme '{theme}'."
        )

        def _call() -> Any:
            return client.models.generate_content(
                model=model_id,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    response_schema=GeneratedWordSet,
                    temperature=0.7,
                ),
            )

        response = _call_with_backoff(_call, sleep_fn=sleep_fn)
        parsed: GeneratedWordSet = _parse_structured_response(response, GeneratedWordSet)

        for raw_word in parsed.words:
            if len(accepted) >= count:
                break
            cleaned = _clean_generated_word(raw_word, theme=theme, cefr=level)
            lemma_norm = normalize_lemma(cleaned.lemma)
            if not lemma_norm:
                continue

            candidate_norms = _extract_candidate_norms(cleaned)
            if candidate_norms & working_blocked:
                # Track rejected word so subsequent retries also explicitly exclude it
                working_exclusions.append(cleaned.lemma)
                continue

            accepted.append(cleaned)
            working_blocked.update(candidate_norms)
            display = f"{cleaned.article} {cleaned.lemma}" if cleaned.article else cleaned.lemma
            working_exclusions.append(display)

    if len(accepted) < count:
        raise GenerationError(
            f"Could not generate {count} unique, non-repeating words after {max_retries} retries "
            f"(got {len(accepted)}). No partial set was saved."
        )

    return accepted[:count]


def _run_self_check(
    client: Any,
    model_id: str,
    words: list[GeneratedWord],
    blocked_norms: set[str],
    theme: str,
    level: str,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[list[GeneratedWord], list[str]]:
    """Run a low-temperature Gemini audit pass on the generated words."""
    payload = GeneratedWordSet(words=words).model_dump_json(indent=2)
    prompt = f"Audit and correct these {len(words)} German vocabulary entries:\n{payload}"

    def _call() -> Any:
        return client.models.generate_content(
            model=model_id,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SELF_CHECK_SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=SelfCheckResponse,
                temperature=0.1,
            ),
        )

    response = _call_with_backoff(_call, sleep_fn=sleep_fn)
    audit: SelfCheckResponse = _parse_structured_response(response, SelfCheckResponse)

    if len(audit.items) != len(words):
        return words, []

    audited_words: list[GeneratedWord] = []
    changes: list[str] = []
    batch_norms: set[str] = set()

    for orig, item in zip(words, audit.items):
        candidate = _clean_generated_word(item.corrected_word, theme=theme, cefr=level)
        cand_norm = normalize_lemma(candidate.lemma)

        # Ensure self-check never introduces a duplicate or previously used lemma
        if not cand_norm or cand_norm in blocked_norms or cand_norm in batch_norms:
            audited_words.append(orig)
            batch_norms.add(normalize_lemma(orig.lemma))
            continue

        audited_words.append(candidate)
        batch_norms.add(cand_norm)
        if item.changed:
            summary = item.change_summary or "Updated fields for accuracy"
            changes.append(f"{candidate.lemma}: {summary}")

    return audited_words, changes


def generate_new_set(
    db_path: Path | str,
    api_key: str,
    model_id: str,
    set_number: int,
    level: str,
    theme: str,
    words_per_set: int,
    today: date,
    client: Optional[Any] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> GenerationResult:
    """Generate, audit, validate, and atomically save a new vocabulary set."""
    if not api_key and client is None:
        raise GenerationError(
            "GEMINI_API_KEY is missing. Add it to your .env file to generate vocabulary sets."
        )

    genai_client = client if client is not None else genai.Client(api_key=api_key)
    exclusion_display, blocked_norms = get_all_used_forms(db_path)

    unique_words = _generate_unique_words(
        client=genai_client,
        model_id=model_id,
        count=words_per_set,
        level=level,
        theme=theme,
        exclusion_display=exclusion_display,
        blocked_norms=blocked_norms,
        max_retries=3,
        sleep_fn=sleep_fn,
    )

    audited_words, audit_changes = _run_self_check(
        client=genai_client,
        model_id=model_id,
        words=unique_words,
        blocked_norms=blocked_norms,
        theme=theme,
        level=level,
        sleep_fn=sleep_fn,
    )

    vocab_set, saved_words = save_set_with_words(
        db_path=db_path,
        set_number=set_number,
        theme=theme,
        cefr=level,
        start_date=today,
        model_used=model_id,
        words=audited_words,
        status="self_checked",
    )

    return GenerationResult(
        vocab_set=vocab_set,
        words=saved_words,
        audit_changes=audit_changes,
    )


def replace_flagged_word(
    db_path: Path | str,
    api_key: str,
    model_id: str,
    word_id: int,
    level: str,
    theme: str,
    today: date,
    client: Optional[Any] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[VocabWord, list[str]]:
    """Generate a single non-repeating replacement for a flagged word."""
    if not api_key and client is None:
        raise GenerationError(
            "GEMINI_API_KEY is missing. Add it to your .env file to replace words."
        )

    genai_client = client if client is not None else genai.Client(api_key=api_key)
    exclusion_display, blocked_norms = get_all_used_forms(db_path)

    candidates = _generate_unique_words(
        client=genai_client,
        model_id=model_id,
        count=1,
        level=level,
        theme=theme,
        exclusion_display=exclusion_display,
        blocked_norms=blocked_norms,
        max_retries=3,
        sleep_fn=sleep_fn,
    )

    audited, changes = _run_self_check(
        client=genai_client,
        model_id=model_id,
        words=candidates,
        blocked_norms=blocked_norms,
        theme=theme,
        level=level,
        sleep_fn=sleep_fn,
    )

    updated = replace_word_in_db(
        db_path=db_path,
        word_id=word_id,
        new_word=audited[0],
        today=today,
        status="self_checked",
    )
    return updated, changes


STORY_SYSTEM_PROMPT = (
    "You are an experienced German reading tutor writing a daily short story for an English-speaking learner "
    "at CEFR level {level}. Write an engaging, well-paced short story of about 260-350 words (3-5 paragraphs) "
    "on an everyday topic (travel, café, work, friendship, city walk, small mystery, slice of life). "
    "CRITICAL REQUIREMENT: You MUST naturally use ALL of today's vocabulary words in the story: {today_words}. "
    "Also weave in several previously studied words where they fit naturally: {past_words}. "
    "You may also include other useful {level} words that have not been studied yet. "
    "In your JSON response provide: "
    "(1) an accurate, natural English translation; "
    "(2) vocab_highlights: 4-6 key words (including today's words); "
    "(3) difficult_words: ALL potentially difficult, unfamiliar, separable, or idiomatic words/phrases from the story (8-14 entries) with contextual English meanings; "
    "(4) grammar_notes: 4-6 detailed grammar explanations covering the key grammar structures used in the story (e.g., verb tense, separable verbs, word order, Nebensätze, cases, prepositions, adjective endings), quoting the exact sentence from the story; "
    "(5) one short German comprehension question and its answer. "
    "Return only valid JSON matching the schema."
)


def generate_daily_story(
    db_path: Path | str,
    api_key: str,
    model_id: str,
    level: str,
    today: date,
    today_words: Optional[list[str]] = None,
    past_words: Optional[list[str]] = None,
    recent_words: Optional[list[str]] = None,
    client: Optional[Any] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> StoredStory:
    """Generate and persist today's longer German short story using all of today's words."""
    if not api_key and client is None:
        raise GenerationError(
            "GEMINI_API_KEY is missing. Add it in Settings to generate daily stories."
        )

    genai_client = client if client is not None else genai.Client(api_key=api_key)
    required_list = today_words if today_words is not None else (recent_words or [])
    required_text = ", ".join(required_list) if required_list else "(choose natural everyday words)"
    past_text = ", ".join((past_words or [])[:20]) if past_words else "(none yet)"

    system_prompt = STORY_SYSTEM_PROMPT.format(
        level=level,
        today_words=required_text,
        past_words=past_text,
    )
    user_prompt = (
        f"Write a fresh, engaging 260-350 word German short story for {today.isoformat()} "
        f"at CEFR level {level}. Make sure EVERY required word appears naturally: {required_text}."
    )

    def _call() -> Any:
        return genai_client.models.generate_content(
            model=model_id,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                response_schema=GeneratedStory,
                temperature=0.85,
            ),
        )

    response = _call_with_backoff(_call, sleep_fn=sleep_fn)
    parsed: GeneratedStory = _parse_structured_response(response, GeneratedStory)
    return save_story(
        db_path=db_path,
        story_date=today,
        cefr=level,
        story=parsed,
        model_used=model_id,
    )
