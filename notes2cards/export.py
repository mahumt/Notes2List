"""Cards -> one growing file per language (CSV and Anki TXT), only ever appended to.

data/exports/Swedish_cards.csv   front,back,language,tags,date   (UTF-8 with BOM for Excel)
data/exports/Swedish_cards.txt   Anki import file with header lines (Anki 2.1.55+)

New cards are added to the end of both files. Existing lines are never rewritten or removed.
"""
from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

from .config import LANGUAGES
from .storage import Card

FORMATS = ("csv", "txt")


def _flat(text: str) -> str:
    return " ".join(text.replace("\t", " ").split())


def _deck(lang: str) -> str:
    return LANGUAGES.get(lang, lang)


def master_path(export_dir: Path, lang: str, fmt: str) -> Path:
    return export_dir / f"{_deck(lang)}_cards.{fmt}"


def _csv_rows(cards: list[Card]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    for c in cards:
        w.writerow([_flat(c.target), _flat(c.english), c.lang, c.tags, c.created])
    return buf.getvalue()


def _txt_rows(cards: list[Card]) -> str:
    lines = []
    for c in cards:
        tags = " ".join(filter(None, [c.lang, c.tags.replace(" ", "_")]))
        lines.append(f"{_flat(c.target)}\t{_flat(c.english)}\t{tags}\n")
    return "".join(lines)


def _header(lang: str, fmt: str) -> str:
    if fmt == "csv":
        return "﻿front,back,language,tags,date\n"  # BOM so Excel shows Arabic/Cyrillic
    return f"#separator:tab\n#html:false\n#notetype:Basic\n#deck:{_deck(lang)}\n#tags column:3\n"


def append_cards(export_dir: Path, lang: str, cards: list[Card]) -> None:
    """Add cards to the end of both master files, creating them (with header) if they don't exist."""
    export_dir.mkdir(parents=True, exist_ok=True)
    for fmt in FORMATS:
        path = master_path(export_dir, lang, fmt)
        if not path.exists():
            path.write_text(_header(lang, fmt), encoding="utf-8")
        if cards:
            with path.open("a", encoding="utf-8", newline="") as f:
                f.write(_csv_rows(cards) if fmt == "csv" else _txt_rows(cards))


def ensure_master(export_dir: Path, lang: str, cards_in_db: list[Card]) -> None:
    """If a master file is missing (e.g. first run after an update), build it from the saved cards.
    Existing files are left untouched."""
    export_dir.mkdir(parents=True, exist_ok=True)
    for fmt in FORMATS:
        path = master_path(export_dir, lang, fmt)
        if not path.exists():
            path.write_text(_header(lang, fmt) + (_csv_rows(cards_in_db) if fmt == "csv" else _txt_rows(cards_in_db)),
                            encoding="utf-8")


def archive_master(export_dir: Path, lang: str) -> list[Path]:
    """Used by /clear: rename the files instead of deleting them, so nothing is lost."""
    moved = []
    stamp = date.today().isoformat()
    for fmt in FORMATS:
        path = master_path(export_dir, lang, fmt)
        if path.exists():
            n, target = 1, export_dir / f"{_deck(lang)}_cards_cleared_{stamp}.{fmt}"
            while target.exists():
                n += 1
                target = export_dir / f"{_deck(lang)}_cards_cleared_{stamp}_{n}.{fmt}"
            path.rename(target)
            moved.append(target)
    return moved


def delete_master(export_dir: Path, lang: str, include_backups: bool = True) -> list[Path]:
    """Used by /clear -> Delete for good: remove the growing files for a language (and its backups).
    Returns the files removed. Files already downloaded to the phone are not affected."""
    if not export_dir.exists():
        return []
    pattern = f"{_deck(lang)}_cards*" if include_backups else f"{_deck(lang)}_cards.*"
    removed = []
    for path in sorted(export_dir.glob(pattern)):
        if path.suffix in (".csv", ".txt"):
            path.unlink()
            removed.append(path)
    return removed


def count_cards(path: Path) -> int:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if path.suffix == ".csv":
        return max(0, sum(1 for _ in csv.reader(lines)) - 1)
    return sum(1 for l in lines if l and not l.startswith("#"))

