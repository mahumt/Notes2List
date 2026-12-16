"""SQLite store of saved cards, one table, per Telegram chat."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .models import Pair


@dataclass
class Card:
    target: str
    english: str
    lang: str
    tags: str
    created: str


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self._conn()) as c, c:
            c.execute(
                """CREATE TABLE IF NOT EXISTS cards (
                    id INTEGER PRIMARY KEY,
                    chat_id INTEGER NOT NULL,
                    lang TEXT NOT NULL,
                    target TEXT NOT NULL,
                    english TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '',
                    created TEXT NOT NULL,
                    UNIQUE(chat_id, lang, target, english)
                )"""
            )

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def add(self, chat_id: int, lang: str, pairs: list[Pair], tags: str = "") -> tuple[list[Card], int]:
        """Save pairs; returns (cards saved now, number skipped as duplicates)."""
        today = date.today().isoformat()
        saved, skipped = [], 0
        with closing(self._conn()) as c, c:
            for p in pairs:
                cur = c.execute(
                    "INSERT OR IGNORE INTO cards (chat_id, lang, target, english, tags, created) VALUES (?,?,?,?,?,?)",
                    (chat_id, lang, p.target, p.english, tags, today),
                )
                if cur.rowcount:
                    saved.append(Card(p.target, p.english, lang, tags, today))
                else:
                    skipped += 1
        return saved, skipped

    def cards(self, chat_id: int, lang: str | None = None) -> list[Card]:
        sql = "SELECT target, english, lang, tags, created FROM cards WHERE chat_id=?"
        args: list = [chat_id]
        if lang:
            sql += " AND lang=?"
            args.append(lang)
        with closing(self._conn()) as c:
            return [Card(*row) for row in c.execute(sql + " ORDER BY id", args)]

    def counts(self, chat_id: int) -> dict[str, int]:
        with closing(self._conn()) as c:
            return dict(c.execute("SELECT lang, COUNT(*) FROM cards WHERE chat_id=? GROUP BY lang", (chat_id,)))

    def clear(self, chat_id: int, lang: str) -> int:
        with closing(self._conn()) as c, c:
            return c.execute("DELETE FROM cards WHERE chat_id=? AND lang=?", (chat_id, lang)).rowcount
