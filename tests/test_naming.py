"""Automatic names of placed symbols: the letter and the next free number (gui/naming.py)."""

import pytest
from PySide6.QtCore import QPointF
from test_smoke import LIB, app, click, win  # noqa: F401 (fixtures)

from ohmplan.gui.clipboard import clipboard_records, copy_selection, cut_selection, paste_at
from ohmplan.gui.items import SymbolItem
from ohmplan.gui.symbol_panel import SaveSymbolDialog
from ohmplan.io.options import Options
from ohmplan.io.symbol_library import BUILTIN_DIR, SymbolError, SymbolLibrary, check_letter


def symbol(win, name="Resistor", letter="E"):  # noqa: F811
    return win.library.set_letter(win.library.find(LIB, name), letter)


def place(win, definition, x, y=300):  # noqa: F811
    win.view.set_tool("symbol")
    win.view.tool.set_symbol(definition)
    before = set(win.scene.items())
    click(win.view, x, y)
    win.view.set_tool("select")
    (new,) = [i for i in win.scene.items() if isinstance(i, SymbolItem) and i not in before]
    return new


def names(win):  # noqa: F811
    return sorted(i.ref() for i in win.scene.items() if isinstance(i, SymbolItem))


def copy(win, *items):  # noqa: F811
    win.scene.clearSelection()
    for item in items:
        item.setSelected(True)
    copy_selection(win.scene)


def paste(win, x=600, y=600):  # noqa: F811
    return paste_at(win.scene, clipboard_records(), QPointF(x, y))


def test_placed_symbols_are_numbered_by_letter(win):  # noqa: F811
    lamp, motor = symbol(win), symbol(win, "Motor", "M")
    assert [place(win, lamp, x).ref() for x in (200, 400)] == ["E1", "E2"]
    assert place(win, motor, 600).ref() == "M1"
    win.scene.undo_stack.undo()
    assert names(win) == ["E1", "E2"]


def test_the_lowest_free_number_is_used_on_all_pages(win):  # noqa: F811
    lamp = symbol(win)
    first = place(win, lamp, 200)
    place(win, lamp, 400)
    win.project.add_page()
    assert place(win, lamp, 200).ref() == "E3"
    win.project.set_current(0)
    first.set_ref("-E4")  # E1 is free now, and -E4 counts as E4
    assert [place(win, lamp, x).ref() for x in (600, 700)] == ["E1", "E5"]


def test_symbols_without_a_letter_get_no_name(win):  # noqa: F811
    assert place(win, win.library.find(LIB, "Resistor"), 200).ref() == ""


def test_the_option_chooses_the_way_names_are_written(win):  # noqa: F811
    lamp = symbol(win)
    win.set_options(Options(names="minus"))
    assert place(win, lamp, 200).ref() == "-E1"
    win.set_options(Options(names="off"))
    second = place(win, lamp, 400)
    assert second.ref() == ""
    second.set_ref("E7")
    copy(win, second)
    assert paste(win)[0].ref() == "E7"  # off: copies stay as they are


def test_copies_get_the_next_number_and_a_cut_symbol_keeps_its_own(win):  # noqa: F811
    lamp = symbol(win)
    a, b = place(win, lamp, 200), place(win, lamp, 400)
    copy(win, a, b)
    assert sorted(i.ref() for i in paste(win)) == ["E3", "E4"]
    assert sorted(i.ref() for i in paste(win, 600, 700)) == ["E5", "E6"]
    b.set_ref("-Q2")
    copy(win, b)
    assert paste(win)[0].ref() == "-Q1"  # renamed by hand: goes on with that letter
    b.set_ref("Licht Flur")
    copy(win, b)
    assert paste(win)[0].ref() == "Licht Flur"  # not a letter and a number: left alone
    win.scene.clearSelection()
    a.setSelected(True)
    cut_selection(win.scene)
    assert paste(win)[0].ref() == "E1"


def test_contacts_copied_with_their_coil_stay_together(win):  # noqa: F811
    coil = place(win, symbol(win, letter="K"), 200)
    contact = place(win, win.library.find(LIB, "Motor"), 400)
    contact.set_ref("K1")
    copy(win, contact)
    assert paste(win)[0].ref() == "K1"  # one more contact of the same relay
    copy(win, coil, contact)
    assert [i.ref() for i in paste(win)] == ["K2", "K2"]


def test_names_and_letters_are_saved(win, tmp_path):  # noqa: F811
    place(win, symbol(win), 200)
    assert win.save_to(tmp_path / "a.cep")
    win.project.load(tmp_path / "a.cep")
    (item,) = [i for i in win.scene.items() if isinstance(i, SymbolItem)]
    assert (item.ref(), item.definition.letter) == ("E1", "E")
    copy(win, item)
    assert paste(win)[0].ref() == "E2"


def test_the_letter_stays_with_the_library_symbol(win, tmp_path):  # noqa: F811
    library, lamp = win.library, symbol(win)
    lamp = library.rename(lamp, "Lamp")
    library.move(lamp, "Lights")
    library.save(LIB, "Lamp", lamp.items)  # drawn anew
    assert library.find(LIB, "Lamp").letter == "E"
    library.export(library.find(LIB, "Lamp"), tmp_path / "x.json")
    assert library.import_file(LIB, tmp_path / "x.json").letter == "E"
    assert library.set_letter(library.find(LIB, "Lamp"), "").letter == ""


def test_only_real_letters_are_allowed():
    assert check_letter(" uv ") == "UV" and check_letter(None) == ""
    for bad in ("E1", "ABCD", "Ä", 5):
        with pytest.raises(SymbolError):
            check_letter(bad)


def test_changing_the_letter_while_placing(win):  # noqa: F811
    panel = win.symbol_panel
    panel.reload()
    row = panel._rows["resistor"]
    panel.activate(row)
    panel.set_letter(panel.symbol_of(row), "R")
    click(win.view, 300, 300)
    win.view.set_tool("select")
    assert names(win) == ["R1"]
    assert "R" in panel._rows["resistor"].toolTip(0).splitlines()[1]


def test_a_new_symbol_is_saved_with_its_letter(win):  # noqa: F811
    from PySide6.QtTest import QTest

    dialog = SaveSymbolDialog(win, win.library, [LIB], LIB)
    QTest.keyClicks(dialog.letter, "k1")
    assert dialog.letter.text() == "K"  # a capital, and no numbers
    win.scene.addItem(item := SymbolItem(win.library.find(LIB, "Motor")))
    item.setSelected(True)
    assert win.symbol_panel.save_selection("Relay", LIB, letter="K").letter == "K"
    assert win.library.find(LIB, "Relay").letter == "K"


def test_the_built_in_symbols_have_letters():
    found = {s.name: s.letter for s in SymbolLibrary(BUILTIN_DIR).load("Elektrotechnik")}
    assert found["Leuchte, allgemein"] == "E"
    assert found["Drehstrommotor"] == "M"
    assert found["Erde"] == found["Schließer, allgemein"] == ""  # named like its relay
    assert sum(1 for letter in found.values() if letter) > 150
