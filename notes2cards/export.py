"""Cards -> CSV or Anki-ready tab-separated TXT."""
from __future__ import annotations

import csv
import io

from .config import LANGUAGES
from .storage import Card


def _flat(text: str) -> str:
    return " ".join(text.replace("\t", " ").split())


def to_csv(cards: list[Card]) -> bytes:
    """UTF-8 with BOM, so Excel shows Arabic and Cyrillic correctly; Anki imports it too."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["front", "back", "language", "tags", "date"])
    for c in cards:
        w.writerow([_flat(c.target), _flat(c.english), c.lang, c.tags, c.created])
    return buf.getvalue().encode("utf-8-sig")


def to_anki_txt(cards: list[Card], lang: str | None = None) -> bytes:
    """Tab-separated with Anki file headers (Anki 2.1.55+), so import needs no setup."""
    deck = LANGUAGES.get(lang, "Vocabulary") if lang else "Vocabulary"
    lines = [
        "#separator:tab",
        "#html:false",
        "#notetype:Basic",
        f"#deck:{deck}",
        "#tags column:3",
    ]
    for c in cards:
        tags = " ".join(filter(None, [c.lang, c.tags.replace(" ", "_")]))
        lines.append(f"{_flat(c.target)}\t{_flat(c.english)}\t{tags}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def render(cards: list[Card], fmt: str, lang: str | None) -> tuple[bytes, str]:
    """Returns (file bytes, file extension)."""
    if fmt == "txt":
        return to_anki_txt(cards, lang), "txt"
    return to_csv(cards), "csv"
