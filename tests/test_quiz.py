"""Tests for local quiz generation and tolerant German answer evaluation."""

from core.models import VocabWord
from core.quiz import build_quiz, evaluate_answer


def test_answer_normalisation_umlauts_and_eszett():
    # Exact match
    r1 = evaluate_answer("der Apfel", ["der Apfel"], "der Apfel")
    assert r1.correct is True
    assert r1.ascii_fallback_used is False

    # Case-insensitive
    r2 = evaluate_answer("DER APFEL", ["der Apfel"], "der Apfel")
    assert r2.correct is True
    assert r2.ascii_fallback_used is False

    # Umlaut ASCII fallback (ä -> ae, ö -> oe, ü -> ue)
    r3 = evaluate_answer("die Aepfel", ["die Äpfel"], "die Äpfel")
    assert r3.correct is True
    assert r3.ascii_fallback_used is True
    assert r3.note is not None

    r4 = evaluate_answer("groesse", ["größe", "Größe"], "Größe")
    assert r4.correct is True
    assert r4.ascii_fallback_used is True

    # ß -> ss fallback
    r5 = evaluate_answer("die Strasse", ["die Straße"], "die Straße")
    assert r5.correct is True
    assert r5.ascii_fallback_used is True

    # French / Spanish accents accepted on English keyboards
    r_fr = evaluate_answer("le cafe", ["le café"], "le café")
    assert r_fr.correct is True
    assert r_fr.ascii_fallback_used is True

    r_es = evaluate_answer("el manana", ["el mañana"], "el mañana")
    assert r_es.correct is True
    assert r_es.ascii_fallback_used is True

    # Wrong answer
    r6 = evaluate_answer("der Tisch", ["der Apfel"], "der Apfel")
    assert r6.correct is False


def test_build_quiz_mixes_question_types():
    words = [
        VocabWord(
            id=i,
            set_id=1,
            lemma=lemma,
            lemma_norm=lemma.casefold(),
            article=art,
            pos="noun" if art else "verb",
            plural=pl,
            english=en,
            example_de=ex_de,
            example_en=ex_en,
            pronunciation_hint="HINT",
            memory_hook="HOOK",
            theme="food",
            cefr="A1",
            status="self_checked",
            created_at="2026-12-19T00:00:00",
        )
        for i, (lemma, art, pl, en, ex_de, ex_en) in enumerate(
            [
                ("Apfel", "der", "Äpfel", "apple", "Ich esse einen Apfel zum Frühstück.", "I eat an apple for breakfast."),
                ("Brot", "das", "Brote", "bread", "Das Brot ist sehr frisch heute.", "The bread is very fresh today."),
                ("Milch", "die", "-", "milk", "Sie trinkt morgens kalte Milch.", "She drinks cold milk in the morning."),
                ("trinken", None, None, "to drink", "Wir trinken zusammen einen Kaffee.", "We drink a coffee together."),
            ],
            start=1,
        )
    ]
    questions = build_quiz(words, due_words=[], target_count=10, seed=42)
    assert len(questions) == 10
    types_present = {q.question_type for q in questions}
    assert {"en_to_de", "de_to_en", "article_choice"}.issubset(types_present)
