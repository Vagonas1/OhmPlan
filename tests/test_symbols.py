"""Symbol libraries (no Qt): format, validation, libraries, saving, import."""

import json
import shutil
from pathlib import Path

import pytest

from circuit_editor.io.symbol_library import (
    FORMAT,
    VERSION,
    SymbolError,
    SymbolLibrary,
    check_library_name,
    parse_symbol,
    validate_item,
)

TEST_LIBRARY = Path(__file__).resolve().parent / "data" / "library"
LINE = {"type": "line", "p1": [0, 0], "p2": [40, 0]}


@pytest.fixture
def lib(tmp_path):
    shutil.copytree(TEST_LIBRARY, tmp_path / "libs" / "Basic")
    return SymbolLibrary(tmp_path / "libs")


def data(**over):
    d = {"format": FORMAT, "version": VERSION, "name": "Test", "items": [LINE]}
    d.update(over)
    return d


def test_test_library_is_valid(lib):
    assert lib.libraries() == ["Basic"]
    names = {s.name for s in lib.load("Basic")}
    assert {"Resistor", "Capacitor", "Ground", "Diode", "Motor"} <= names
    assert lib.errors == []
    resistor = lib.find("basic", "RESISTOR")  # names are not case sensitive
    assert resistor.library == "Basic" and resistor.path.exists()


def test_no_libraries_at_first(tmp_path):
    empty = SymbolLibrary(tmp_path / "nothing" / "here")
    assert empty.libraries() == [] and empty.load("Anything") == []
    assert not (tmp_path / "nothing").exists()  # nothing is created until needed


def test_create_rename_delete_library(lib):
    assert lib.create_library("  My parts ") == "My parts"
    assert lib.libraries() == ["Basic", "My parts"]
    with pytest.raises(SymbolError):
        lib.create_library("my PARTS")  # already exists (not case sensitive)
    lib.save("My parts", "Lamp", [LINE])
    assert lib.rename_library("my parts", "Lamps") == "Lamps"
    assert lib.libraries() == ["Basic", "Lamps"]
    assert lib.find("Lamps", "Lamp") is not None
    with pytest.raises(SymbolError):
        lib.rename_library("Lamps", "basic")  # taken by another library
    lib.delete_library("Lamps")
    assert lib.libraries() == ["Basic"]
    with pytest.raises(SymbolError):
        lib.delete_library("Lamps")


@pytest.mark.parametrize("bad", ["", "   ", "a/b", "a\\b", "x:y", ".hidden", "q?", "x" * 81])
def test_bad_library_names_are_rejected(bad):
    with pytest.raises(SymbolError):
        check_library_name(bad)


def test_save_load_roundtrip_and_defaults(lib):
    s = lib.save("Basic", "My resistor", [LINE, {"type": "text", "text": "R", "x": 0, "y": -20}])
    assert s.path.exists() and s.path.parent.name == "Basic"
    loaded = lib.find("Basic", "My resistor")
    assert loaded.items[0]["width"] == 2.0 and loaded.items[0]["dash"] == "solid"
    assert loaded.items[1]["size"] == 20.0 and loaded.items[1]["color"] == "#1a1a1a"


def test_save_creates_a_missing_library(lib):
    lib.save("New one", "A", [LINE])
    assert "New one" in lib.libraries() and lib.find("New one", "A") is not None


def test_save_overwrites_same_name_but_keeps_different_ones(lib):
    a = lib.save("K", "A", [LINE])
    lib.save("K", "A", [{**LINE, "p2": [80, 0]}])  # same name: overwritten
    assert len(lib.load("K")) == 1
    assert lib.find("K", "A").items[0]["p2"] == [80.0, 0.0] and a.path == lib.find("K", "A").path
    lib.save("K", "A B", [LINE])
    lib.save("K", "A-B", [LINE])  # same file name, different symbol: must not overwrite
    assert len(lib.load("K")) == 3


def test_same_name_in_two_libraries(lib):
    lib.save("Other", "Resistor", [LINE])
    assert lib.find("Other", "Resistor").items == [validate_item(LINE)]
    assert lib.find("Basic", "Resistor").items != lib.find("Other", "Resistor").items


def test_delete_symbol(lib):
    s = lib.save("K", "To delete", [LINE])
    lib.delete(s)
    assert lib.find("K", "To delete") is None and not s.path.exists()


def test_import_never_overwrites(lib, tmp_path):
    src = tmp_path / "theirs.json"
    src.write_text(json.dumps(data(name="Resistor")), encoding="utf-8")
    first = lib.import_file("Basic", src)
    second = lib.import_file("Basic", src)
    assert first.name == "Resistor (2)" and second.name == "Resistor (3)"
    assert lib.find("Basic", "Resistor").items != first.items  # the original is untouched


def test_old_files_with_a_category_still_load(lib, tmp_path):
    src = tmp_path / "old.json"
    src.write_text(json.dumps(data(name="Old", category="DIN EN 60617/Diode")), encoding="utf-8")
    assert lib.import_file("Basic", src).name == "Old"


def test_export_roundtrip(lib, tmp_path):
    s = lib.save("K", "Export", [LINE])
    dest = tmp_path / "out.json"
    lib.export(s, dest)
    other = SymbolLibrary(tmp_path / "other")
    assert other.import_file("Mine", dest).items == s.items


@pytest.mark.parametrize(
    "bad",
    [
        {"type": "circle"},
        {"type": "line", "p1": [0, 0]},
        {"type": "line", "p1": [0, "a"], "p2": [1, 1]},
        {"type": "line", "p1": [0, 0], "p2": [float("nan"), 1]},
        {**LINE, "width": 0},
        {**LINE, "width": True},
        {**LINE, "dash": "wavy"},
        {**LINE, "color": "red"},
        {"type": "text", "text": "   ", "x": 0, "y": 0},
        {"type": "text", "text": "x" * 1001, "x": 0, "y": 0},
        {"type": "text", "text": "x", "x": 0, "y": 0, "size": -1},
        "not an object",
    ],
)
def test_invalid_items_are_rejected(bad):
    with pytest.raises(SymbolError):
        validate_item(bad)


@pytest.mark.parametrize(
    "bad",
    [
        data(format="other"),
        data(version=999),
        data(version="1"),
        data(name=""),
        data(name="x" * 81),
        data(items=[]),
        data(items="not a list"),
        data(items=[LINE] * 5001),
        [],
    ],
)
def test_invalid_symbols_are_rejected(bad):
    with pytest.raises(SymbolError):
        parse_symbol(bad, "Lib")


def test_broken_files_are_skipped_with_reason(lib, tmp_path):
    folder = tmp_path / "libs" / "K"
    folder.mkdir()
    (folder / "broken.json").write_text("{ not json", encoding="utf-8")
    (folder / "bad.json").write_text(json.dumps(data(items=[])), encoding="utf-8")
    lib.save("K", "Good", [LINE])
    symbols = lib.load("K")
    assert [s.name for s in symbols] == ["Good"]
    assert len(lib.errors) == 2 and any("broken.json" in e for e in lib.errors)


# --- folders inside a library ---
def test_create_rename_delete_folders(lib):
    assert lib.folders("Basic") == []
    assert lib.create_folder("basic", " Resistors ") == "Resistors"
    lib.create_folder("Basic", "Contacts")
    assert lib.folders("Basic") == ["Contacts", "Resistors"]
    with pytest.raises(SymbolError):
        lib.create_folder("Basic", "resistors")  # names are not case sensitive
    with pytest.raises(SymbolError):
        lib.create_folder("Nope", "X")  # no such library
    for bad in ("", "a/b", ".hidden", "x:y"):
        with pytest.raises(SymbolError):
            lib.create_folder("Basic", bad)
    lib.save("Basic", "R1", [LINE], folder="Resistors")
    assert lib.rename_folder("Basic", "resistors", "Resistors (DIN)") == "Resistors (DIN)"
    assert lib.find("Basic", "R1").folder == "Resistors (DIN)"
    with pytest.raises(SymbolError):
        lib.rename_folder("Basic", "Contacts", "RESISTORS (din)")
    lib.delete_folder("Basic", "Resistors (DIN)")  # with the symbols in it
    assert lib.folders("Basic") == ["Contacts"] and lib.find("Basic", "R1") is None


def test_symbols_in_folders_load_with_the_others(lib):
    before = {s.name for s in lib.load("Basic")}
    lib.save("Basic", "Fuse", [LINE], folder="Protection")  # the folder is created
    sym = lib.find("Basic", "Fuse")
    assert sym.folder == "Protection" and sym.path.parent.name == "Protection"
    assert {s.name for s in lib.load("Basic")} == before | {"Fuse"}
    assert lib.find("Basic", "Resistor").folder == ""


def test_names_are_unique_in_the_whole_library(lib):
    lib.save("Basic", "Lamp", [LINE], folder="Lights")
    lib.save("Basic", "Lamp", [LINE, LINE])  # no folder given: it stays where it is
    (lamp,) = [s for s in lib.load("Basic") if s.name == "Lamp"]
    assert lamp.folder == "Lights" and len(lamp.items) == 2
    lib.save("Basic", "lamp", [LINE], folder="Other")  # saved into another folder: it moves
    (lamp,) = [s for s in lib.load("Basic") if s.name.casefold() == "lamp"]
    assert lamp.folder == "Other"
    assert list((lib.root / "Basic" / "Lights").glob("*.json")) == []


def test_move_symbols_between_folders(lib):
    lib.create_folder("Basic", "Passive")
    r = lib.find("Basic", "Resistor")
    lib.move(r, "passive")
    assert lib.find("Basic", "Resistor").folder == "Passive"
    assert not (lib.root / "Basic" / r.path.name).exists() or r.path.parent.name == "Passive"
    lib.move(lib.find("Basic", "Resistor"), "")  # back out of any folder
    moved = lib.find("Basic", "Resistor")
    assert moved.folder == "" and moved.path.parent.name == "Basic"
    assert lib.find("Basic", "Resistor").items == r.items


def test_import_into_a_folder(lib, tmp_path):
    f = tmp_path / "x.json"
    f.write_text(json.dumps(data(name="Relay")), encoding="utf-8")
    assert lib.import_file("Basic", f, "Relays").folder == "Relays"
    assert lib.import_file("Basic", f, "Other").name == "Relay (2)"  # unique in the library


def test_broken_file_in_a_folder_is_reported_with_its_folder(lib):
    lib.create_folder("Basic", "Bad")
    (lib.root / "Basic" / "Bad" / "x.json").write_text("{", encoding="utf-8")
    lib.load("Basic")
    assert lib.errors and lib.errors[0].startswith("Bad/x.json")
