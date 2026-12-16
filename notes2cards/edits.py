"""Text commands for fixing pairs in the preview before saving.

  3: hus = house      replace pair 3
  add hund = dog      add a pair
  del 3               delete pair 3 (also: del 2,4)
  swap 3              swap target and English in pair 3
"""
from __future__ import annotations

import re

from .models import Pair

HELP = (
    "Fix the list by replying with:\n"
    "• <code>3: hus = house</code>  replace pair 3\n"
    "• <code>add hund = dog</code>  add a pair\n"
    "• <code>del 3</code> or <code>del 2,4</code>  delete pairs\n"
    "• <code>swap 3</code>  swap the two sides of pair 3\n"
    "One command per line is fine."
)


class EditError(ValueError):
    pass


def _split(text: str) -> tuple[str, str]:
    if "=" not in text:
        raise EditError("Use '=' between the word and its translation, e.g. hus = house")
    target, english = (part.strip() for part in text.split("=", 1))
    if not target:
        raise EditError("The word before '=' is empty.")
    return target, english


def _index(raw: str, pairs: list[Pair]) -> int:
    n = int(raw)
    if not 1 <= n <= len(pairs):
        raise EditError(f"There is no pair {n}; the list has {len(pairs)}.")
    return n - 1


def apply_edits(pairs: list[Pair], message: str) -> list[Pair]:
    """Apply one or more edit lines; returns a new list. Raises EditError on a bad line."""
    pairs = [p.model_copy() for p in pairs]
    to_delete: set[int] = set()
    for line in (l.strip() for l in message.splitlines()):
        if not line:
            continue
        low = line.lower()
        if m := re.fullmatch(r"(?:del|delete|remove)\s+([\d,\s]+)", low):
            for raw in re.findall(r"\d+", m.group(1)):
                to_delete.add(_index(raw, pairs))
        elif m := re.fullmatch(r"swap\s+(\d+)", low):
            i = _index(m.group(1), pairs)
            pairs[i].target, pairs[i].english = pairs[i].english, pairs[i].target
            if pairs[i].filled:
                pairs[i].filled = "english" if pairs[i].filled == "target" else "target"
        elif m := re.match(r"add\s+(.+)", line, flags=re.I):
            t, e = _split(m.group(1))
            pairs.append(Pair(target=t, english=e, grouping="order", confidence=1.0, note="Added by you"))
        elif m := re.match(r"(\d+)\s*[:.)]\s*(.+)", line):
            i = _index(m.group(1), pairs)
            t, e = _split(m.group(2))
            pairs[i] = Pair(target=t, english=e, grouping=pairs[i].grouping, confidence=1.0, note="Edited by you")
        else:
            raise EditError(f"I didn't understand: {line}")
    return [p for i, p in enumerate(pairs) if i not in to_delete]
