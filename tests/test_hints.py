"""The hint bar (gui/hints.py) and Ctrl while moving a symbol."""

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QFocusEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from test_connect import bottom, library, near, put, top  # noqa: F401 (fixtures)
from test_follow import lines, resistor  # noqa: F401 (fixtures)
from test_smoke import add_wire, app, settle, win  # noqa: F401 (fixtures)

from ohmplan.gui.hints import CLICK, CTRL, DRAG, SHIFT
from ohmplan.io.options import Options

LEAVE = ((CTRL,), "disconnect from the wires")


def texts(win):  # noqa: F811
    return [text for _keys, text in win.hint_bar.hints]


def mouse_to(view, p, mods=Qt.NoModifier, button=Qt.LeftButton):
    spot = QPointF(view.mapFromScene(p))
    glob = QPointF(view.viewport().mapToGlobal(spot.toPoint()))
    event = QMouseEvent(QEvent.MouseMove, spot, glob, Qt.NoButton, button, mods)
    QApplication.sendEvent(view.viewport(), event)


def press(view, p, mods=Qt.NoModifier):
    QTest.mousePress(view.viewport(), Qt.LeftButton, mods, view.mapFromScene(p))


def release(view, p, mods=Qt.NoModifier):
    QTest.mouseRelease(view.viewport(), Qt.LeftButton, mods, view.mapFromScene(p))


def spot_on(item):
    """A point on the symbol's outline, where a click takes it."""
    return QPointF(top(item).x(), (top(item).y() + bottom(item).y()) / 2)


@pytest.fixture
def wired(win, resistor):  # noqa: F811
    item, x, y1, y2 = resistor
    add_wire(win, x, 200, x, y1)
    add_wire(win, x, y2, x, 700)
    win.scene.clearSelection()
    return item


def test_every_tool_has_hints(win):  # noqa: F811
    for key in win.view.tools:
        win.view.set_tool(key)
        assert texts(win), key
        assert len(win.view.hints()) <= 6
    win.view.set_tool("select")
    assert "select several" in texts(win)


def test_hints_follow_the_selection_and_the_page(win, wired):  # noqa: F811
    wired.setSelected(True)
    assert ((CTRL, DRAG), "move without the wires") in win.hint_bar.hints
    win.scene.clearSelection()
    assert "select several" in texts(win)
    win.add_page()
    wire = add_wire(win, 100, 100, 300, 100)
    wire.setSelected(True)  # the new page is listened to as well
    assert "move" in texts(win) and "move without the wires" not in texts(win)


def test_pen_hints_change_after_the_first_click(win):  # noqa: F811
    win.view.set_tool("pen")
    assert texts(win)[0] == "start a line"
    QTest.mouseClick(win.view.viewport(), Qt.LeftButton, pos=win.view.mapFromScene(400, 400))
    assert texts(win)[0] == "next point" and "any angle" in texts(win)


def test_ctrl_hint_while_a_symbol_is_moved(win, wired):  # noqa: F811
    view, grab, before = win.view, spot_on(wired), lines(win)
    press(view, grab)
    mouse_to(view, grab + QPointF(60, 40))
    assert win.hint_bar.hints[0] == LEAVE and not win.hint_bar.held
    assert lines(win) != before
    QTest.keyPress(view, Qt.Key_Control)  # without moving the mouse
    assert lines(win) == before
    assert win.hint_bar.hints[0] == LEAVE and win.hint_bar.held == {CTRL}
    QTest.keyRelease(view, Qt.Key_Control)
    assert lines(win) != before and not win.hint_bar.held
    release(view, grab + QPointF(60, 40))
    assert LEAVE not in win.hint_bar.hints


def test_no_ctrl_hint_without_wires(win, resistor):  # noqa: F811
    grab = spot_on(resistor[0])
    press(win.view, grab)
    mouse_to(win.view, grab + QPointF(60, 40))
    assert LEAVE not in win.hint_bar.hints and texts(win)
    release(win.view, grab + QPointF(60, 40))


@pytest.mark.parametrize("selected", [True, False])
def test_ctrl_held_before_the_move(win, wired, selected):  # noqa: F811
    wired.setSelected(selected)
    view, grab, before, y = win.view, spot_on(wired), lines(win), top(wired).y()
    press(view, grab, Qt.ControlModifier)
    mouse_to(view, grab + QPointF(60, 40), Qt.ControlModifier)
    release(view, grab + QPointF(60, 40), Qt.ControlModifier)
    assert wired.isSelected() and lines(win) == before
    assert near(top(wired), grab.x() + 60, y + 40)
    win.scene.undo_stack.undo()
    assert near(top(wired), grab.x(), y)


def test_ctrl_click_still_adds_and_removes(win, wired):  # noqa: F811
    wire = add_wire(win, 100, 100, 300, 100)
    win.scene.clearSelection()
    wire.setSelected(True)
    for chosen in (True, False):
        press(win.view, spot_on(wired), Qt.ControlModifier)
        release(win.view, spot_on(wired), Qt.ControlModifier)
        assert wired.isSelected() is chosen and wire.isSelected()


def test_typing_and_panning_have_their_own_hints(win):  # noqa: F811
    win.view.edit_text(anchor=QPointF(300, 300))
    assert "new line" in texts(win)
    win.view.finish_text(False)
    assert "new line" not in texts(win)
    QTest.keyPress(win.view, Qt.Key_Space)
    assert win.hint_bar.hints == [((DRAG,), "move the page")]
    QTest.keyRelease(win.view, Qt.Key_Space)
    assert win.hint_bar.hints[0] == ((CLICK,), "select")


def test_shift_lights_up_and_goes_out_when_the_window_is_left(win):  # noqa: F811
    QTest.keyPress(win.view, Qt.Key_Shift)
    assert win.hint_bar.held == {SHIFT}
    win.view.clearFocus()
    QApplication.sendEvent(win.view, QFocusEvent(QEvent.FocusOut))
    assert not win.hint_bar.held


def test_tabs_and_hints_are_in_the_middle_of_the_drawing(win):  # noqa: F811
    win.view.set_tool("pen")  # few hints: there is room in the middle with any font
    for panel in (False, True):
        win.symbol_dock.setVisible(panel)
        settle()
        view, bar, tabs = win.view, win.hint_bar, win.page_tabs
        middle = view.mapTo(win, view.rect().center()).x()
        shown = bar.shown()
        width = sum(bar._width(*h) for h in shown) + bar.GAP * (len(shown) - 1)
        assert abs(bar.mapTo(win, QPoint(0, 0)).x() + bar.left() + width / 2 - middle) < 2
        first = tabs.bar.mapTo(win, QPoint(0, 0)).x()
        last = tabs.add_btn.mapTo(win, tabs.add_btn.rect().topRight()).x()
        assert abs((first + last) / 2 - middle) < 3


def test_a_long_row_stays_inside_the_window(win):  # noqa: F811
    bar = win.hint_bar
    win.symbol_dock.show()  # the middle of the drawing is far to the right
    settle()
    width = sum(bar._width(*h) for h in bar.hints) + bar.GAP * (len(bar.hints) - 1)
    win.statusBar().setFixedWidth(int(width) + 40)
    settle()
    assert bar.shown() == bar.hints
    assert bar.left() >= 8 and bar.left() + width <= bar.width()


def test_option_and_small_window(win):  # noqa: F811
    bar = win.hint_bar
    bar.resize(2000, bar.height())
    assert bar.shown() == bar.hints
    bar.resize(150, bar.height())
    assert len(bar.shown()) < len(bar.hints)
    win.set_options(Options(hints=False))
    assert bar.hints == []
    win.set_options(Options())
    assert bar.hints
