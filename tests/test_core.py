import csv
import io

import pytest

from notes2cards.edits import EditError, apply_edits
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
        Pair(target="  ", english=" ", grouping="order", confidence=1),
    ])
    assert len(clean(ex).pairs) == 3  # duplicate and fully empty pair dropped


def test_store_and_growing_files(tmp_path):
    from notes2cards.export import append_cards, archive_master, count_cards, ensure_master, master_path
    store, out = Store(tmp_path / "c.db"), tmp_path / "exports"
    saved, skipped = store.add(1, "ar", mock_extract("ar").pairs, tags="lesson 1")
    assert len(saved) == 3 and skipped == 0
    append_cards(out, "ar", saved)
    csv_path, txt_path = master_path(out, "ar", "csv"), master_path(out, "ar", "txt")
    first_csv, first_txt = csv_path.read_bytes(), txt_path.read_bytes()
    assert first_csv.startswith(b"\xef\xbb\xbf") and csv_path.name == "Arabic_cards.csv"

    # duplicates are not saved again, so nothing is appended
    saved2, skipped2 = store.add(1, "ar", mock_extract("ar").pairs)
    assert saved2 == [] and skipped2 == 3
    append_cards(out, "ar", saved2)
    assert csv_path.read_bytes() == first_csv

    # new cards go to the end; earlier lines stay byte-for-byte the same
    more, _ = store.add(1, "ar", [Pair(target="قِطّ", english="cat", grouping="order", confidence=1)])
    append_cards(out, "ar", more)
    assert csv_path.read_bytes().startswith(first_csv) and txt_path.read_bytes().startswith(first_txt)
    assert count_cards(csv_path) == 4 and count_cards(txt_path) == 4
    rows = list(csv.reader(io.StringIO(csv_path.read_text(encoding="utf-8-sig"))))
    assert rows[0] == ["front", "back", "language", "tags", "date"] and rows[-1][:2] == ["قِطّ", "cat"]
    txt = txt_path.read_text(encoding="utf-8")
    assert txt.count("#deck:Arabic") == 1 and "كَلْب\tdog\tar lesson_1" in txt

    # /clear keeps the old files under a new name
    moved = archive_master(out, "ar")
    assert len(moved) == 2 and not csv_path.exists() and all(m.exists() for m in moved)
    assert store.clear(1, "ar") == 4
    ensure_master(out, "ar", [])
    assert count_cards(csv_path) == 0


def test_swap_flips_filled_marker():
    p = [Pair(target="hund", english="dog", grouping="order", confidence=0.8, filled="english")]
    assert apply_edits(p, "swap 1")[0].filled == "target"


def test_clean_keeps_one_sided_pairs():
    ex = Extraction(language="sv", shapes_found=False, pairs=[
        Pair(target="", english="beautiful", grouping="order", confidence=1),
        Pair(target="", english="", grouping="order", confidence=1)])
    assert len(clean(ex).pairs) == 1


def test_prompt_mentions_colours_and_direction():
    p = build_prompt("ar", "pink", "blue")
    assert "pink" in p and "blue" in p and "right to left" in p and "RECTANGLE" in p


def test_choose_model():
    from notes2cards.vision import choose_model
    names = ["gemini-2.5-flash", "gemini-3.6-flash", "gemini-3.8-flash", "gemini-3.8-flash-lite",
             "gemini-3.8-flash-tts", "gemini-flash-latest-preview", "gemini-3.1-pro", "gemini-3-flash-preview"]
    assert choose_model(names, "auto") == "gemini-3.8-flash"
    assert choose_model(names, "gemini-2.5-flash") == "gemini-2.5-flash"
    assert choose_model(names, "gemini-flash-latest") == "gemini-3.8-flash"
    assert choose_model(["gemini-3.1-pro"], "auto") is None


def test_choose_model_skips_failed_and_falls_back_to_lite():
    from notes2cards.vision import choose_model
    names = ["gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-3-flash-preview"]
    assert choose_model(names, "auto") == "gemini-2.5-flash"
    assert choose_model(names, "auto", {"gemini-2.5-flash"}) == "gemini-3.5-flash-lite"
    assert choose_model(names, "gemini-2.5-flash", {"gemini-2.5-flash"}) == "gemini-3.5-flash-lite"
    assert choose_model(names, "auto", {"gemini-2.5-flash", "gemini-3.5-flash-lite"}) == "gemini-3-flash-preview"


def test_delete_master(tmp_path):
    from notes2cards.export import append_cards, archive_master, delete_master
    from notes2cards.storage import Card
    out = tmp_path / "e"
    card = [Card("hund", "dog", "sv", "", "2026-12-16")]
    append_cards(out, "sv", card); archive_master(out, "sv"); append_cards(out, "sv", card)
    append_cards(out, "fr", [Card("chien", "dog", "fr", "", "2026-12-16")])
    assert len(list(out.glob("Swedish_cards*"))) == 4
    assert len(delete_master(out, "sv")) == 4          # current files + backups
    assert list(out.glob("Swedish_cards*")) == []
    assert len(list(out.glob("French_cards*"))) == 2   # other languages untouched
    assert delete_master(out, "sv") == []

