"""SQLite database schema, atomic persistence, and query helpers for Wortschatz."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from core.models import (
    GeneratedStory,
    GeneratedWord,
    StoredStory,
    StoryGrammarPoint,
    StoryVocabItem,
    VocabSet,
    VocabWord,
    WordProgress,
    WordStatus,
    normalize_lemma,
)


@contextmanager
def get_connection(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with foreign keys enabled and row_factory set."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str) -> None:
    """Create all required tables if they do not exist."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                set_number INTEGER NOT NULL UNIQUE,
                theme TEXT NOT NULL,
                cefr TEXT NOT NULL,
                start_date TEXT NOT NULL,
                model_used TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS words (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                set_id INTEGER NOT NULL REFERENCES sets(id) ON DELETE CASCADE,
                lemma TEXT NOT NULL,
                lemma_norm TEXT NOT NULL UNIQUE,
                article TEXT,
                pos TEXT NOT NULL,
                plural TEXT,
                english TEXT NOT NULL,
                example_de TEXT NOT NULL,
                example_en TEXT NOT NULL,
                pronunciation_hint TEXT NOT NULL,
                memory_hook TEXT NOT NULL,
                extra_forms TEXT,
                theme TEXT NOT NULL,
                cefr TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'unverified',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS word_progress (
                word_id INTEGER PRIMARY KEY REFERENCES words(id) ON DELETE CASCADE,
                box INTEGER NOT NULL DEFAULT 1 CHECK (box BETWEEN 1 AND 5),
                next_review_date TEXT NOT NULL,
                times_seen INTEGER NOT NULL DEFAULT 0,
                times_correct INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
                question_type TEXT NOT NULL,
                correct INTEGER NOT NULL CHECK (correct IN (0, 1)),
                session_date TEXT NOT NULL,
                answered_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS stories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                story_date TEXT NOT NULL UNIQUE,
                cefr TEXT NOT NULL,
                title_de TEXT NOT NULL,
                title_en TEXT NOT NULL,
                story_de TEXT NOT NULL,
                story_en TEXT NOT NULL,
                vocab_highlights TEXT NOT NULL,
                difficult_words TEXT NOT NULL DEFAULT '[]',
                grammar_notes TEXT NOT NULL DEFAULT '[]',
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                model_used TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        # Safe schema migration for existing DBs created before difficult_words / grammar_notes
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(stories)").fetchall()}
        if "difficult_words" not in cols:
            conn.execute("ALTER TABLE stories ADD COLUMN difficult_words TEXT NOT NULL DEFAULT '[]'")
        if "grammar_notes" not in cols:
            conn.execute("ALTER TABLE stories ADD COLUMN grammar_notes TEXT NOT NULL DEFAULT '[]'")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row_to_set(row: sqlite3.Row) -> VocabSet:
    return VocabSet(
        id=row["id"],
        set_number=row["set_number"],
        theme=row["theme"],
        cefr=row["cefr"],
        start_date=date.fromisoformat(row["start_date"]),
        model_used=row["model_used"],
        created_at=row["created_at"],
    )


def _row_to_word(row: sqlite3.Row) -> VocabWord:
    extra_raw = row["extra_forms"]
    extra = json.loads(extra_raw) if extra_raw else None
    return VocabWord(
        id=row["id"],
        set_id=row["set_id"],
        lemma=row["lemma"],
        lemma_norm=row["lemma_norm"],
        article=row["article"],
        pos=row["pos"],
        plural=row["plural"],
        english=row["english"],
        example_de=row["example_de"],
        example_en=row["example_en"],
        pronunciation_hint=row["pronunciation_hint"],
        memory_hook=row["memory_hook"],
        extra_forms=extra,
        theme=row["theme"],
        cefr=row["cefr"],
        status=row["status"],
        created_at=row["created_at"],
    )


def _row_to_progress(row: sqlite3.Row) -> WordProgress:
    return WordProgress(
        word_id=row["word_id"],
        box=row["box"],
        next_review_date=date.fromisoformat(row["next_review_date"]),
        times_seen=row["times_seen"],
        times_correct=row["times_correct"],
    )


def get_latest_set(db_path: Path | str) -> Optional[VocabSet]:
    """Return the most recently created vocabulary set, or None."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM sets ORDER BY set_number DESC LIMIT 1"
        ).fetchone()
        return _row_to_set(row) if row else None


def get_all_sets(db_path: Path | str) -> list[VocabSet]:
    """Return all vocabulary sets ordered newest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM sets ORDER BY set_number DESC").fetchall()
        return [_row_to_set(r) for r in rows]


def get_words_for_set(db_path: Path | str, set_id: int) -> list[VocabWord]:
    """Return all words belonging to a given set."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM words WHERE set_id = ? ORDER BY id ASC", (set_id,)
        ).fetchall()
        return [_row_to_word(r) for r in rows]


def get_all_words(db_path: Path | str) -> list[VocabWord]:
    """Return all words across all sets."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM words ORDER BY id ASC").fetchall()
        return [_row_to_word(r) for r in rows]


def get_word_by_id(db_path: Path | str, word_id: int) -> Optional[VocabWord]:
    """Return a single word by ID."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
        return _row_to_word(row) if row else None


def get_all_used_forms(db_path: Path | str) -> tuple[list[str], set[str]]:
    """Return (display_lemmas, blocked_normalized_forms) across all existing words.

    blocked_normalized_forms includes lemma_norm, normalized plurals, and
    normalized verb extra_forms so no form can repeat.
    """
    display_lemmas: list[str] = []
    blocked_norms: set[str] = set()
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT lemma, lemma_norm, article, plural, extra_forms FROM words ORDER BY id ASC"
        ).fetchall()
        for row in rows:
            lemma_display = f"{row['article']} {row['lemma']}" if row["article"] else row["lemma"]
            display_lemmas.append(lemma_display)
            blocked_norms.add(row["lemma_norm"])

            plural = row["plural"]
            if plural and plural.strip() not in {"-", "—", "none", "None"}:
                norm_plural = normalize_lemma(plural)
                if norm_plural:
                    blocked_norms.add(norm_plural)

            if row["extra_forms"]:
                try:
                    extra = json.loads(row["extra_forms"])
                    if isinstance(extra, dict):
                        for val in extra.values():
                            if isinstance(val, str) and val.strip():
                                # Also check last token for 'hat gesprochen' -> 'gesprochen'
                                norm_val = normalize_lemma(val)
                                if norm_val:
                                    blocked_norms.add(norm_val)
                                parts = norm_val.split()
                                if len(parts) > 1:
                                    blocked_norms.add(parts[-1])
                except (json.JSONDecodeError, TypeError):
                    pass
    return display_lemmas, blocked_norms


def save_set_with_words(
    db_path: Path | str,
    set_number: int,
    theme: str,
    cefr: str,
    start_date: date,
    model_used: str,
    words: list[GeneratedWord],
    status: WordStatus = "self_checked",
) -> tuple[VocabSet, list[VocabWord]]:
    """Atomically save a new set, its words, and initial Leitner progress."""
    now = _utc_now_iso()
    start_iso = start_date.isoformat()

    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO sets (set_number, theme, cefr, start_date, model_used, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (set_number, theme, cefr, start_iso, model_used, now),
        )
        set_id = cur.lastrowid

        for w in words:
            lemma_clean = w.lemma.strip()
            # Ensure article is not duplicated inside lemma
            lemma_norm = normalize_lemma(lemma_clean)
            extra_json = (
                json.dumps(w.extra_forms.model_dump(exclude_none=True), ensure_ascii=False)
                if w.extra_forms
                else None
            )
            w_cur = conn.execute(
                """
                INSERT INTO words (
                    set_id, lemma, lemma_norm, article, pos, plural,
                    english, example_de, example_en, pronunciation_hint,
                    memory_hook, extra_forms, theme, cefr, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    set_id,
                    lemma_clean,
                    lemma_norm,
                    w.article,
                    w.pos.strip().lower(),
                    w.plural.strip() if w.plural else None,
                    w.english.strip(),
                    w.example_de.strip(),
                    w.example_en.strip(),
                    w.pronunciation_hint.strip(),
                    w.memory_hook.strip(),
                    extra_json,
                    theme,
                    cefr,
                    status,
                    now,
                ),
            )
            word_id = w_cur.lastrowid
            conn.execute(
                """
                INSERT INTO word_progress (word_id, box, next_review_date, times_seen, times_correct)
                VALUES (?, 1, ?, 0, 0)
                """,
                (word_id, start_iso),
            )

        set_row = conn.execute("SELECT * FROM sets WHERE id = ?", (set_id,)).fetchone()
        word_rows = conn.execute(
            "SELECT * FROM words WHERE set_id = ? ORDER BY id ASC", (set_id,)
        ).fetchall()
        return _row_to_set(set_row), [_row_to_word(r) for r in word_rows]


def update_word_status(db_path: Path | str, word_id: int, status: WordStatus) -> None:
    """Update a word's verification status."""
    with get_connection(db_path) as conn:
        conn.execute("UPDATE words SET status = ? WHERE id = ?", (status, word_id))


def replace_word_in_db(
    db_path: Path | str,
    word_id: int,
    new_word: GeneratedWord,
    today: date,
    status: WordStatus = "self_checked",
) -> VocabWord:
    """Replace an existing flagged word in place and reset its review progress."""
    lemma_clean = new_word.lemma.strip()
    lemma_norm = normalize_lemma(lemma_clean)
    extra_json = (
        json.dumps(new_word.extra_forms.model_dump(exclude_none=True), ensure_ascii=False)
        if new_word.extra_forms
        else None
    )
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE words
            SET lemma = ?, lemma_norm = ?, article = ?, pos = ?, plural = ?,
                english = ?, example_de = ?, example_en = ?, pronunciation_hint = ?,
                memory_hook = ?, extra_forms = ?, theme = ?, cefr = ?, status = ?
            WHERE id = ?
            """,
            (
                lemma_clean,
                lemma_norm,
                new_word.article,
                new_word.pos.strip().lower(),
                new_word.plural.strip() if new_word.plural else None,
                new_word.english.strip(),
                new_word.example_de.strip(),
                new_word.example_en.strip(),
                new_word.pronunciation_hint.strip(),
                new_word.memory_hook.strip(),
                extra_json,
                new_word.theme.strip(),
                new_word.cefr,
                status,
                word_id,
            ),
        )
        conn.execute(
            """
            UPDATE word_progress
            SET box = 1, next_review_date = ?, times_seen = 0, times_correct = 0
            WHERE word_id = ?
            """,
            (today.isoformat(), word_id),
        )
        row = conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone()
        return _row_to_word(row)


def get_setting(db_path: Path | str, key: str, default: Optional[str] = None) -> Optional[str]:
    """Fetch a setting value from SQLite."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(db_path: Path | str, key: str, value: str) -> None:
    """Persist a setting key/value pair in SQLite."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )


def delete_setting(db_path: Path | str, key: str) -> None:
    """Remove a setting key from SQLite."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM settings WHERE key = ?", (key,))


def get_all_settings(db_path: Path | str) -> dict[str, str]:
    """Return all settings stored in SQLite."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}


def get_word_progress(db_path: Path | str, word_id: int) -> Optional[WordProgress]:
    """Return Leitner progress for a word."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM word_progress WHERE word_id = ?", (word_id,)
        ).fetchone()
        return _row_to_progress(row) if row else None


def upsert_word_progress(
    db_path: Path | str,
    word_id: int,
    box: int,
    next_review_date: date,
    times_seen: int,
    times_correct: int,
) -> None:
    """Insert or update Leitner progress for a word."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO word_progress (word_id, box, next_review_date, times_seen, times_correct)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(word_id) DO UPDATE SET
                box = excluded.box,
                next_review_date = excluded.next_review_date,
                times_seen = excluded.times_seen,
                times_correct = excluded.times_correct
            """,
            (word_id, box, next_review_date.isoformat(), times_seen, times_correct),
        )


def get_due_words(
    db_path: Path | str,
    today: date,
    exclude_set_id: Optional[int] = None,
    limit: int = 5,
) -> list[VocabWord]:
    """Return older words due for Leitner review (next_review_date <= today)."""
    with get_connection(db_path) as conn:
        if exclude_set_id is not None:
            rows = conn.execute(
                """
                SELECT w.*
                FROM words w
                JOIN word_progress wp ON wp.word_id = w.id
                WHERE wp.next_review_date <= ?
                  AND w.set_id != ?
                ORDER BY wp.next_review_date ASC, wp.box ASC, w.id ASC
                LIMIT ?
                """,
                (today.isoformat(), exclude_set_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT w.*
                FROM words w
                JOIN word_progress wp ON wp.word_id = w.id
                WHERE wp.next_review_date <= ?
                ORDER BY wp.next_review_date ASC, wp.box ASC, w.id ASC
                LIMIT ?
                """,
                (today.isoformat(), limit),
            ).fetchall()
        return [_row_to_word(r) for r in rows]


def record_quiz_attempt(
    db_path: Path | str,
    word_id: int,
    question_type: str,
    correct: bool,
    session_date: date,
) -> None:
    """Persist a single quiz attempt."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO quiz_attempts (word_id, question_type, correct, session_date, answered_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (word_id, question_type, 1 if correct else 0, session_date.isoformat(), _utc_now_iso()),
        )


def get_word_accuracy_stats(db_path: Path | str) -> list[dict]:
    """Return per-word attempt statistics."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT w.id, w.lemma, w.article, w.english, w.set_id, s.set_number,
                   COALESCE(wp.box, 1) AS box,
                   COALESCE(wp.times_seen, 0) AS times_seen,
                   COALESCE(wp.times_correct, 0) AS times_correct,
                   COUNT(qa.id) AS quiz_attempts,
                   COALESCE(SUM(qa.correct), 0) AS quiz_correct
            FROM words w
            JOIN sets s ON s.id = w.set_id
            LEFT JOIN word_progress wp ON wp.word_id = w.id
            LEFT JOIN quiz_attempts qa ON qa.word_id = w.id
            GROUP BY w.id
            ORDER BY s.set_number DESC, w.id ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]


def get_quiz_session_dates(db_path: Path | str) -> list[date]:
    """Return distinct quiz session dates sorted ascending."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT session_date FROM quiz_attempts ORDER BY session_date ASC"
        ).fetchall()
        return [date.fromisoformat(r["session_date"]) for r in rows]


def _row_to_story(row: sqlite3.Row) -> StoredStory:
    raw_highlights = json.loads(row["vocab_highlights"]) if row["vocab_highlights"] else []
    highlights = [StoryVocabItem.model_validate(item) for item in raw_highlights]
    raw_diff = json.loads(row["difficult_words"]) if "difficult_words" in row.keys() and row["difficult_words"] else []
    difficult = [StoryVocabItem.model_validate(item) for item in raw_diff]
    raw_grammar = json.loads(row["grammar_notes"]) if "grammar_notes" in row.keys() and row["grammar_notes"] else []
    grammar = [StoryGrammarPoint.model_validate(item) for item in raw_grammar]
    return StoredStory(
        id=row["id"],
        story_date=date.fromisoformat(row["story_date"]),
        cefr=row["cefr"],
        title_de=row["title_de"],
        title_en=row["title_en"],
        story_de=row["story_de"],
        story_en=row["story_en"],
        vocab_highlights=highlights,
        difficult_words=difficult,
        grammar_notes=grammar,
        question=row["question"],
        answer=row["answer"],
        model_used=row["model_used"],
        created_at=row["created_at"],
    )


def get_story_by_date(db_path: Path | str, story_date: date) -> Optional[StoredStory]:
    """Return the saved short story for a specific date, or None."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM stories WHERE story_date = ?", (story_date.isoformat(),)
        ).fetchone()
        return _row_to_story(row) if row else None


def get_all_stories(db_path: Path | str) -> list[StoredStory]:
    """Return all saved short stories ordered newest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM stories ORDER BY story_date DESC").fetchall()
        return [_row_to_story(r) for r in rows]


def prune_old_stories(db_path: Path | str, keep_date: date) -> int:
    """Delete all stories not from `keep_date` so only today's story is kept."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM stories WHERE story_date != ?", (keep_date.isoformat(),)
        )
        return cur.rowcount


def save_story(
    db_path: Path | str,
    story_date: date,
    cefr: str,
    story: GeneratedStory,
    model_used: str,
) -> StoredStory:
    """Insert or replace the daily short story for a date."""
    now = _utc_now_iso()
    highlights_json = json.dumps(
        [item.model_dump() for item in story.vocab_highlights],
        ensure_ascii=False,
    )
    difficult_json = json.dumps(
        [item.model_dump() for item in story.difficult_words],
        ensure_ascii=False,
    )
    grammar_json = json.dumps(
        [item.model_dump() for item in story.grammar_notes],
        ensure_ascii=False,
    )
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO stories (
                story_date, cefr, title_de, title_en, story_de, story_en,
                vocab_highlights, difficult_words, grammar_notes,
                question, answer, model_used, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(story_date) DO UPDATE SET
                cefr = excluded.cefr,
                title_de = excluded.title_de,
                title_en = excluded.title_en,
                story_de = excluded.story_de,
                story_en = excluded.story_en,
                vocab_highlights = excluded.vocab_highlights,
                difficult_words = excluded.difficult_words,
                grammar_notes = excluded.grammar_notes,
                question = excluded.question,
                answer = excluded.answer,
                model_used = excluded.model_used,
                created_at = excluded.created_at
            """,
            (
                story_date.isoformat(),
                cefr,
                story.title_de.strip(),
                story.title_en.strip(),
                story.story_de.strip(),
                story.story_en.strip(),
                highlights_json,
                difficult_json,
                grammar_json,
                story.question.strip(),
                story.answer.strip(),
                model_used,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM stories WHERE story_date = ?", (story_date.isoformat(),)
        ).fetchone()
        return _row_to_story(row)
