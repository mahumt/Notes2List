import csv
import io

import pytest

from notes2cards.edits import EditError, apply_edits
from notes2cards.export import to_anki_txt, to_csv
from notes2cards.models import Extraction, Pair
from notes2cards.storage import Store
from notes2cards.vision import build_prompt, clean, mock_extract


def pairs():
    return [
        Pair(target="en hund", english="a dog", grouping="shape", confidence=0.9),
        Pair(target="springa", english="to run", grouping="order", confidence=0.8),
        Pair(target="vacker", english="", grouping="order", confidence=0.4),
    ]


def test_replace_add_delete_swap():
    out = apply_edits(pairs(), "3: vacker = beautiful\nadd katt = cat\ndel 2\nswap 1")
    assert [(p.target, p.english) for p in out] == [("a dog", "en hund"), ("vacker", "beautiful"), ("katt", "cat")]


def test_edit_keeps_equals_in_translation_side():
    out = apply_edits(pairs(), "1: två = two = 2")
    assert out[0].english == "two = 2"


def test_bad_edits():
    with pytest.raises(EditError):
        apply_edits(pairs(), "9: x = y")
    with pytest.raises(EditError):
        apply_edits(pairs(), "1: no equals sign")
    with pytest.raises(EditError):
        apply_edits(pairs(), "hello")


def test_clean_drops_empty_and_duplicates():
    ex = Extraction(language="sv", shapes_found=False, pairs=pairs() + [
        Pair(target=" en hund ", english="a dog", grouping="order", confidence=1),
        Pair(target="  ", english="x", grouping="order", confidence=1),
    ])
    assert len(clean(ex).pairs) == 3


def test_store_and_exports(tmp_path):
    store = Store(tmp_path / "c.db")
    saved, skipped = store.add(1, "ar", mock_extract("ar").pairs, tags="lesson 1")
    assert len(saved) == 3 and skipped == 0
    _, skipped = store.add(1, "ar", mock_extract("ar").pairs)
    assert skipped == 3
    cards = store.cards(1, "ar")
    assert store.counts(1) == {"ar": 3}

    raw = to_csv(cards)
    assert raw.startswith(b"\xef\xbb\xbf")  # BOM for Excel
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert rows[0] == ["front", "back", "language", "tags", "date"]
    assert rows[1][0] == "كَلْب"

    txt = to_anki_txt(cards, "ar").decode()
    assert "#deck:Arabic" in txt and "كَلْب\tdog\tar lesson_1" in txt
    assert store.clear(1, "ar") == 3


def test_prompt_mentions_colours_and_direction():
    p = build_prompt("ar", "pink", "blue")
    assert "pink" in p and "blue" in p and "right to left" in p and "RECTANGLE" in p
