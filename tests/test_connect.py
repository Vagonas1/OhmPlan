"""Ends of symbols and wires snap to each other (gui/connect.py)."""

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from test_smoke import add_wire, app, hover, settle, win  # noqa: F401 (fixtures)

from ohmplan.gui.connect import ends_of
from ohmplan.gui.items import DotItem, SymbolGeom, SymbolItem
from ohmplan.io.options import Options
from ohmplan.io.symbol_library import BUILTIN_DIR, SymbolLibrary


@pytest.fixture(scope="module")
def library():
    return {s.name: s for s in SymbolLibrary(BUILTIN_DIR).load("Elektrotechnik")}


def put(win, symbol, x, y, scale=1.0, angle=0.0, mirror=False):  # noqa: F811
    item = SymbolItem(symbol, SymbolGeom(x, y, angle, scale, mirror))
    win.scene.addItem(item)
    return item


def near(p, x, y):
    return abs(p.x() - x) < 0.01 and abs(p.y() - y) < 0.01


def top(item):
    return min(ends_of(item), key=lambda p: p.y())


def bottom(item):
    return max(ends_of(item), key=lambda p: p.y())


def drag(win, start, end, mods=Qt.NoModifier, release=True):  # noqa: F811
    """Drags with the mouse from one scene point to another."""
    view = win.view
    a, b = view.mapFromScene(start), view.mapFromScene(end)
    QTest.mousePress(view.viewport(), Qt.LeftButton, mods, a)
    QTest.mouseMove(view.viewport(), (a + b) / 2)
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    spot = QPointF(b)
    glob = QPointF(view.viewport().mapToGlobal(b))
    event = QMouseEvent(QEvent.MouseMove, spot, glob, Qt.NoButton, Qt.LeftButton, mods)
    QApplication.sendEvent(view.viewport(), event)
    if release:
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, mods, b)


@pytest.mark.parametrize(
    "name, count",
    [
        ("Schließer, allgemein", 2),
        ("Öffner, allgemein", 2),
        ("Wechsler", 3),
        ("Leistungsschalter, dreipolig", 6),
        ("Drehstrommotor", 3),
        ("Widerstand, allgemein", 2),
        ("Halbleiterdiode, allgemein", 2),
        ("Diode, lichtempfindlich", 2),
        ("Kondensator, allgemein", 2),
        ("Primärzelle, Akkumulator", 2),
        ("NPN-Transistor", 3),
        ("Erde", 1),
        ("Schließer schließt bei Betätigung verzögert", 2),
        ("Leuchte, allgemein", 4),  # no leads: each side of its circle
        ("Rauchmelder", 4),
        ("Dreipolige Motorschutzsicherung", 6),  # leads drawn with two lines over each other
        ("Dreipoliger Motorschutzschalter mit", 6),  # branches with dots on its leads
        ("Dreifach-Schutzkontaktsteckdose", 1),  # a small stroke through the lead
        ("Zweirichtungs-Thyristordiode, Triac", 3),
        ("MOSFET, N-Kanal", 3),
        ("Kondensator, veränderbar", 2),
        ("Kondensator, gepolt", 2),  # not the plus sign
        ("Heißleiter", 2),
        ("Öffner, öffnet verzögert", 2),
        ("PEN-Leiter", 2),
        ("Optokoppler", 4),
        ("Infrarotstrahler", 2),
        ("Jalousieschalter", 4),  # its circle, not the arrows
        ("Sensorschalter", 4),
        ("Geschirrspülmaschine", 4),
        ("Leitung nach oben führend", 1),
    ],
)
def test_the_ends_of_symbols_are_found(app, library, name, count):  # noqa: F811
    symbol = next(s for n, s in library.items() if n.startswith(name))
    item = SymbolItem(symbol)
    ends = ends_of(item)
    assert len(ends) == count
    r = item.scene_bounds().adjusted(-1, -1, 1, 1)
    assert all(r.contains(p) for p in ends)


def test_every_symbol_can_be_connected(app, library):  # noqa: F811
    assert [name for name, s in library.items() if not ends_of(SymbolItem(s))] == []


def test_ends_follow_scale_turn_and_mirror(win, library):  # noqa: F811
    item = put(win, library["Schließer, allgemein"], 400, 400)
    plain = [p - QPointF(400, 400) for p in ends_of(item)]
    item.set_geometry(SymbolGeom(400, 400, 90, 0.7, True))
    for p, q in zip(plain, ends_of(item)):
        x, y = -p.x() * 0.7, p.y() * 0.7  # mirrored and scaled, then turned by 90°
        assert near(q, 400 - y, 400 + x)


def test_a_scaled_symbol_moved_near_another_is_joined_to_it(win, library):  # noqa: F811
    fixed = put(win, library["Schließer, allgemein"], 403.3, 300.7, 0.83)
    moved = put(win, library["Widerstand, allgemein"], 600, 500, 1.27)
    settle()
    shift = bottom(fixed) - top(moved)
    grab = moved.scene_bounds().center()
    drag(win, grab, grab + shift + QPointF(4, 3), release=False)
    assert win.scene.guides._rings is not None  # green rings show it
    drag_end = win.view.mapFromScene(grab + shift + QPointF(4, 3))
    QTest.mouseRelease(win.view.viewport(), Qt.LeftButton, Qt.NoModifier, drag_end)
    at = bottom(fixed)
    assert near(top(moved), at.x(), at.y())
    assert win.scene.guides._rings is None
    win.scene.undo_stack.undo()
    assert moved.geometry().x == 600


def test_shift_and_the_option_turn_joining_off(win, library):  # noqa: F811
    fixed = put(win, library["Schließer, allgemein"], 403.3, 300.7, 0.83)
    moved = put(win, library["Widerstand, allgemein"], 600, 500, 1.27)
    settle()
    shift = bottom(fixed) - top(moved)
    grab = moved.scene_bounds().center()
    at = bottom(fixed)
    drag(win, grab, grab + shift + QPointF(4, 3), Qt.ShiftModifier)
    assert not near(top(moved), at.x(), at.y())
    win.scene.undo_stack.undo()
    win.set_options(Options(connect=False, guides=False))
    drag(win, grab, grab + shift + QPointF(4, 3))
    assert not near(top(moved), at.x(), at.y())


def test_joining_works_without_the_spacing_guides(win, library):  # noqa: F811
    win.set_options(Options(guides=False))
    add_wire(win, 200, 303.3, 600, 303.3)
    moved = put(win, library["Widerstand, allgemein"], 700, 500, 0.9)
    settle()
    grab, shift = moved.scene_bounds().center(), QPointF(400, 303.3) - top(moved)
    drag(win, grab, grab + shift + QPointF(0, 4))
    assert abs(top(moved).y() - 303.3) < 0.01  # exactly on the wire


def test_a_symbol_being_placed_snaps_onto_a_wire(win, library):  # noqa: F811
    add_wire(win, 200, 303.3, 600, 303.3)
    win.view.set_tool("symbol")
    tool = win.view.tool
    tool.set_symbol(library["Widerstand, allgemein"])
    up = top(SymbolItem(library["Widerstand, allgemein"]))
    hover(win.view, 400 - up.x(), 303.3 - up.y() + 4)
    assert abs(top(tool._ghost).y() - 303.3) < 0.01
    assert win.scene.guides._rings is not None
    win.view.set_tool("select")
    assert win.scene.guides._rings is None


def test_the_pen_and_dots_join_ends_that_are_off_the_grid(win, library):  # noqa: F811
    item = put(win, library["Schließer, allgemein"], 403.3, 300.7, 0.83)
    end = bottom(item)
    win.view.set_tool("pen")
    pen = win.view.tool
    at = pen._target(win.view, end + QPointF(3, 3), False)
    assert near(at, end.x(), end.y()) and pen._joined
    pen.start = at  # straight down from there: the line stays upright
    down = pen._target(win.view, QPointF(end.x() + 2, 560), False)
    assert down.x() == at.x() and not pen._joined
    far = pen._target(win.view, end + QPointF(3, 3), True)
    assert not near(far, end.x(), end.y())  # Shift: only the grid
    pen.start = None

    add_wire(win, 200, 603.3, 600, 603.3)
    win.view.set_tool("dot")
    p = win.view.mapFromScene(QPointF(300, 606))
    QTest.mouseClick(win.view.viewport(), Qt.LeftButton, Qt.NoModifier, p)
    (dot,) = [i for i in win.scene.items() if isinstance(i, DotItem) and i.opacity() == 1]
    assert near(dot.center(), 300, 603.3)


def test_the_end_of_a_line_can_be_pulled_onto_a_symbol(win, library):  # noqa: F811
    item = put(win, library["Schließer, allgemein"], 403.3, 300.7, 0.83)
    end = bottom(item)
    wire = add_wire(win, 200, 500, 300, 550, selected=True)
    settle()
    manager = win.scene.selection
    manager.begin_drag(manager._handles[1], QPointF(300, 550))
    manager.drag(end + QPointF(3, 2), False)
    manager.end_drag()
    assert near(wire.line().p2(), end.x(), end.y())


def test_the_pen_draws_details_close_beside_other_lines(win):  # noqa: F811
    """What is on the grid never pulls the pen: with other lines around, every point goes
    where it goes on empty paper, at every zoom."""
    view = win.view
    view.set_tool("pen")
    pen = view.tool
    add_wire(win, 400, 200, 400, 600)  # upright, level and slanted, all on the grid
    add_wire(win, 200, 400, 600, 400)
    add_wire(win, 380, 380, 440, 500)
    for zoom in (0.6, 1.0, 1.9, 2.1, 4.0, 7.9, 8.1):
        view.resetTransform()
        view.scale(zoom, zoom)
        step = win.scene.step()
        for i in range(-12, 13):
            for k in range(-12, 13):
                pos = QPointF(400 + i * step / 5, 400 + k * step / 5)
                assert pen._target(view, pos, False) == win.scene.snap(pos, step)


def test_the_pen_reaches_a_wire_off_the_grid_only_when_it_is_nearer(win):  # noqa: F811
    view = win.view
    view.set_tool("pen")
    view.resetTransform()  # grid: 20 units
    add_wire(win, 200, 406, 600, 406)
    target = view.tool._target
    assert target(view, QPointF(301, 405), False) == QPointF(300, 406)
    assert target(view, QPointF(301, 401), False) == QPointF(300, 400)
    assert target(view, QPointF(301, 418), False) == QPointF(300, 420)
