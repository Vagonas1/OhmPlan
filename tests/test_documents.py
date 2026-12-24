"""PDF and pictures, the examples, contact numbers, where contacts are, and the parts list."""

import json
import os
import shutil
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QFont, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from ohmplan.gui import clipboard, main_window
from ohmplan.gui.commands import AddItemsCommand
from ohmplan.gui.connect import terminal_ends
from ohmplan.gui.items import DotItem, SymbolField, SymbolGeom, SymbolItem, WireItem
from ohmplan.gui.links import short, zone
from ohmplan.gui.main_window import EXAMPLE_DIR, EXAMPLES, MainWindow
from ohmplan.gui.naming import free_numbers
from ohmplan.gui.parts_list import parts_list, save_csv, table_text
from ohmplan.gui.printing import picture, save_pdf, save_picture
from ohmplan.gui.serialize import drawing_items
from ohmplan.gui.title_block import FRAME
from ohmplan.io.project_file import ProjectError, validate_record
from ohmplan.io.symbol_library import BUILTIN_DIR, SymbolError, parse_symbol

SYMBOLS = {}
for file in sorted(BUILTIN_DIR.rglob("*.json")):
    data = json.loads(file.read_text(encoding="utf-8"))
    if "items" in data:
        SYMBOLS[data["name"]] = parse_symbol(data, "Elektrotechnik")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app, tmp_path):
    shutil.copytree(Path(__file__).parent / "data" / "library", tmp_path / "lib" / "Basic")
    w = MainWindow(library_dir=tmp_path / "lib")
    w.ask_to_save = False
    w.show()
    app.processEvents()
    yield w
    w.close()


def put(win, name, x, y, ref="", page=None, angle=0.0, values=()):
    scene = win.scene if page is None else win.project.pages[page].scene
    item = SymbolItem(SYMBOLS[name], SymbolGeom(x, y, angle, 1.0), ref)
    if values:
        fields = tuple(SymbolField("", v) for v in values)
        item.set_texts(replace(item.texts(), fields=fields))
    scene.undo_stack.push(AddItemsCommand(scene, [item], "Add symbol"))
    return item


def select(win, item):
    win.scene.clearSelection()
    item.setSelected(True)
    QApplication.processEvents()
    return win.side_panel.symbol


# --- PDF and pictures ---
def test_every_page_goes_into_the_pdf(win, tmp_path):
    put(win, "Schützspule", 200, 200, "K1")
    win.project.add_page()
    path = tmp_path / "plan.pdf"
    save_pdf(path, [p.scene for p in win.project.pages], "Plan")
    data = path.read_bytes()
    assert data.startswith(b"%PDF") and data.count(b"/Type /Page\n") == 2
    assert [f.name for f in tmp_path.iterdir() if f.is_file()] == ["plan.pdf"]  # nothing left over


def test_a_picture_shows_the_page_without_selection(win, tmp_path):
    wire = WireItem(QPointF(400, 200), QPointF(400, 400))
    win.scene.undo_stack.push(AddItemsCommand(win.scene, [wire], "Add line"))
    plain = picture(win.scene, 100)
    wire.setSelected(True)
    assert picture(win.scene, 100) == plain and wire.isSelected()
    for name in ("plan.png", "plan.jpg"):
        save_picture(tmp_path / name, win.scene)
        image = QImage(str(tmp_path / name))
        assert (image.width(), image.height()) == (3508, 2480)  # A4 with 300 dpi
        k = 3508 / 1188
        assert image.pixelColor(round(400 * k), round(300 * k)).lightness() < 90
        assert image.pixelColor(round(420 * k), round(300 * k)).lightness() > 240


def test_a_failed_save_leaves_the_old_file(win, tmp_path, monkeypatch):
    path = tmp_path / "plan.png"
    path.write_text("old")
    monkeypatch.setattr(QImage, "save", lambda *_a, **_k: False)
    with pytest.raises(OSError):
        save_picture(path, win.scene)
    assert path.read_text() == "old" and len(list(tmp_path.glob("*.png"))) == 1
    with pytest.raises(OSError):
        save_pdf(tmp_path / "missing" / "plan.pdf", [win.scene])


def test_the_menu_asks_where_to_save(win, tmp_path, monkeypatch):
    asked = []

    def ask(_parent, _title, start, _kinds):
        asked.append(Path(start).name)
        return str(tmp_path / "drawing"), ""  # no ending typed

    monkeypatch.setattr(QFileDialog, "getSaveFileName", ask)
    assert win.pdf_dialog() and (tmp_path / "drawing.pdf").exists()
    win.project.add_page("Motor 1/2")
    assert win.picture_dialog() and (tmp_path / "drawing.png").exists()
    assert asked[0].endswith(".pdf") and asked[1].endswith("Motor 1-2.png")
    # the ending was added after the dialog: it did not ask about a file that exists
    monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.No)
    before = (tmp_path / "drawing.pdf").read_bytes()
    assert not win.pdf_dialog() and (tmp_path / "drawing.pdf").read_bytes() == before
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: warned.append(a[2]))
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *_a: (str(tmp_path / "no/a.pdf"), "")
    )
    assert not win.pdf_dialog() and warned


# --- examples ---
def test_old_drawings_look_as_before(win, tmp_path):
    data = json.loads((EXAMPLE_DIR / "schuetzschaltung.cep").read_text(encoding="utf-8"))
    for record in data["pages"][0]["items"]:
        for key in ("terminals", "terminals_at"):  # did not exist before
            record.pop(key, None)
    path = tmp_path / "old.cep"
    path.write_text(json.dumps(data), encoding="utf-8")
    win.project.load(path)
    assert len(win.scene.symbols()) == 14
    assert all(not s.links() and not s.texts().terminals for s in win.scene.symbols())


def test_the_contactor_example_shows_its_contacts(win):
    assert win.open_example("schuetzschaltung.cep")
    links = [s.links() for s in win.scene.symbols() if s.links()]
    assert links == [("1-6 → B3", "13/14 → F5")]
    parts, left_out = parts_list([win.scene])
    assert left_out == 0
    assert [(p.count, p.refs) for p in parts if p.count > 1] == [(3, ["-E1"]), (3, ["-F1"])]


def test_the_examples_open_as_new_projects(win, tmp_path):
    for name, file in EXAMPLES:
        before = (EXAMPLE_DIR / file).read_bytes()
        assert name and win.open_example(file)
        assert win.scene.symbols() and win.project.path is None and not win.project.is_modified()
        put(win, "Schützspule", 900, 600, "K9")
        assert win.project.is_modified()
        assert (EXAMPLE_DIR / file).read_bytes() == before


# --- contact numbers ---
@pytest.mark.parametrize("name", list(SYMBOLS))
def test_no_symbol_loses_a_part(app, name):
    symbol = SYMBOLS[name]
    for angle in (0, 90):
        item = SymbolItem(symbol, SymbolGeom(0, 0, angle, 1.0), "X1")
        assert len(item.parts()) == len(symbol.items)
        assert len(terminal_ends(item)) >= len(item.texts().terminals)


@pytest.fixture(params=("", "DejaVu Sans", "Verdana"))
def font(app, request):
    """Fonts are not equally wide everywhere (a missing one is replaced by a similar one)."""
    before = app.font()
    if request.param:
        app.setFont(QFont(request.param))
    yield request.param
    app.setFont(before)


@pytest.mark.parametrize("size", (0.5, 1.0, 1.5, 2.0, 3.0, 5.0))
def test_the_numbers_do_not_cover_the_symbol(font, size):
    numbered = [s for s in SYMBOLS.values() if s.contact or s.terminals]
    assert len(numbered) > 25
    for symbol in numbered:
        for angle in (0, 90, 180, 270):
            item = SymbolItem(symbol, SymbolGeom(0, 0, angle, 1.0))
            item.set_texts(replace(item.texts(), size=size))
            spots = [item.text_bounds(f"t{n + 1}") for n in range(len(item.texts().terminals))]
            for n, spot in enumerate(spots):
                digits = spot.adjusted(0, spot.height() * 0.2, 0, -spot.height() * 0.2)
                assert not any(p.intersects(digits) for p in item._ink_lines()), symbol.name
                assert not any(digits.intersects(other) for other in spots[:n]), symbol.name
                end = item.mapToScene(terminal_ends(item)[n])
                assert (spot.center() - end).manhattanLength() < 25 * max(size, 1), symbol.name


def test_big_numbers_stay_in_a_row(app):
    item = SymbolItem(SYMBOLS["Dreipoliger Motorschutzschalter mit Unterspannungsauslöser"])
    item.set_texts(replace(item.texts(), size=2.0))
    for row in (("t1", "t2", "t3"), ("t4", "t5", "t6")):
        spots = [item.text_bounds(key) for key in row]
        assert len({round(r.center().y(), 2) for r in spots}) == 1
        assert [round(b.right() - a.right()) for a, b in pairwise(spots)] == [40, 40]


def test_three_poles_are_10_mm_apart_and_on_the_grid(app):
    found = 0
    for name, symbol in SYMBOLS.items():
        if "dreipolig" not in name.lower() and "drehstrom" not in name.lower():
            continue
        ends = terminal_ends(SymbolItem(symbol))
        if len(ends) < 3:  # drawn with one line, or a socket
            continue
        assert [round(p.x(), 2) for p in ends] == [-40, 0, 40] * (len(ends) // 3), name
        found += 1
    assert found == 9


def test_dots_stay_when_a_symbol_is_built(app):
    item = SymbolItem(SYMBOLS["Dreipoliger Motorschutzschalter mit Unterspannungsauslöser"])
    for part in item.parts():
        part.shape()
    assert sum(isinstance(p, DotItem) for p in item.parts()) == 2


def test_free_numbers():
    assert free_numbers(("13", "14"), []) == ("13", "14")
    assert free_numbers(("13", "14"), [("13", "14")]) == ("23", "24")
    assert free_numbers(("11", "12"), [("13", "14"), ("23", "24")]) == ("31", "32")
    assert free_numbers(("95", "96"), [("95", "96")]) == ("95", "96")
    assert free_numbers(("1", "2"), [("1", "2")]) == ("3", "4")
    assert free_numbers(("13", "14"), [("A1", "A2")]) == ("13", "14")


def test_contacts_of_one_relay_get_different_numbers(win):
    put(win, "Schützspule", 200, 200, "K1")
    first = put(win, "Schließer, allgemein", 300, 200)
    second = put(win, "Öffner, allgemein", 400, 200)
    for item in (first, second):
        props = select(win, item)
        props.name.setText("K1")
        props.name.editingFinished.emit()
    assert first.texts().terminals == ("13", "14")
    assert second.texts().terminals == ("21", "22")
    win.scene.undo_stack.undo()  # one step: the name and the numbers
    assert second.ref() == "" and second.texts().terminals == ("11", "12")


def test_numbers_are_typed_in_the_panel(win):
    contactor = put(win, "Schütz, dreipolig", 200, 200, "Q1")
    props = select(win, contactor)
    assert [e.text() for e in props.numbers] == ["1", "3", "5", "2", "4", "6"]
    props.numbers[0].setText("L1")
    props.numbers[0].editingFinished.emit()
    assert contactor.texts().terminals == ("L1", "3", "5", "2", "4", "6")
    fuse = put(win, "Leitungsschutzschalter (LS)", 400, 200, "F1")
    props = select(win, fuse)
    assert [e.text() for e in props.numbers] == ["", ""]  # none of its own
    props.name.setText("F2")
    props.name.editingFinished.emit()
    assert fuse.texts().terminals == ()


def test_copied_contacts_get_free_numbers(win):
    put(win, "Schützspule", 200, 200, "K1")
    contact = put(win, "Schließer, allgemein", 300, 200, "K1")
    select(win, contact)
    win.copy()
    (new,) = clipboard.paste_at(win.scene, clipboard.clipboard_records(), QPointF(500, 200))
    assert new.ref() == "K1" and new.texts().terminals == ("23", "24")


def test_new_symbols_without_numbers(win):
    win.set_options(replace(win.project.options, terminals=False))
    tool = win.view.tools["symbol"]
    tool.symbol = SYMBOLS["Schützspule"]
    from ohmplan.gui.naming import new_symbol

    assert new_symbol(win.scene, tool.symbol, SymbolGeom(0, 0, 0, 1)).texts().terminals == ()


def test_many_numbers_in_a_project_file():
    d = {"type": "symbol", "name": "A", "library": "B", "x": 0, "y": 0}
    d["items"] = [{"type": "dot", "c": [0, 0]}]
    six = ["1", "3", "5", "2", "4", "6"]
    assert validate_record({**d, "terminals": six})["terminals"] == six
    for bad in (["x" * 11], ["1"] * 13, "13", [1, 2]):
        with pytest.raises((SymbolError, ProjectError)):
            validate_record({**d, "terminals": bad})


# --- where the contacts are ---
def test_zones():
    assert zone(FRAME.topLeft()) == "A1" and zone(FRAME.bottomRight()) == "H8"
    assert zone(QPointF(-500, -500)) == "A1" and zone(FRAME.center() + QPointF(1, 1)) == "E5"
    assert short(("13", "14")) == "13/14" and short(("1", "3", "5", "2", "4", "6")) == "1-6"
    assert short(("U1", "V1", "W1", "W2")) == "U1/V1/W1/W2" and short(()) == ""


def test_a_coil_shows_where_its_contacts_are(win, tmp_path):
    coil = put(win, "Schützspule", 200, 200, "K1")
    assert coil.links() == ()
    contact = put(win, "Schließer, allgemein", 600, 400, "-K1")  # the same name
    here = zone(contact.scene_bounds().center())
    old = put(win, "Öffner, allgemein", 700, 400, "K1")
    old.set_texts(replace(old.texts(), terminals=()))  # as in a drawing from before 0.5
    win.project.update_links()
    assert coil.links() == (f"13/14 → {here}",) and contact.links() == ()
    win.project.add_page()
    put(win, "Schütz, dreipolig", 300, 300, "K1", page=1)
    assert coil.links()[1].startswith("1-6 → 2 / ")
    win.project.move_page(1, 0)
    assert coil.links()[0].startswith("1-6 → 1 / ")
    assert win.save_to(tmp_path / "links.cep")
    assert "→" not in (tmp_path / "links.cep").read_text(encoding="utf-8")
    win.project.load(tmp_path / "links.cep")
    (again,) = [s for p in win.project.pages for s in p.scene.symbols() if s.links()]
    assert len(again.links()) == 2
    # text under the name, not over it; it cannot be dragged
    name, line = again.ref_bounds(), again.text_bounds(("link", 0))
    assert line.top() >= name.bottom() - 1 and abs(line.left() - name.left()) < 1
    assert again.text_at(line.center()) is None
    win.set_options(replace(win.project.options, links=False))
    assert again.links() == ()
    win.set_options(replace(win.project.options, links=True))
    win.project.remove_page(0)
    assert len(again.links()) == 1


# --- parts list ---
def test_parts_are_counted(win, tmp_path):
    ls = "Leitungsschutzschalter (LS)"
    for n in (1, 2, 10):
        put(win, ls, 100 * n, 100, f"-F{n}", values=("B", "16 A"))
    put(win, ls, 300, 100, "-F3", values=("B", "10 A"))
    put(win, "Schützspule", 200, 300, "K1")
    put(win, "Schütz, dreipolig", 300, 300, "K1")
    win.project.add_page()
    put(win, "Schließer, allgemein", 300, 300, "K1")
    put(win, "Taster, Öffner", 500, 300, "S1")
    put(win, "Erde", 700, 300)
    parts, left_out = parts_list([p.scene for p in win.project.pages])
    assert [(p.count, p.name, p.values, p.refs) for p in parts] == [
        (3, ls, "B, 16 A", ["-F1", "-F2", "-F10"]),
        (1, ls, "B, 10 A", ["-F3"]),
        (1, "Schützspule", "", ["K1"]),  # with its contacts one part
        (1, "Taster, Öffner", "", ["S1"]),
    ]
    assert left_out == 1
    assert "F1, F2, F10" in table_text(parts, "\t") and "-F" not in table_text(parts, "\t")
    save_csv(tmp_path / "parts.csv", parts)
    text = (tmp_path / "parts.csv").read_bytes()
    assert text.startswith(b"\xef\xbb\xbf") and text.count(b"\r\n") == 5


def test_pieces_of_one_device_are_one_part(win):
    for n in range(3):
        put(win, "Motorschutzrelais, thermischer Auslöser", 100 + 40 * n, 100, "F2")
        put(win, "Sicherung, allgemein (Schmelzsicherung)", 100 + 40 * n, 300, "F1")
    put(win, "Motorschutzrelais, Öffner (95/96)", 500, 50, "F2")
    put(win, "Taster, Öffner", 500, 300, "S2")
    put(win, "Druckschalter", 600, 300, "S2")
    parts, _left_out = parts_list([win.scene])
    assert [(p.count, p.name, p.refs) for p in parts] == [
        (3, "Sicherung, allgemein (Schmelzsicherung)", ["F1"]),
        (1, "Motorschutzrelais, thermischer Auslöser", ["F2"]),
        (1, "Taster, Öffner", ["S2"]),
    ]


def test_the_parts_dialog(win, tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(main_window.PartsDialog, "exec", lambda self: shown.append(self))
    win.parts_dialog()
    assert not shown[0].copy_btn.isEnabled()
    put(win, "Drehstrommotor", 300, 300, "M1", values=("4 kW",))
    win.parts_dialog()
    table = shown[1].table
    assert [table.item(0, c).text() for c in range(4)] == ["1", "Drehstrommotor", "4 kW", "M1"]
    shown[1].copy()
    assert "4 kW\tM1" in QApplication.clipboard().text()
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *_a: (str(tmp_path / "list.csv"), "")
    )
    shown[1].save_btn.click()
    assert "Drehstrommotor" in (tmp_path / "list.csv").read_text(encoding="utf-8-sig")


# --- bugs found by trying things at random ---
def test_undo_of_delete_brings_it_back_to_its_place(win):
    def names():
        return [i.definition.name for i in drawing_items(win.scene)]

    for n, name in enumerate(("Schützspule", "Drehstrommotor", "Taster, Öffner", "Druckschalter")):
        put(win, name, 200 + 5 * n, 300)
    before = names()
    items = drawing_items(win.scene)
    for chosen in ([0], [1], [3], [0, 1], [1, 2], [0, 3], [0, 1, 2, 3]):
        win.scene.clearSelection()
        for n in chosen:
            items[n].setSelected(True)
        win.scene.delete_selected()
        assert len(names()) == 4 - len(chosen)
        win.scene.undo_stack.undo()
        assert names() == before
    win.scene.clearSelection()
    items[1].setSelected(True)
    win.symbol_panel.explode_selected()
    win.scene.undo_stack.undo()
    assert names() == before


def test_a_name_being_typed_is_saved(win, tmp_path):
    coil = put(win, "Schützspule", 200, 300, "K1")
    win.project.mark_saved()
    props = select(win, coil)
    win.activateWindow()
    props.name.setFocus()
    props.name.selectAll()
    QTest.keyClicks(props.name, "K8")  # no Enter
    assert coil.ref() == "K1"
    win.save_to(tmp_path / "typed.cep")
    assert coil.ref() == "K8" and '"K8"' in (tmp_path / "typed.cep").read_text(encoding="utf-8")
    assert not win.project.is_modified()
    QTest.keyClicks(props.name, "8")
    asked = []
    win.ask_to_save = True
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(QMessageBox, "question", lambda *_a: asked.append(1) or QMessageBox.Cancel)
        assert not win.maybe_save()  # closing the window asks: it is a change
    win.ask_to_save = False
    assert asked and coil.ref() == "K88"


def test_the_panel_follows_undo_while_a_field_has_the_cursor(win):
    coil = put(win, "Schützspule", 200, 300, "K1")
    props = select(win, coil)
    win.activateWindow()
    props.name.setFocus()
    props.name.selectAll()
    QTest.keyClicks(props.name, " K7 ")
    QTest.keyClick(props.name, Qt.Key_Return)
    assert coil.ref() == "K7" and props.name.text() == "K7"
    win.scene.undo_stack.undo()
    assert coil.ref() == "K1" and props.name.text() == "K1"
    QTest.keyClicks(props.name, "5")  # still typing: a change elsewhere does not disturb it
    props.refresh()
    assert props.name.text() == "K15"
    other = put(win, "Schützspule", 500, 300, "K3")
    select(win, other)
    assert props.name.text() == "K3" and other.ref() == "K3"


def test_leaving_the_panel_changes_nothing(win):
    three_ends = replace(SYMBOLS["Wechsler"], terminals=[], contact="NO")  # only 13 and 14
    item = SymbolItem(three_ends, SymbolGeom(300, 300, 0, 1.0), "K1")
    win.scene.undo_stack.push(AddItemsCommand(win.scene, [item], "Add symbol"))
    props = select(win, item)
    before = win.scene.undo_stack.count()
    props.name.editingFinished.emit()
    assert win.scene.undo_stack.count() == before and item.texts().terminals == ("13", "14")


def test_with_two_coils_of_one_name_the_first_shows_the_contacts(win):
    for _ in range(5):
        win.project.reset()
        second = put(win, "Schützspule", 500, 300, "K1")
        first = put(win, "Schützspule", 200, 300, "K1")
        put(win, "Schließer, allgemein", 300, 500, "K1")
        assert first.links() and not second.links()


def test_moving_keeps_the_texts_in_place(win):
    item = put(win, "Schütz, dreipolig", 200, 300, "Q1", angle=90)
    offsets = [item.text_bounds(k).center() - item.scenePos() for k in ("ref", "t1", "t6")]
    item.set_geometry(replace(item.geometry(), x=417, y=333))
    for key, offset in zip(("ref", "t1", "t6"), offsets):
        moved = item.text_bounds(key).center() - item.scenePos()
        assert (moved - offset).manhattanLength() < 0.01


@pytest.mark.parametrize("text", ("[" * 100000, "1" * 5000, '{"pages": 1' + "0" * 400 + "}", "ä"))
def test_damaged_files_get_a_message(win, tmp_path, text):
    path = tmp_path / "bad.cep"
    path.write_bytes(text.encode("latin-1"))
    with pytest.raises(ProjectError):
        win.project.load(path)


def test_a_gigantic_number_gets_a_message():
    dot = {"type": "dot", "c": [0, 10**400]}
    with pytest.raises(SymbolError):
        validate_record(dot)


def test_main_contacts_count_in_pairs(win):
    names = ("Schütz, Schließer", "Schütz, Schließer", "Schütz, Öffner")
    poles = [put(win, name, 200 + 40 * n, 300) for n, name in enumerate(names)]
    assert {p.texts().terminals for p in poles} == {("1", "2")}  # not named yet
    for pole in poles:
        props = select(win, pole)
        props.name.setText("K1")
        props._apply()
    assert [p.texts().terminals for p in poles] == [("1", "2"), ("3", "4"), ("5", "6")]
    helper = put(win, "Schließer, allgemein", 500, 300)
    props = select(win, helper)
    props.name.setText("K1")
    props._apply()
    assert helper.texts().terminals == ("13", "14")
    fourth = free_numbers(("1", "2"), [("1", "3", "5", "2", "4", "6")])  # beside a three-pole one
    assert fourth == ("7", "8")
