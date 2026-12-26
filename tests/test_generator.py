"""Tests for Gemini generator, no-repetition enforcement, retries, and atomic rollback."""

from datetime import date
from types import SimpleNamespace

import pytest

from core.db import get_all_sets, get_all_words, init_db
from core.generator import GenerationError, generate_new_set
from core.models import GeneratedWord, GeneratedWordSet, SelfCheckResponse, WordCorrection


def _make_word(lemma: str, article: str | None = "der", pos: str = "noun", plural: str | None = None) -> GeneratedWord:
    return GeneratedWord(
        lemma=lemma,
        article=article,  # type: ignore[arg-type]
        pos=pos,
        plural=plural or (f"{lemma}e" if pos == "noun" else None),
        english=f"english_{lemma}",
        example_de=f"Ich sehe {lemma} jeden Tag hier.",
        example_en=f"I see {lemma} every day here.",
        pronunciation_hint=lemma.upper(),
        memory_hook=f"Remember {lemma}",
        cefr="A1",
        theme="test theme",
        extra_forms=None,
    )


class _FakeModels:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        if not self._responses:
            raise RuntimeError("No more fake responses")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(parsed=item, text=item.model_dump_json())


class _FakeClient:
    def __init__(self, responses):
        self.models = _FakeModels(responses)


def _audit_pass_through(words: list[GeneratedWord]) -> SelfCheckResponse:
    return SelfCheckResponse(
        items=[
            WordCorrection(
                original_lemma=w.lemma,
                changed=False,
                change_summary=None,
                corrected_word=w,
            )
            for w in words
        ]
    )


def test_generate_set_rejects_duplicates_and_retries(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)

    set1_words = [
        _make_word("Tisch", "der", plural="Tische"),
        _make_word("Stuhl", "der", plural="Stühle"),
        _make_word("Lampe", "die", plural="Lampen"),
        _make_word("gehen", None, pos="verb"),
        _make_word("schnell", None, pos="adjective"),
    ]
    client1 = _FakeClient([
        GeneratedWordSet(words=set1_words),
        _audit_pass_through(set1_words),
    ])
    res1 = generate_new_set(
        db_path=db_path,
        api_key="fake-key",
        model_id="gemini-3.8-flash",
        set_number=1,
        level="A1",
        theme="home",
        words_per_set=5,
        today=date(2026, 12, 19),
        client=client1,
        sleep_fn=lambda _: None,
    )
    assert len(res1.words) == 5

    # Set 2: first response includes:
    # - "der Tisch" (duplicate lemma with article prefix)
    # - "Tische" (matches stored plural of Tisch!)
    # - "Brot" repeated twice inside same batch
    # - "Wasser" (unique)
    # Retry returns the remaining 3 unique words!
    batch_with_dupes = [
        _make_word("der Tisch", "der", plural="Tische"),
        _make_word("Tische", "die", plural="Tischen"),
        _make_word("Brot", "das", plural="Brote"),
        _make_word("Brot", "das", plural="Brote"),
        _make_word("Wasser", "das", plural="Wässer"),
    ]
    retry_words = [
        _make_word("Apfel", "der", plural="Äpfel"),
        _make_word("Milch", "die", plural="-"),
        _make_word("trinken", None, pos="verb"),
    ]
    expected_set2 = [
        _make_word("Brot", "das", plural="Brote"),
        _make_word("Wasser", "das", plural="Wässer"),
        *retry_words,
    ]
    client2 = _FakeClient([
        GeneratedWordSet(words=batch_with_dupes),
        GeneratedWordSet(words=retry_words),
        _audit_pass_through(expected_set2),
    ])

    res2 = generate_new_set(
        db_path=db_path,
        api_key="fake-key",
        model_id="gemini-3.8-flash",
        set_number=2,
        level="A1",
        theme="food and drink",
        words_per_set=5,
        today=date(2026, 12, 22),
        client=client2,
        sleep_fn=lambda _: None,
    )
    lemmas = [w.lemma for w in res2.words]
    assert lemmas == ["Brot", "Wasser", "Apfel", "Milch", "trinken"]
    # Verify exclusion list was sent in system_instruction
    sys_prompt = client2.models.calls[0]["config"].system_instruction
    assert "der Tisch" in sys_prompt
    assert "gehen" in sys_prompt


def test_failed_generation_never_saves_partial_set(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)

    # Seed Set 1 with 1 word
    seed_words = [_make_word("Haus", "das", plural="Häuser")]
    seed_client = _FakeClient([
        GeneratedWordSet(words=seed_words),
        _audit_pass_through(seed_words),
    ])
    generate_new_set(
        db_path=db_path,
        api_key="fake-key",
        model_id="gemini-3.8-flash",
        set_number=1,
        level="A1",
        theme="home",
        words_per_set=1,
        today=date(2026, 12, 19),
        client=seed_client,
        sleep_fn=lambda _: None,
    )

    # Set 2 keeps returning "Haus" across initial + 3 retries -> must fail & save nothing
    dup_batch = GeneratedWordSet(words=[_make_word("Haus", "das", plural="Häuser")] * 5)
    failing_client = _FakeClient([dup_batch, dup_batch, dup_batch, dup_batch])

    with pytest.raises(GenerationError):
        generate_new_set(
            db_path=db_path,
            api_key="fake-key",
            model_id="gemini-3.8-flash",
            set_number=2,
            level="A1",
            theme="home",
            words_per_set=5,
            today=date(2026, 12, 22),
            client=failing_client,
            sleep_fn=lambda _: None,
        )

    assert len(get_all_sets(db_path)) == 1
    assert len(get_all_words(db_path)) == 1


def test_verify_api_key():
    from core.generator import verify_api_key

    ok_empty, _ = verify_api_key("")
    assert ok_empty is False

    class _GoodModels:
        def list(self):
            return iter([SimpleNamespace(name="models/gemini-3.8-flash")])

    ok, msg = verify_api_key("AIzaSyFakeKey12345678901234567890123", client=SimpleNamespace(models=_GoodModels()))
    assert ok is True
    assert "Connected" in msg

    class _BadModels:
        def list(self):
            raise RuntimeError("403 API_KEY_INVALID")

    ok_bad, msg_bad = verify_api_key("bad-key", client=SimpleNamespace(models=_BadModels()))
    assert ok_bad is False
    assert "didn't match" in msg_bad
