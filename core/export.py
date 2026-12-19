"""CSV and Anki-compatible TSV exporters for Wortschatz."""

from __future__ import annotations

import csv
import io

from core.models import VocabSet, VocabWord


CSV_COLUMNS = [
    "word",
    "article",
    "plural",
    "english",
    "example_de",
    "example_en",
    "memory_hook",
    "level",
    "theme",
    "status",
    "set_number",
]


def export_csv(words: list[VocabWord], sets_by_id: dict[int, VocabSet]) -> str:
    """Export all vocabulary words as UTF-8 CSV with the required columns."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for w in words:
        vocab_set = sets_by_id.get(w.set_id)
        writer.writerow(
            {
                "word": w.lemma,
                "article": w.article or "",
                "plural": w.plural or "",
                "english": w.english,
                "example_de": w.example_de,
                "example_en": w.example_en,
                "memory_hook": w.memory_hook,
                "level": w.cefr,
                "theme": w.theme,
                "status": w.status,
                "set_number": vocab_set.set_number if vocab_set else "",
            }
        )
    return buf.getvalue()


def _sanitize_tsv_field(text: str) -> str:
    return text.replace("\t", " ").replace("\r\n", " ").replace("\n", " ").strip()


def export_anki_tsv(words: list[VocabWord]) -> str:
    """Export vocabulary words as Anki-compatible tab-separated front/back cards."""
    lines: list[str] = []
    for w in words:
        front = f"{w.article} {w.lemma}" if w.article else w.lemma
        plural_part = f"Pl: {w.plural} | " if w.plural and w.plural.strip() not in {"-", "—"} else ""
        back = f"{plural_part}{w.english} | {w.example_de} ({w.example_en})"
        lines.append(f"{_sanitize_tsv_field(front)}\t{_sanitize_tsv_field(back)}")
    return "\n".join(lines) + ("\n" if lines else "")
