"""Tests for SQLite persistence and CSV / Anki TSV exports."""

import csv
import io
from datetime import date

from core.db import get_all_sets, get_all_words, init_db, save_set_with_words
from core.export import CSV_COLUMNS, export_anki_tsv, export_csv
from core.models import GeneratedWord


def test_csv_and_anki_exports(tmp_path):
    db_path = tmp_path / "export.db"
    init_db(db_path)

    words = [
        GeneratedWord(
            lemma="Kaffee",
            article="der",
            pos="noun",
            plural="Kaffees",
            english="coffee",
            example_de="Ich trinke morgens einen Kaffee.",
            example_en="I drink a coffee in the morning.",
            pronunciation_hint="KAH-feh",
            memory_hook="Cognate with coffee",
            cefr="A1",
            theme="food and drink",
        )
    ]
    save_set_with_words(
        db_path=db_path,
        set_number=1,
        theme="food and drink",
        cefr="A1",
        start_date=date(2026, 12, 19),
        model_used="gemini-3.8-flash",
        words=words,
        status="self_checked",
    )

    all_sets = {s.id: s for s in get_all_sets(db_path)}
    all_words = get_all_words(db_path)

    csv_text = export_csv(all_words, all_sets)
    reader = csv.DictReader(io.StringIO(csv_text))
    assert reader.fieldnames == CSV_COLUMNS
    rows = list(reader)
    assert len(rows) == 1
    assert rows[0]["word"] == "Kaffee"
    assert rows[0]["article"] == "der"
    assert rows[0]["set_number"] == "1"

    anki_text = export_anki_tsv(all_words)
    parts = anki_text.strip().split("\t")
    assert len(parts) == 2
    assert parts[0] == "der Kaffee"
    assert "Kaffees" in parts[1]
    assert "coffee" in parts[1]
