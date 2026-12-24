import os
import shutil
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QLineF, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu

from ohmplan.gui.commands import AddItemsCommand
from ohmplan.gui.constants import FINE_GRID, GRID, MM, PAGE, snap
from ohmplan.gui.items import WireItem, map_line
from ohmplan.gui.main_window import MainWindow
from ohmplan.gui.scene import CircuitScene
from ohmplan.gui.selection import ROTATE, SCALE
from ohmplan.io.symbol_library import SymbolError


@pytest.fixture(scope="session")
def app():
    from ohmplan.gui import clipboard

    app = QApplication.instance() or QApplication([])
    yield app
    clipboard.release()  # as the program does when it quits: no crash on exit


TEST_LIBRARY = Path(__file__).resolve().parent / "data" / "library"  # a few test symbols
LIB = "Basic"  # the library the test symbols are copied into


@pytest.fixture
def win(app, tmp_path):
    shutil.copytree(TEST_LIBRARY, tmp_path / "lib" / LIB)
    w = MainWindow(library_dir=tmp_path / "lib")
    w.ask_to_save = False
    w.show()
    app.processEvents()
    w.view.fit_page()
    yield w
    w.close()


def click(view, x, y, mods=Qt.NoModifier):
    QTest.mouseClick(view.viewport(), Qt.LeftButton, mods, view.mapFromScene(QPointF(x, y)))


def hover(view, x, y, mods=Qt.NoModifier):
    """Moves the mouse over the drawing at scene point (x, y), even where the panel lies over it."""
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    local = QPointF(view.mapFromScene(QPointF(x, y)))
    glob = QPointF(view.viewport().mapToGlobal(local.toPoint()))
    event = QMouseEvent(QEvent.MouseMove, local, glob, Qt.NoButton, Qt.NoButton, mods)
    QApplication.sendEvent(view.viewport(), event)


def wires(scene):
    return [i for i in scene.items() if isinstance(i, WireItem)]


def add_wire(win, x1, y1, x2, y2, selected=False):
    w = WireItem(QPointF(x1, y1), QPointF(x2, y2))
    win.scene.addItem(w)
    w.setSelected(selected)
    return w


def settle():
    QApplication.processEvents()


# --- basics ---
def test_a4_size():
    assert (PAGE.width() / MM, PAGE.height() / MM) == (297, 210)


def test_snap():
    p = snap(QPointF(GRID * 2 + 3, GRID * 5 - 4))
    assert (p.x(), p.y()) == (GRID * 2, GRID * 5)
    assert snap(QPointF(FINE_GRID + 1, 0), FINE_GRID).x() == FINE_GRID


def test_add_undo_redo_delete(app):
    scene = CircuitScene()
    wire = WireItem(QPointF(0, 0), QPointF(GRID, 0))
    scene.undo_stack.push(AddItemsCommand(scene, [wire]))
    assert wire in scene.items()
    scene.undo_stack.undo()
    assert wire not in scene.items()
    scene.undo_stack.redo()
    wire.setSelected(True)
    scene.delete_selected()
    assert wire not in scene.items()
    scene.undo_stack.undo()
    assert wire in scene.items()


# --- pen ---
def test_pen_two_clicks_makes_orthogonal_line(win):
    win.view.set_tool("pen")
    click(win.view, 100, 100)
    assert wires(win.scene) == []  # the first click only sets the start
    click(win.view, 260, 100)  # in line with the start: one straight line
    (w,) = wires(win.scene)
    assert w.line() == QLineF(100, 100, 260, 100)


def lines_of(win):
    return {(w.line().p1().toTuple(), w.line().p2().toTuple()) for w in wires(win.scene)}


def test_pen_reaches_a_point_off_the_line_with_an_l_path(win):
    win.view.set_tool("pen")
    click(win.view, 100, 100)
    hover(win.view, 260, 140)
    pen = win.view.tools["pen"]
    assert pen._preview2 is not None  # the preview shows both pieces
    click(win.view, 260, 140)  # farther right than down: right first, then down
    assert lines_of(win) == {((100, 100), (260, 100)), ((260, 100), (260, 140))}
    click(win.view, 300, 400)  # farther down than right: down first, then right
    # the downward piece continues the last one, so the two merge into one line
    assert lines_of(win) == {
        ((100, 100), (260, 100)),
        ((260, 100), (260, 400)),
        ((260, 400), (300, 400)),
    }
    win.scene.undo_stack.undo()  # one click is one undo step
    assert lines_of(win) == {((100, 100), (260, 100)), ((260, 100), (260, 140))}
    QTest.keyClick(win.view, Qt.Key_Escape)
    assert pen._preview is None and pen._preview2 is None


def test_pen_shift_still_draws_one_slanted_line(win):
    win.view.set_tool("pen")
    click(win.view, 100, 100)
    click(win.view, 200, 160, Qt.ShiftModifier)
    assert lines_of(win) == {((100, 100), (200, 160))}


def test_lines_in_a_row_merge_into_one(win):
    win.view.set_tool("pen")
    for x in (100, 200, 300, 400):
        click(win.view, x, 100)
    (w,) = wires(win.scene)
    assert w.line() == QLineF(100, 100, 400, 100)
    win.scene.undo_stack.undo()  # undo the last piece: back to 100..300
    (w,) = wires(win.scene)
    assert w.line() == QLineF(100, 100, 300, 100)


def test_overlapping_line_merges_but_other_looks_and_gaps_do_not(win):
    from ohmplan.gui.style import DASHED

    add_wire(win, 100, 200, 300, 200)
    win.view.set_tool("pen")
    click(win.view, 200, 200)
    click(win.view, 500, 200)  # overlaps 200..300: one line 100..500
    QTest.keyClick(win.view, Qt.Key_Escape)
    assert lines_of(win) == {((100, 200), (500, 200))}
    click(win.view, 600, 200)
    click(win.view, 700, 200)  # a gap from 500 to 600: stays apart
    QTest.keyClick(win.view, Qt.Key_Escape)
    assert len(wires(win.scene)) == 2
    win.style_controls.apply(dash=DASHED)
    click(win.view, 100, 200)
    click(win.view, 300, 200)  # dashed over solid: not merged
    QTest.keyClick(win.view, Qt.Key_Escape)
    assert len(wires(win.scene)) == 3
    click(win.view, 300, 300)
    click(win.view, 300, 100)  # crossing a line is not overlapping it
    assert len(wires(win.scene)) == 4


def test_merge_keeps_symbol_parts_and_slanted_lines_apart(win):
    from ohmplan.gui.merge import _mergeable

    assert _mergeable(QLineF(0, 0, 100, 100), QLineF(50, 50, 200, 200)) == QLineF(0, 0, 200, 200)
    assert _mergeable(QLineF(0, 0, 100, 100), QLineF(0, 20, 100, 120)) is None
    place_symbol(win, "resistor", 400, 400)
    win.view.set_tool("pen")
    click(win.view, 0, 400)
    click(win.view, 800, 400)  # over the symbol's leads: the symbol stays as it is
    from ohmplan.gui.merge import plain_lines

    assert len(plain_lines(win.scene)) == 1
    assert len([i for i in win.scene.items() if type(i).__name__ == "SymbolItem"]) == 1


def test_pen_keeps_drawing_until_right_click(win):
    win.view.set_tool("pen")
    for x, y in [(100, 100), (300, 100), (300, 240), (100, 240), (100, 100)]:
        click(win.view, x, y)
    assert lines_of(win) == {
        ((100, 100), (300, 100)),
        ((300, 100), (300, 240)),
        ((300, 240), (100, 240)),
        ((100, 240), (100, 100)),
    }
    pen = win.view.tools["pen"]
    assert pen.start == QPointF(100, 100)  # still drawing, from the last point
    click(win.view, 100, 100)  # clicking the same point again adds nothing
    assert len(wires(win.scene)) == 4
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(500, 500))
    )
    assert pen.start is None and pen._preview is None and win.view.tool is pen
    click(win.view, 500, 500)  # a new line starts after the right click
    assert len(wires(win.scene)) == 4 and pen.start == QPointF(500, 500)
    win.scene.undo_stack.undo()  # each piece is its own undo step
    assert len(wires(win.scene)) == 3


def test_pen_shift_makes_diagonal_line(win):
    win.view.set_tool("pen")
    click(win.view, 100, 100)
    click(win.view, 200, 160, Qt.ShiftModifier)
    (w,) = wires(win.scene)
    assert w.line() == QLineF(100, 100, 200, 160)


def test_pen_escape_cancels(win):
    win.view.set_tool("pen")
    click(win.view, 100, 100)
    QTest.keyClick(win.view, Qt.Key_Escape)
    click(win.view, 200, 100)  # this is a new start, not an end
    assert wires(win.scene) == []


# --- selection: handles and switching resize/rotate ---
def test_single_wire_click_toggles_scale_rotate(win):
    sel = win.scene.selection
    add_wire(win, 100, 100, 300, 100)
    click(win.view, 200, 100)  # first click: selects
    settle()
    assert sel.mode == SCALE
    assert len(sel._handles) == 2 and not sel._handles[0].is_rotate
    click(win.view, 200, 100)  # second click: rotate
    settle()
    assert sel.mode == ROTATE and all(h.is_rotate for h in sel._handles)
    click(win.view, 200, 100)  # third: resize again
    settle()
    assert sel.mode == SCALE


def test_multi_selection_has_box_and_toggles(win):
    sel = win.scene.selection
    a = add_wire(win, 100, 100, 300, 100, selected=True)
    b = add_wire(win, 100, 200, 300, 200, selected=True)
    settle()
    assert sel._box is not None and len(sel._handles) == 8  # 4 corners, 4 sides
    click(win.view, 200, 100)  # a click on the selected line must not clear the selection
    settle()
    assert a.isSelected() and b.isSelected()
    assert sel.mode == ROTATE and all(h.is_rotate for h in sel._handles)


def test_click_empty_clears_selection_and_handles(win):
    sel = win.scene.selection
    add_wire(win, 100, 100, 300, 100, selected=True)
    settle()
    assert sel._handles
    click(win.view, 800, 600)
    settle()
    assert not sel._handles and sel._box is None


def test_single_endpoint_resize_with_undo(win):
    sel = win.scene.selection
    w = add_wire(win, 100, 100, 200, 100, selected=True)
    settle()
    handle = sel._handles[1]
    sel.begin_drag(handle, QPointF(200, 100))
    sel.drag(QPointF(300, 100), False)
    sel.end_drag()
    assert w.line() == QLineF(100, 100, 300, 100)
    win.scene.undo_stack.undo()
    assert w.line() == QLineF(100, 100, 200, 100)


def test_multi_scale_uniform_with_undo(win):
    sel = win.scene.selection
    a = add_wire(win, 100, 100, 300, 100, selected=True)
    b = add_wire(win, 100, 200, 300, 200, selected=True)
    settle()
    handle = next(h for h in sel._handles if h.index == 2)  # bottom-right corner
    start = handle.pos()
    sel.begin_drag(handle, start)
    sel.drag(QPointF(start.x() + 200, start.y() + 200), False)
    sel.end_drag()
    assert 1.5 * 200 < a.line().length() < 3 * 200
    assert a.line().length() == pytest.approx(b.line().length())
    assert a.line().dy() == 0  # proportions are kept: a horizontal line stays horizontal
    win.scene.undo_stack.undo()
    assert a.line() == QLineF(100, 100, 300, 100) and b.line() == QLineF(100, 200, 300, 200)


def test_single_rotate_snaps_to_15_degrees(win):
    sel = win.scene.selection
    w = add_wire(win, 0, 0, 100, 0, selected=True)
    settle()
    sel.toggle_mode()
    handle = sel._handles[1]
    sel.begin_drag(handle, QPointF(100, 0))
    sel.drag(QPointF(50, -50), False)  # 90° counterclockwise
    sel.end_drag()
    assert w.line() == QLineF(50, 50, 50, -50)
    sel.begin_drag(handle, QPointF(50, -50))
    sel.drag(
        QPointF(50 + 40, -50 + 3), False
    )  # almost the same direction -> snaps to 90°/15° steps
    sel.end_drag()
    assert round(w.line().angle() % 15, 3) in (0, 15)


def test_multi_rotate_around_box_center(win):
    sel = win.scene.selection
    a = add_wire(win, 0, 0, 100, 0, selected=True)
    b = add_wire(win, 0, 100, 100, 100, selected=True)
    settle()
    sel.toggle_mode()
    handle = sel._handles[1]
    start = handle.pos()
    center = sel._box.rect().center()
    # drag the handle by 90° around the center
    sel.begin_drag(handle, start)
    v = start - center
    sel.drag(center + QPointF(v.y(), -v.x()), False)  # (x,y) -> (y,-x) = 90° counterclockwise
    sel.end_drag()
    assert a.line().dx() == 0 and b.line().dx() == 0  # both became vertical
    assert a.line().length() == pytest.approx(100)


def test_map_line_rounds(app):
    from PySide6.QtGui import QTransform

    t = QTransform().rotate(-90)
    assert map_line(QLineF(0, 0, 10, 0), t) == QLineF(
        0, 0, 0, -10
    )  # right -> up (counterclockwise)


def test_pen_tool_clears_selection(win):
    w = add_wire(win, 100, 100, 300, 100, selected=True)
    win.view.set_tool("pen")
    assert not w.isSelected()
    win.grab()


# --- line style: color, width, type ---
def test_style_pen_patterns(app):
    from ohmplan.gui.style import DASHED, DOTTED, LineStyle

    assert LineStyle().pen().style() == Qt.SolidLine
    assert LineStyle(dash=DASHED).pen().style() == Qt.CustomDashLine
    assert LineStyle(dash=DOTTED).pen().style() == Qt.CustomDashLine
    assert LineStyle(dash=DASHED).pen().dashPattern()


def test_style_applies_to_selected_wires_with_undo(win):
    from ohmplan.gui.style import DASHED, LineStyle

    a = add_wire(win, 100, 100, 300, 100, selected=True)
    b = add_wire(win, 100, 200, 300, 200, selected=True)
    other = add_wire(win, 100, 300, 300, 300)
    win.style_controls.apply(color="#d93025", width=4.0, dash=DASHED)
    want = LineStyle("#d93025", 4.0, DASHED)
    assert a.style == want and b.style == want
    assert other.style == LineStyle()  # unselected lines do not change
    assert win.scene.pen_style == LineStyle()  # nor does the style of new lines
    win.scene.undo_stack.undo()
    assert a.style == LineStyle() and b.style == LineStyle()


def test_style_for_new_lines_when_nothing_selected(win):
    from ohmplan.gui.style import DOTTED, LineStyle

    old = add_wire(win, 100, 400, 300, 400)
    win.style_controls.apply(color="#188038", dash=DOTTED)
    win.view.set_tool("pen")
    click(win.view, 100, 100)
    click(win.view, 300, 100)
    new = next(w for w in wires(win.scene) if w is not old)
    assert new.style == LineStyle("#188038", 1.0, DOTTED)
    assert old.style == LineStyle()


def test_controls_show_style_of_selection(win):
    from ohmplan.gui.style import DASHED, LineStyle

    st = LineStyle("#9334e6", 6.0, DASHED)
    w = add_wire(win, 100, 100, 300, 100)
    w.set_style(st)
    assert win.style_controls.current() == LineStyle()
    w.setSelected(True)
    settle()
    assert win.style_controls.current() == st
    assert win.style_controls._dash_buttons[DASHED].isChecked()


def test_grid_dots_stay_visible_when_zoomed(win):
    """At every zoom level enough grid dots must be visible in the middle of the screen."""
    from ohmplan.io.options import Options

    win.set_options(Options(grid="dots"))
    from PySide6.QtGui import QColor

    view = win.view
    for zoom in (1.0, 3.0, 8.0):
        view.resetTransform()
        view.scale(zoom, zoom)
        view.centerOn(594, 420)
        settle()
        img = view.viewport().grab().toImage()
        cx, cy = img.width() // 2, img.height() // 2
        dark = sum(
            QColor(img.pixel(x, y)).red() < 240
            for x in range(cx - 200, cx + 200)
            for y in range(cy - 150, cy + 150)
        )
        assert dark >= 60, f"zoom {zoom}: only {dark} dot pixels"


# --- zoom: snapping to visible dots ---
def test_grid_step_follows_zoom():
    from ohmplan.gui.constants import FINE_GRID, FINEST_GRID, HALF_GRID, grid_step, shift_step

    assert grid_step(0.3) == HALF_GRID and grid_step(1.0) == HALF_GRID
    assert grid_step(1.5) == FINE_GRID  # zoomed in a little: never big jumps on the screen
    assert grid_step(2.0) == FINE_GRID
    assert grid_step(8.0) == FINEST_GRID and grid_step(16.0) == FINEST_GRID
    assert shift_step(1.0) == 2.5  # Shift is finer than without it...
    assert shift_step(4.0) == FINEST_GRID  # ...also zoomed in, where the grid is already fine
    assert shift_step(16.0) == 0.25  # the finest: 0.0625 mm
    for zoom in (0.5, 1.0, 3.0, 8.0, 16.0):
        assert shift_step(zoom) < grid_step(zoom)


def test_click_on_fine_dots_without_shift_when_zoomed(win):
    view = win.view
    view.resetTransform()
    view.scale(8, 8)
    view.centerOn(100, 100)
    settle()
    view.set_tool("pen")
    click(view, 103.75, 101.25)  # a fine grid dot, not a main one
    click(view, 143.75, 101.25)
    (w,) = wires(win.scene)
    assert w.line() == QLineF(103.75, 101.25, 143.75, 101.25)


def test_snap_steps_when_zoomed_out(win):
    view = win.view
    view.set_tool("pen")
    click(view, 103, 98)  # fit_page zoom: grid step 10
    click(view, 252, 98)
    (w,) = wires(win.scene)
    assert w.line() == QLineF(100, 100, 250, 100)  # 2.5 mm steps, not 5 mm


def test_pen_marker_shows_snap_point(win):
    view = win.view
    view.resetTransform()
    view.scale(8, 8)
    view.centerOn(100, 100)
    settle()
    view.set_tool("pen")
    QTest.mouseMove(view.viewport(), view.mapFromScene(QPointF(103.7, 101.3)))
    settle()
    marker = win.view.tool._marker
    assert marker is not None and marker.pos() == QPointF(103.75, 101.25)
    view.set_tool("select")
    assert win.view.tools["pen"]._marker is None  # it disappears when the tool changes


def test_width_and_dash_samples_do_not_take_wire_color(win):
    sc = win.style_controls

    def samples():
        return [
            b.icon().pixmap(64, 18).toImage()
            for b in (*sc._width_buttons.values(), *sc._dash_buttons.values())
        ]

    before = samples()
    sc.apply(color="#d93025")
    assert samples() == before  # only the chosen color changes
    assert sc._color_buttons["#d93025"].isChecked()


# --- moving by dragging ---
def drag(view, x1, y1, x2, y2, mods=Qt.NoModifier):
    vp = view.viewport()
    QTest.mousePress(vp, Qt.LeftButton, mods, view.mapFromScene(QPointF(x1, y1)))
    QTest.mouseMove(vp, view.mapFromScene(QPointF((x1 + x2) / 2, (y1 + y2) / 2)))
    QTest.mouseMove(vp, view.mapFromScene(QPointF(x2, y2)))
    QTest.mouseRelease(vp, Qt.LeftButton, mods, view.mapFromScene(QPointF(x2, y2)))
    settle()


def test_drag_moves_unselected_wire_with_snap_and_undo(win):
    w = add_wire(win, 100, 100, 300, 100)
    drag(win.view, 200, 100, 262, 183)  # offset (62, 83) -> snaps to (60, 80)
    assert w.isSelected()
    assert w.line() == QLineF(160, 180, 360, 180)
    win.scene.undo_stack.undo()
    assert w.line() == QLineF(100, 100, 300, 100)
    win.scene.undo_stack.redo()
    assert w.line() == QLineF(160, 180, 360, 180)


def test_drag_moves_all_selected(win):
    a = add_wire(win, 100, 100, 300, 100, selected=True)
    b = add_wire(win, 100, 200, 300, 200, selected=True)
    other = add_wire(win, 100, 400, 300, 400)
    settle()
    drag(win.view, 200, 100, 200, 160)
    assert a.line().y1() == 160 and b.line().y1() == 260
    assert other.line().y1() == 400
    assert a.isSelected() and b.isSelected()
    win.scene.undo_stack.undo()
    assert a.line().y1() == 100 and b.line().y1() == 200


def test_drag_does_not_toggle_mode_but_click_does(win):
    sel = win.scene.selection
    add_wire(win, 100, 100, 300, 100, selected=True)
    settle()
    drag(win.view, 200, 100, 200, 160)
    assert sel.mode == SCALE  # a drag is not a click
    click(win.view, 200, 160)
    settle()
    assert sel.mode == ROTATE


def test_press_on_empty_still_rubber_band_selects(win):
    w = add_wire(win, 200, 200, 300, 200)
    drag(win.view, 150, 150, 350, 250)
    assert w.isSelected()


# --- text ---
def type_text(win, x, y, text):
    win.view.set_tool("text")
    click(win.view, x, y)
    editor = win.view._text_edit.editor
    editor.setPlainText(text)
    QTest.keyClick(editor, Qt.Key_Return)
    settle()


def texts(scene):
    from ohmplan.gui.items import TextItem

    return [i for i in scene.items() if isinstance(i, TextItem)]


def test_text_tool_click_type_enter_creates_text_with_pen_color(win):
    win.style_controls.apply(color="#d93025")
    type_text(win, 100, 100, "R1 10k")
    (t,) = texts(win.scene)
    assert t.text() == "R1 10k" and t.color == "#d93025"
    assert win.view._text_edit is None
    assert t.top_left() == QPointF(
        100, 100
    )  # snaps to the grid, the corner of the text is at the click
    win.scene.undo_stack.undo()
    assert texts(win.scene) == []


def test_text_tool_escape_and_empty_create_nothing(win):
    win.view.set_tool("text")
    click(win.view, 100, 100)
    win.view._text_edit.editor.setPlainText("abc")
    QTest.keyClick(win.view._text_edit.editor, Qt.Key_Escape)
    assert texts(win.scene) == [] and win.view._text_edit is None
    type_text(win, 100, 100, "   ")
    assert texts(win.scene) == []


def test_typing_shortcut_letters_does_not_switch_tool(win):
    win.view.set_tool("text")
    click(win.view, 100, 100)
    QTest.keyClicks(win.view._text_edit.editor, "wvt F")
    assert win.view._text_edit.editor.toPlainText() == "wvt F"
    assert win.view.tool is win.view.tools["text"]
    QTest.keyClick(win.view._text_edit.editor, Qt.Key_Escape)


def test_text_shift_enter_adds_line(win):
    win.view.set_tool("text")
    click(win.view, 100, 100)
    ed = win.view._text_edit.editor
    QTest.keyClicks(ed, "ab")
    QTest.keyClick(ed, Qt.Key_Return, Qt.ShiftModifier)
    QTest.keyClicks(ed, "cd")
    QTest.keyClick(ed, Qt.Key_Return)
    (t,) = texts(win.scene)
    assert t.text() == "ab\ncd"


def test_edit_existing_text_with_text_tool_and_double_click(win):
    type_text(win, 100, 100, "abc")
    (t,) = texts(win.scene)
    c = t.scene_bounds().center()
    click(win.view, c.x(), c.y())  # Text tool: clicking a text edits it
    ed = win.view._text_edit.editor
    assert win.view._text_edit.item is t and not t.isVisible()
    ed.setPlainText("xyz")
    QTest.keyClick(ed, Qt.Key_Return)
    assert t.text() == "xyz" and t.isVisible()
    win.scene.undo_stack.undo()
    assert t.text() == "abc"
    # double-click with the Select tool
    win.view.set_tool("select")
    QTest.mouseDClick(win.view.viewport(), Qt.LeftButton, Qt.NoModifier, win.view.mapFromScene(c))
    assert win.view._text_edit is not None and win.view._text_edit.item is t
    QTest.keyClick(win.view._text_edit.editor, Qt.Key_Escape)
    assert t.text() == "abc" and t.isVisible()


def test_text_selection_has_box_and_color_change_with_undo(win):
    type_text(win, 100, 100, "abc")
    (t,) = texts(win.scene)
    win.view.set_tool("select")
    t.setSelected(True)
    settle()
    sel = win.scene.selection
    assert sel._box is not None and len(sel._handles) == 8  # 4 corners, 4 sides
    win.style_controls.apply(color="#188038")
    assert t.color == "#188038"
    win.style_controls.apply(width=6.0)  # width does not apply to text
    assert t.color == "#188038"
    win.scene.undo_stack.undo()
    assert t.color == "#1a1a1a"


def test_color_change_on_mixed_selection_is_one_undo_step(win):
    type_text(win, 100, 100, "abc")
    (t,) = texts(win.scene)
    w = add_wire(win, 100, 300, 300, 300)
    win.view.set_tool("select")
    t.setSelected(True)
    w.setSelected(True)
    settle()
    win.style_controls.apply(color="#1a73e8")
    assert t.color == "#1a73e8" and w.style.color == "#1a73e8"
    win.scene.undo_stack.undo()
    assert t.color == "#1a1a1a" and w.style.color == "#1a1a1a"


def test_text_move_scale_rotate_with_undo(win):
    type_text(win, 100, 100, "abc")
    (t,) = texts(win.scene)
    win.view.set_tool("select")
    c0 = t.scene_bounds().center()
    g0 = t.geometry()
    drag(win.view, c0.x(), c0.y(), c0.x() + 60, c0.y() + 40)  # move
    assert t.geometry().x == pytest.approx(g0.x + 60, abs=0.01)
    assert t.geometry().y == pytest.approx(g0.y + 40, abs=0.01)
    win.scene.undo_stack.undo()
    assert t.geometry() == g0

    sel = win.scene.selection
    t.setSelected(True)
    settle()
    # scaling: drag the bottom-right corner of the box
    h = next(x for x in sel._handles if x.index == 2)
    start = h.pos()
    sel.begin_drag(h, start)
    sel.drag(QPointF(start.x() + 100, start.y() + 40), False)
    sel.end_drag()
    assert t.geometry().size > g0.size * 1.3
    assert (t.geometry().angle, t.geometry().size) != (g0.angle, g0.size)
    win.scene.undo_stack.undo()
    assert t.geometry() == g0
    # rotation: switch to rotating and drag a handle by 90° around the center
    sel.toggle_mode()
    h = sel._handles[1]
    start = h.pos()
    centre = sel._box.rect().center()
    v = start - centre
    sel.begin_drag(h, start)
    sel.drag(centre + QPointF(v.y(), -v.x()), False)  # 90° counterclockwise
    sel.end_drag()
    assert t.geometry().angle == pytest.approx(270)  # clockwise: -90° = 270°
    assert t.geometry().size == pytest.approx(g0.size)
    win.scene.undo_stack.undo()
    assert t.geometry() == g0


def test_text_scene_rendering_does_not_crash(win):
    type_text(win, 100, 100, "Hello\nWorld")
    (t,) = texts(win.scene)
    t.setSelected(True)
    t.set_geometry(
        t.mapped_geometry(t.geometry(), __import__("PySide6.QtGui").QtGui.QTransform().rotate(30))
    )
    win.grab()


def test_text_editor_is_sized_to_its_text(win):
    win.view.set_tool("text")
    click(win.view, 100, 100)
    ed = win.view._text_edit.editor
    one = ed.size()
    assert one.height() >= ed.fontMetrics().lineSpacing()
    QTest.keyClicks(ed, "A long text")
    QTest.keyClick(ed, Qt.Key_Return, Qt.ShiftModifier)
    QTest.keyClicks(ed, "drugi red")
    assert ed.width() > one.width()
    assert ed.height() >= 2 * ed.fontMetrics().lineSpacing()
    QTest.keyClick(ed, Qt.Key_Escape)


# --- the editor follows the drawing, right click ---
def test_text_editor_follows_scroll_and_zoom(win):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QWheelEvent

    view = win.view
    view.set_tool("text")
    click(view, 200, 200)
    st = view._text_edit
    assert st.editor.pos() == view.mapFromScene(st.top_left)
    # panning the view
    bar = view.horizontalScrollBar()
    bar.setValue(bar.value() + 80)
    settle()
    assert st.editor.pos() == view.mapFromScene(st.top_left)
    # zoom with the mouse wheel
    size_before = st.editor.font().pixelSize()
    centre = view.viewport().rect().center()
    ev = QWheelEvent(
        QPointF(centre), QPointF(centre), QPoint(0, 0), QPoint(0, 720),
        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False,
    )  # fmt: skip
    QApplication.sendEvent(view.viewport(), ev)
    settle()
    assert st.editor.pos() == view.mapFromScene(st.top_left)
    assert st.editor.font().pixelSize() > size_before  # grows with zoom (past its minimum)
    QTest.keyClick(st.editor, Qt.Key_Escape)


def test_right_click_in_text_tool_returns_to_select(win):
    view = win.view
    view.set_tool("text")
    click(view, 100, 100)
    view._text_edit.editor.setPlainText("12")
    QTest.mouseClick(
        view.viewport(), Qt.RightButton, Qt.NoModifier, view.mapFromScene(QPointF(600, 500))
    )
    settle()
    assert view.tool is view.tools["select"]
    assert win._tool_actions["select"].isChecked() and not win._tool_actions["text"].isChecked()
    assert view._text_edit is None
    (t,) = texts(win.scene)  # the typed text is kept
    assert t.text() == "12"


def test_right_click_without_open_editor_also_returns_to_select(win):
    view = win.view
    view.set_tool("text")
    QTest.mouseClick(
        view.viewport(), Qt.RightButton, Qt.NoModifier, view.mapFromScene(QPointF(600, 500))
    )
    assert view.tool is view.tools["select"] and texts(win.scene) == []


def test_tool_switch_from_code_updates_toolbar(win):
    win.view.set_tool("pen")
    assert win._tool_actions["pen"].isChecked()


def render_colors(scene, rect):
    from PySide6.QtGui import QColor, QImage, QPainter

    img = QImage(int(rect.width()), int(rect.height()), QImage.Format_ARGB32)
    img.fill(Qt.white)
    p = QPainter(img)
    scene.render(p, source=rect)
    p.end()
    found = set()
    for y in range(img.height()):
        for x in range(img.width()):
            c = QColor(img.pixel(x, y))
            found.add(c.name())
    return found


def test_striped_line_type_uses_two_chosen_colors(win):
    from ohmplan.gui.style import SOLID, STRIPED, LineStyle

    w = add_wire(win, 100, 100, 300, 100, selected=True)
    sc = win.style_controls
    assert sc.color2_box.isHidden()  # the second color shows only for the Two-color type
    sc.apply(dash=STRIPED)
    assert not sc.color2_box.isHidden()
    sc.apply(color="#d93025")
    sc.apply(color2="#1a73e8")
    assert (w.style.color, w.style.color2, w.style.dash) == ("#d93025", "#1a73e8", STRIPED)
    w.setSelected(False)
    colors = render_colors(win.scene, QRectF(80, 80, 240, 40))
    assert "#d93025" in colors and "#1a73e8" in colors
    # the second color is remembered when the type changes and changes back
    w.setSelected(True)
    sc.apply(dash=SOLID)
    assert w.style.color2 == "#1a73e8" and sc.color2_box.isHidden()
    w.setSelected(False)
    assert "#1a73e8" not in render_colors(win.scene, QRectF(80, 80, 240, 40))
    # everything goes through undo
    for _ in range(4):
        win.scene.undo_stack.undo()
    assert w.style == LineStyle()


def test_color_choices_have_names(win):
    names = [b.toolTip() for b in win.style_controls._color_buttons.values()]
    assert not any("PE" in n for n in names)
    assert "Green" in names and "Yellow" in names


def test_striped_for_new_lines_preview_and_icons(win):
    from ohmplan.gui.items import LinePreview
    from ohmplan.gui.style import STRIPED

    win.style_controls.apply(color="#188038", color2="#f7d117", dash=STRIPED)
    win.view.set_tool("pen")
    click(win.view, 100, 100)
    assert any(isinstance(i, LinePreview) for i in win.scene.items())
    assert wires(win.scene) == []  # a preview is not part of the drawing
    click(win.view, 300, 100)
    (w,) = wires(win.scene)
    assert w.style.dash == STRIPED and w.style.color2 == "#f7d117"
    QTest.keyClick(win.view, Qt.Key_Escape)  # stop drawing
    assert not any(isinstance(i, LinePreview) for i in win.scene.items())
    assert win.style_controls._color2_buttons["#f7d117"].isChecked()
    assert win.style_controls._color_buttons["#188038"].isChecked()


def test_plain_color_button_unchecks_when_custom_color(win):
    win.style_controls.apply(color="#d93025")
    win.style_controls.apply(color="#123456")
    assert not any(b.isChecked() for b in win.style_controls._color_buttons.values())


# --- symbols ---
def symbols_on_canvas(win):
    from ohmplan.gui.items import SymbolItem

    ghost = win.view.tools["symbol"]._ghost
    return [i for i in win.scene.items() if isinstance(i, SymbolItem) and i is not ghost]


def top_wires(win):
    return [w for w in wires(win.scene) if w.parentItem() is None]


def place_symbol(win, name, x, y, rotations=0, library=LIB):
    panel = win.symbol_panel
    if panel.current_library != library:
        panel.library_box.setCurrentText(library)
    panel.activate(panel._rows[panel._id(win.library.find(library, name))])
    view = win.view
    QTest.mouseMove(view.viewport(), view.mapFromScene(QPointF(x, y)))
    for _ in range(rotations):
        QTest.keyClick(view, Qt.Key_R)
    click(view, x, y)
    return symbols_on_canvas(win)[-1]


def visible_symbols(panel):
    return panel.visible_names()


def test_library_symbols_listed_with_thumbnails(win):
    panel = win.symbol_panel
    assert panel.current_library == LIB and panel.library_box.count() == 1
    row = panel._rows[panel._id(win.library.find(LIB, "Resistor"))]
    assert not row.icon(0).isNull() and LIB in row.toolTip(0)
    assert len(panel._rows) == 8 and all(not r.icon(0).isNull() for r in panel._rows.values())
    assert "symbol" not in win._tool_actions  # symbols are picked in the panel, no toolbar button


def test_without_libraries_the_panel_says_how_to_start(app, tmp_path):
    w = MainWindow(library_dir=tmp_path / "empty")
    w.ask_to_save = False
    panel = w.symbol_panel
    assert panel.current_library is None and panel._rows == {}
    tree = panel.tree
    assert tree.topLevelItemCount() == 1 and "New" in tree.topLevelItem(0).text(0)
    assert not panel.folder_btn.isEnabled()
    assert not panel.rename_btn.isEnabled() and not panel.delete_btn.isEnabled()
    done, errors = panel.import_paths([tmp_path / "x.json"])
    assert done == [] and "library" in errors[0]
    panel.create_library("My parts")
    assert panel.current_library == "My parts" and tree.topLevelItemCount() == 0
    assert panel.folder_btn.isEnabled()
    assert panel.rename_btn.isEnabled()
    w.close()


def test_create_rename_switch_and_delete_libraries(win):
    panel = win.symbol_panel
    panel.create_library("Lamps")
    assert panel.current_library == "Lamps" and panel._rows == {}
    assert [panel.library_box.itemText(i) for i in range(panel.library_box.count())] == [
        LIB,
        "Lamps",
    ]
    with pytest.raises(SymbolError):
        panel.create_library("lamps")
    add_wire(win, 100, 100, 200, 100, selected=True)
    settle()
    panel.save_selection("Bulb", "Lamps")
    assert list(panel._rows) == ["bulb"]
    panel.rename_library("Lights")
    assert panel.current_library == "Lights" and win.library.find("Lights", "Bulb") is not None
    panel.library_box.setCurrentText(LIB)  # switching libraries shows their symbols
    assert len(panel._rows) == 8
    panel.library_box.setCurrentText("Lights")
    panel.delete_library(confirm=False)
    assert win.library.libraries() == [LIB] and panel.current_library == LIB


def test_place_symbol_with_ghost_snap_rotate_undo(win):
    from ohmplan.gui.items import SymbolGeom

    panel, view = win.symbol_panel, win.view
    panel.activate(panel._rows[panel._id(win.library.find(LIB, "Resistor"))])
    tool = view.tools["symbol"]
    assert view.tool is tool and not any(a.isChecked() for a in win._tool_actions.values())
    assert tool._ghost is None  # the preview appears only once the mouse is over the drawing
    QTest.mouseMove(view.viewport(), view.mapFromScene(QPointF(203, 197)))
    assert tool._ghost is not None and tool._ghost.geometry() == SymbolGeom(200, 200, 0, 1)
    QTest.keyClick(view, Qt.Key_R)
    assert tool._ghost.geometry().angle == 90
    click(view, 203, 197)
    (s,) = symbols_on_canvas(win)
    assert s.geometry() == SymbolGeom(200, 200, 90, 1)
    assert view.tool is tool  # stays active for the next one
    click(view, 420, 200)
    assert len(symbols_on_canvas(win)) == 2
    win.scene.undo_stack.undo()
    assert len(symbols_on_canvas(win)) == 1


def test_symbol_tool_right_click_and_escape_return_to_select(win):
    panel, view = win.symbol_panel, win.view
    row = panel._rows[panel._id(win.library.find(LIB, "Resistor"))]
    panel.activate(row)
    QTest.mouseMove(view.viewport(), view.mapFromScene(QPointF(200, 200)))
    tool = view.tools["symbol"]
    assert tool._ghost is not None
    QTest.mouseClick(
        view.viewport(), Qt.RightButton, Qt.NoModifier, view.mapFromScene(QPointF(300, 300))
    )
    assert view.tool is view.tools["select"] and tool._ghost is None
    assert win._tool_actions["select"].isChecked()
    panel.activate(row)
    QTest.keyClick(view, Qt.Key_Escape)
    assert view.tool is view.tools["select"]


def test_symbol_is_selected_moved_and_deleted_as_one(win):
    from ohmplan.gui.tools import SelectTool

    s = place_symbol(win, "Resistor", 200, 200)
    win.view.set_tool("select")
    hit = SelectTool._hit(win.view, QPointF(200, 200))
    assert hit is s  # not a single line inside the symbol
    # a click right on a line inside the symbol (the resistor's lead) picks the whole symbol
    assert SelectTool._hit(win.view, QPointF(170, 200)) is s
    click(win.view, 170, 200)
    settle()
    assert win.scene.selectedItems() == [s]
    win.scene.clearSelection()
    click(win.view, 200, 200)
    settle()
    assert win.scene.selectedItems() == [s]
    sel = win.scene.selection
    assert sel._box is not None and len(sel._handles) == 8  # 4 corners, 4 sides
    drag(win.view, 200, 200, 262, 283)
    assert (s.geometry().x, s.geometry().y) == (260, 280)
    win.scene.undo_stack.undo()
    assert (s.geometry().x, s.geometry().y) == (200, 200)
    win.scene.delete_selected()
    assert s not in win.scene.items()
    win.scene.undo_stack.undo()
    assert s in win.scene.items() and all(c.scene() is win.scene for c in s.childItems())


def test_symbol_scale_and_rotate_with_undo(win):
    s = place_symbol(win, "Resistor", 200, 200)
    win.view.set_tool("select")
    s.setSelected(True)
    settle()
    sel = win.scene.selection
    g0 = s.geometry()
    h = next(x for x in sel._handles if x.index == 2)
    start = h.pos()
    sel.begin_drag(h, start)
    sel.drag(QPointF(start.x() + 100, start.y() + 60), False)
    sel.end_drag()
    assert s.geometry().scale > 1.3
    win.scene.undo_stack.undo()
    assert s.geometry() == g0
    sel.toggle_mode()
    h = sel._handles[1]
    start, centre = h.pos(), sel._box.rect().center()
    v = start - centre
    sel.begin_drag(h, start)
    sel.drag(centre + QPointF(v.y(), -v.x()), False)  # 90° counterclockwise
    sel.end_drag()
    assert s.geometry().angle == pytest.approx(270)
    assert s.geometry().scale == pytest.approx(1)


def test_save_selection_as_symbol_and_place_it(win):
    from ohmplan.gui.items import TextGeom, TextItem
    from ohmplan.gui.serialize import scene_primitives

    win.view.set_tool("select")
    add_wire(win, 100, 100, 300, 100, selected=True)
    add_wire(win, 100, 180, 300, 180, selected=True)
    text = TextItem("R1", QPointF(200, 140), "#d93025", 16)
    win.scene.addItem(text)
    text.setSelected(True)
    settle()
    sym = win.symbol_panel.save_selection("My symbol", "Mine")
    # the insertion point is the middle of the selection (200, 140), so coordinates are relative
    lines = [d for d in sym.items if d["type"] == "line"]
    assert {tuple(d["p1"]) for d in lines} == {(-100, -40), (-100, 40)}
    (t,) = [d for d in sym.items if d["type"] == "text"]
    assert (t["x"], t["y"], t["color"], t["size"]) == (0, 0, "#d93025", 16)
    assert sym.path.exists() and sym.path.parent == win.library.root / "Mine"
    # the new library is created and shown, and the symbol can be placed
    assert win.symbol_panel.current_library == "Mine" and list(win.symbol_panel._rows) == [
        "my symbol"
    ]
    placed = place_symbol(win, "My symbol", 400, 300, library="Mine")
    out = scene_primitives(placed)
    assert {tuple(d["p1"]) for d in out if d["type"] == "line"} == {(300, 260), (300, 340)}
    assert [d["color"] for d in out if d["type"] == "text"] == ["#d93025"]
    assert TextGeom(400, 300, 0, 16) == TextItem.mapped_geometry(
        TextGeom(0, 0, 0, 16), placed.sceneTransform()
    )


def test_save_with_nothing_selected_or_bad_library_raises(win):
    with pytest.raises(SymbolError):
        win.symbol_panel.save_selection("X", "Y")
    add_wire(win, 100, 100, 300, 100, selected=True)
    settle()
    with pytest.raises(SymbolError):
        win.symbol_panel.save_selection("X", "a/b")


def test_saved_symbol_survives_restart(win, tmp_path):
    from ohmplan.io.symbol_library import SymbolLibrary

    win.view.set_tool("select")
    add_wire(win, 100, 100, 300, 100, selected=True)
    settle()
    win.symbol_panel.save_selection("Lasting", "Mine")
    again = SymbolLibrary(tmp_path / "lib")  # a new program, the same folder
    assert again.find("Mine", "Lasting") is not None


def test_rotated_symbol_is_saved_in_its_rotated_form_and_explode_works(win):
    from ohmplan.gui.serialize import scene_primitives

    s = place_symbol(win, "Resistor", 200, 200, rotations=1)  # turned 90° clockwise
    first = scene_primitives(s)[0]
    assert first["p1"] == [200, 160] and first["p2"] == [200, 180]  # (−40,0) → (0,−40)
    win.view.set_tool("select")
    s.setSelected(True)
    assert win.symbol_panel.explode_selected() == 1
    assert s not in win.scene.items()
    parts = top_wires(win)
    assert len(parts) == 6 and all(p.isSelected() for p in parts)
    assert {tuple(p.line().p1().toTuple()) for p in parts} >= {(200, 160), (200, 220)}
    win.scene.undo_stack.undo()  # one step brings the symbol back
    assert s in win.scene.items() and top_wires(win) == []


def test_exploded_symbol_can_be_edited_and_saved_again(win):
    place_symbol(win, "Resistor", 200, 200)
    win.view.set_tool("select")
    (s,) = symbols_on_canvas(win)
    s.setSelected(True)
    win.symbol_panel.explode_selected()
    settle()
    sym = win.symbol_panel.save_selection("Resistor 2", "Mine")
    assert len(sym.items) == 6 and {tuple(d["p1"]) for d in sym.items} >= {(-40, 0), (20, -8)}


def test_text_tool_does_not_edit_text_inside_symbol(win):
    from ohmplan.gui.items import TextItem

    win.library.save("K", "With text", [{"type": "text", "text": "R", "x": 0, "y": 0}])
    win.symbol_panel.reload_libraries()
    place_symbol(win, "With text", 200, 200, library="K")
    win.view.set_tool("text")
    click(win.view, 200, 200)
    assert win.view._text_edit is not None and win.view._text_edit.item is None
    QTest.keyClick(win.view._text_edit.editor, Qt.Key_Escape)
    inner = [i for i in win.scene.items() if isinstance(i, TextItem)]
    assert all(t.isVisible() for t in inner)


def test_import_delete_and_search(win, tmp_path):
    import json

    panel = win.symbol_panel
    good = tmp_path / "good.json"
    good.write_text(
        json.dumps(
            {
                "format": "ohmplan-symbol",
                "version": 1,
                "name": "Bell",
                "items": [{"type": "line", "p1": [0, 0], "p2": [40, 0]}],
            }
        ),
        encoding="utf-8",
    )
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    done, errors = panel.import_paths([good, bad])
    assert [d.name for d in done] == ["Bell"] and len(errors) == 1 and "bad.json" in errors[0]
    assert done[0].library == LIB and len(panel._rows) == 9
    panel.search.setText("BEL")  # search is not case sensitive
    assert visible_symbols(panel) == ["Bell"]
    panel.search.setText("transistor")
    assert visible_symbols(panel) == ["NPN transistor", "PNP transistor"]
    panel.search.setText("zzz")
    assert visible_symbols(panel) == []
    panel.search.setText("")
    assert len(visible_symbols(panel)) == 9
    panel.delete_symbol(done[0], confirm=False)
    assert win.library.find(LIB, "Bell") is None and len(panel._rows) == 8


def test_save_dialog_requires_a_name_and_a_library(win):
    from ohmplan.gui.symbol_panel import SaveSymbolDialog

    d = SaveSymbolDialog(win, win.library, win.library.libraries(), LIB)
    ok = d._ok
    assert not ok.isEnabled()
    d.name.setText("  ")
    assert not ok.isEnabled()
    d.name.setText(" Mine ")
    assert ok.isEnabled() and d.values() == ("Mine", LIB, "")  # no folder
    d.library.setCurrentText("")
    assert not ok.isEnabled()
    d.library.setCurrentText("Brand new")  # typing a new name creates that library on save
    assert ok.isEnabled() and d.values()[1] == "Brand new"


def test_symbols_panel_toggle_and_rendering(win):
    toggle = win.symbol_dock.toggleViewAction()
    assert not toggle.isChecked() and win.symbol_dock.isHidden()  # closed when the program starts
    toggle.trigger()
    assert not win.symbol_dock.isHidden()
    toggle.trigger()
    assert win.symbol_dock.isHidden()
    place_symbol(win, "Capacitor", 200, 200)
    win.view.set_tool("select")
    win.grab()  # drawing must not crash


def test_status_bar_shows_no_hotkey_hints(win):
    assert win.statusBar().currentMessage() == ""
    for key in ("pen", "circle", "semicircle", "curve", "bucket", "text"):
        win.view.set_tool(key)
        settle()
        assert win.statusBar().currentMessage() == ""
    place_symbol(win, "Resistor", 200, 200)
    win.view.set_tool("select")
    symbols_on_canvas(win)[0].setSelected(True)
    settle()
    assert win.statusBar().currentMessage() == ""


# --- circle ---
def circles(win):
    from ohmplan.gui.items import CircleItem

    return [i for i in win.scene.items() if isinstance(i, CircleItem) and i.parentItem() is None]


def ellipses(win):
    from ohmplan.gui.items import EllipseItem

    return [i for i in win.scene.items() if isinstance(i, EllipseItem) and i.parentItem() is None]


def test_ellipse_tool_draws_an_oval_in_a_box_and_undoes(win):
    assert (
        "ellipse" in win._tool_actions and win._tool_actions["ellipse"].shortcut().toString() == "E"
    )
    win.view.set_tool("ellipse")
    click(win.view, 203, 197)  # one corner of the box snaps to (200, 200)
    assert win.view.tools["ellipse"].start == QPointF(200, 200)
    click(win.view, 397, 283)  # opposite corner (400, 280): an oval 200 wide, 80 high
    (e,) = ellipses(win)
    assert e.corners() == ((200, 200), (400, 200), (400, 280), (200, 280))
    b = e.scene_bounds()
    assert (b.left(), b.top(), b.right(), b.bottom()) == pytest.approx((200, 200, 400, 280))
    assert win.view.tools["ellipse"]._preview is None  # the preview is removed
    win.scene.undo_stack.undo()
    assert ellipses(win) == []
    win.scene.undo_stack.redo()
    assert len(ellipses(win)) == 1


def test_ellipse_tool_right_click_returns_to_select_and_empty_box_adds_nothing(win):
    win.view.set_tool("ellipse")
    click(win.view, 200, 200)
    click(win.view, 200, 200)  # same click: an empty box
    click(win.view, 400, 200)  # a box with no height
    assert ellipses(win) == [] and win.view.tools["ellipse"].start is not None
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(300, 300))
    )
    assert win.view.tools["ellipse"].start is None and ellipses(win) == []
    assert win.view.tool is win.view.tools["ellipse"]  # the first right click drops the circle
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(300, 300))
    )
    assert win.view.tool is win.view.tools["select"]  # the second goes back to Select
    assert win._tool_actions["select"].isChecked() and not win._tool_actions["ellipse"].isChecked()
    # also with nothing being drawn: right click in the Ellipse tool goes back to Select
    win.view.set_tool("ellipse")
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(300, 300))
    )
    assert win.view.tool is win.view.tools["select"]
    # Esc only drops the circle, the tool stays
    win.view.set_tool("ellipse")
    click(win.view, 200, 200)
    QTest.keyClick(win.view, Qt.Key_Escape)
    assert win.view.tools["ellipse"].start is None and win.view.tool is win.view.tools["ellipse"]
    QTest.keyClick(win.view, Qt.Key_Escape)  # Esc again: back to Select
    assert win.view.tool is win.view.tools["select"]


def test_ellipse_tool_shift_makes_a_perfect_circle(win):
    win.view.set_tool("ellipse")
    click(win.view, 200, 200)
    hover(win.view, 260, 380)
    QTest.keyPress(win.view, Qt.Key_Shift)  # the preview turns into a circle at once
    preview = win.view.tools["ellipse"]._preview.boundingRect()
    assert preview.width() == pytest.approx(preview.height())
    QTest.keyRelease(win.view, Qt.Key_Shift)
    click(win.view, 260, 380, Qt.ShiftModifier)  # the longer side wins: 180 × 180
    (e,) = ellipses(win)
    assert e.corners() == ((200, 200), (380, 200), (380, 380), (200, 380))
    b = e.scene_bounds()
    assert b.width() == pytest.approx(180) and b.height() == pytest.approx(180)
    assert b.center() == QPointF(290, 290)
    win.view.set_tool("ellipse")
    click(win.view, 600, 400)
    click(win.view, 500, 380, Qt.ShiftModifier)  # up and to the left works too: 100 × 100
    e2 = next(i for i in ellipses(win) if i is not e)
    b = e2.scene_bounds()
    assert (b.left(), b.top(), b.right(), b.bottom()) == pytest.approx((500, 300, 600, 400))


def test_ellipse_uses_pen_style_and_style_controls_change_it(win):
    from ohmplan.gui.style import DASHED

    win.style_controls.apply(color="#d93025", width=4.0, dash=DASHED)
    win.view.set_tool("ellipse")
    click(win.view, 200, 200)
    click(win.view, 300, 300)
    (c,) = ellipses(win)
    assert (c.style.color, c.style.width, c.style.dash) == ("#d93025", 4.0, DASHED)
    win.view.set_tool("select")
    c.setSelected(True)
    win.style_controls.apply(color="#188038")
    assert c.style.color == "#188038"
    win.scene.undo_stack.undo()
    assert c.style.color == "#d93025"


def test_oval_select_by_outline_rotate_fill_save_and_paste(win, tmp_path):
    from PySide6.QtGui import QTransform

    from ohmplan.gui.items import EllipseItem, rect_corners
    from ohmplan.gui.serialize import page_records

    e = EllipseItem(rect_corners(QPointF(200, 200), QPointF(400, 300)))
    win.scene.addItem(e)
    win.view.set_tool("select")
    click(win.view, 300, 250)  # the inside is not part of the oval
    assert not e.isSelected()
    click(win.view, 300, 200)  # the top of the outline
    assert e.isSelected()
    turned = EllipseItem.mapped_geometry(e.geometry(), QTransform().rotate(90))
    b = EllipseItem(turned.pts).scene_bounds()
    assert b.width() == pytest.approx(100) and b.height() == pytest.approx(200)  # stands up
    win.scene.clearSelection()
    win.view.set_tool("bucket")
    click(win.view, 300, 250)  # inside an oval: the oval itself is filled
    assert e.fill_color == win.scene.pen_style.color and fills(win) == []
    win.scene.undo_stack.undo()
    win.view.set_tool("select")
    e.setSelected(True)
    sym = win.symbol_panel.save_selection("Oval", "Shapes")
    assert sym.items[0]["type"] == "ellipse"
    win.copy()
    (e2,) = paste_at(win, QPointF(600, 500))
    # the move is snapped to the grid, so the oval stays on its grid points
    assert isinstance(e2, EllipseItem) and e2.scene_bounds().center() == QPointF(600, 510)
    records = page_records(win.scene)
    win.save_to(tmp_path / "o.cep")
    win.project.load(tmp_path / "o.cep")
    assert page_records(win.scene) == records


def test_circle_select_by_outline_only_move_scale_rotate(win):
    from ohmplan.gui.items import CircleItem

    c = CircleItem(QPointF(400, 300), 100)
    win.scene.addItem(c)
    win.view.set_tool("select")
    click(win.view, 400, 300)  # the inside is not part of the circle
    assert not c.isSelected()
    click(win.view, 500, 300)  # the circle's outline
    assert c.isSelected()
    sel = win.scene.selection
    settle()
    handle = next(h for h in sel._handles if h.index == 2)
    start = handle.pos()
    sel.begin_drag(handle, start)
    sel.drag(QPointF(start.x() + 100, start.y() + 100), False)
    sel.end_drag()
    assert c.radius() > 130  # scaling makes the radius larger
    win.scene.undo_stack.undo()
    assert c.radius() == 100
    # rotation around the middle of the box: a single circle stays in place, same radius
    sel.toggle_mode()
    handle = sel._handles[0]
    start = handle.pos()
    sel.begin_drag(handle, start)
    sel.drag(QPointF(start.x() + 60, start.y() + 40), False)
    sel.end_drag()
    assert (c.center().x(), c.center().y(), c.radius()) == pytest.approx((400, 300, 100), abs=0.01)


def test_circle_in_symbol_save_place_scale_and_explode(win):
    from ohmplan.gui.items import CircleItem, SymbolGeom
    from ohmplan.gui.serialize import scene_primitives

    c = CircleItem(QPointF(300, 300), 40)
    c.setSelected(True)
    win.scene.addItem(c)
    c.setSelected(True)
    sym = win.symbol_panel.save_selection("Circle test", "Shapes")
    (d,) = sym.items
    assert d["type"] == "circle" and d["r"] == 40 and d["c"] == [0, 0]
    win.scene.removeItem(c)
    placed = place_symbol(win, "Circle test", 400, 400, library="Shapes")
    (out,) = scene_primitives(placed)
    assert out["type"] == "circle" and out["c"] == [400, 400] and out["r"] == 40
    placed.set_geometry(SymbolGeom(400, 400, 0, 2.0))
    (out,) = scene_primitives(placed)
    assert out["r"] == pytest.approx(80)  # a circle in a symbol scales with it
    win.view.set_tool("select")
    placed.setSelected(True)
    assert win.symbol_panel.explode_selected() == 1
    (c2,) = circles(win)
    assert c2.radius() == pytest.approx(80)


def test_circle_validation_rejects_bad_values():
    from ohmplan.io.symbol_library import SymbolError, validate_item

    ok = validate_item({"type": "circle", "c": [0, 0], "r": 10})
    assert ok["width"] == 2.0 and ok["color"] == "#1a1a1a"
    for bad in ({"c": [0, 0], "r": 0}, {"c": [0, 0], "r": -5}, {"c": [0], "r": 5}, {"c": [0, 0]}):
        with pytest.raises(SymbolError):
            validate_item({"type": "circle", **bad})


# --- wave (S line) ---
def curves(win):
    from ohmplan.gui.items import CurveItem

    return [i for i in win.scene.items() if isinstance(i, CurveItem) and i.parentItem() is None]


def test_s_curve_goes_through_both_ends_and_crosses_the_chord():
    from ohmplan.gui.items import s_curve

    pts = s_curve(QPointF(0, 0), QPointF(100, 0))
    assert pts[0] == (0, 0) and pts[3] == (100, 0)
    assert pts[1][1] < 0 < pts[2][1]  # first up (y grows down), then down: the ~ shape
    # turned: the same size, just rotated by 90°
    v = s_curve(QPointF(0, 0), QPointF(0, 100))
    assert v[3] == (0, 100) and v[1][0] == pytest.approx(-pts[1][1])


def test_curve_tool_draws_with_style_snaps_and_undoes(win):
    from ohmplan.gui.style import DASHED

    assert win._tool_actions["curve"].shortcut().toString() == "Z"
    win.style_controls.apply(color="#d93025", dash=DASHED)
    win.view.set_tool("curve")
    click(win.view, 203, 197)
    assert win.view.tools["curve"].start == QPointF(200, 200)
    click(win.view, 297, 203)  # horizontal, snaps to the grid
    (c,) = curves(win)
    pts = c.geometry().pts
    assert pts[0] == (200, 200) and pts[3] == (300, 200)
    assert (c.style.color, c.style.dash) == ("#d93025", DASHED)
    assert win.view.tools["curve"]._preview is None
    win.scene.undo_stack.undo()
    assert curves(win) == []


def test_curve_tool_right_click_returns_to_select_and_same_point_adds_nothing(win):
    win.view.set_tool("curve")
    click(win.view, 200, 200)
    click(win.view, 200, 200)
    assert curves(win) == []
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(300, 300))
    )
    assert win.view.tool is win.view.tools["curve"] and win.view.tools["curve"].start is None
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(300, 300))
    )
    assert win.view.tool is win.view.tools["select"] and win._tool_actions["select"].isChecked()


def test_curve_select_style_scale_and_symbol_roundtrip(win):
    from ohmplan.gui.items import CurveItem, SymbolGeom, s_curve
    from ohmplan.gui.serialize import scene_primitives

    c = CurveItem(s_curve(QPointF(300, 300), QPointF(380, 300)))
    win.scene.addItem(c)
    win.view.set_tool("select")
    mid = c.geometry().pts[0]
    click(win.view, 340, 300)  # the middle of the curve lies on the chord
    assert c.isSelected()
    win.style_controls.apply(color="#188038")
    assert c.style.color == "#188038"
    sym = win.symbol_panel.save_selection("Wave test", "Shapes")
    (d,) = sym.items
    assert d["type"] == "curve" and len(d["p"]) == 4 and d["color"] == "#188038"
    win.scene.removeItem(c)
    placed = place_symbol(win, "Wave test", 500, 400, library="Shapes")
    (out,) = scene_primitives(placed)
    assert out["p"][0] == [500 - 40, 400] and out["p"][3] == [500 + 40, 400]
    placed.set_geometry(SymbolGeom(500, 400, 0, 2.0))
    (out,) = scene_primitives(placed)
    assert out["p"][3][0] - out["p"][0][0] == pytest.approx(160)  # scales with the symbol
    assert mid is not None


# --- fill (bucket) ---
def fills(win):
    from ohmplan.gui.items import FillItem

    return [i for i in win.scene.items() if isinstance(i, FillItem) and i.parentItem() is None]


def add_box(win, x1, y1, x2, y2, **kw):
    sides = [(x1, y1, x2, y1), (x2, y1, x2, y2), (x2, y2, x1, y2), (x1, y2, x1, y1)]
    return [add_wire(win, *s, **kw) for s in sides]


def test_bucket_fills_closed_area_below_lines_with_pen_color_and_undo(win):
    _keep = add_box(win, 200, 200, 400, 360)
    assert win._tool_actions["bucket"].shortcut().toString() == "B"
    win.style_controls.apply(color="#d93025")
    win.view.set_tool("bucket")
    click(win.view, 300, 280)
    (f,) = fills(win)
    assert f.color == "#d93025"
    r = f.scene_bounds()
    assert (round(r.left()), round(r.top()), round(r.right()), round(r.bottom())) == (
        200,
        200,
        400,
        360,
    ) or (abs(r.left() - 201) <= 2 and abs(r.right() - 399) <= 2)
    assert f.zValue() < min(w.zValue() for w in _keep)  # the fill is below the lines
    win.scene.undo_stack.undo()
    assert fills(win) == []
    win.scene.undo_stack.redo()
    assert len(fills(win)) == 1


def test_bucket_on_filled_area_only_recolors_it(win):
    _keep = add_box(win, 200, 200, 400, 360)  # (Qt items must keep a reference)
    win.style_controls.apply(color="#d93025")
    win.view.set_tool("bucket")
    click(win.view, 300, 280)
    win.style_controls.apply(color="#1a73e8")
    click(win.view, 320, 300)
    (f,) = fills(win)
    assert f.color == "#1a73e8"
    win.scene.undo_stack.undo()
    assert fills(win)[0].color == "#d93025"


def test_bucket_open_area_shows_message_and_adds_nothing(win):
    for s in [
        (200, 200, 400, 200),
        (400, 200, 400, 360),
        (200, 360, 400, 360),
    ]:  # the left side is missing
        add_wire(win, *s)
    messages = []
    win.view.message.connect(messages.append)
    win.view.set_tool("bucket")
    click(win.view, 300, 280)
    assert fills(win) == [] and messages and "closed" in messages[-1]
    assert win.view.tool is win.view.tools["bucket"]  # the tool stays active


def test_bucket_ring_between_shapes_has_hole_and_inner_shape_fills_separately(win):
    from ohmplan.gui.items import CircleItem

    _keep = add_box(win, 100, 100, 500, 500)
    circle = CircleItem(QPointF(300, 300), 100)
    win.scene.addItem(circle)
    win.view.set_tool("bucket")
    click(win.view, 140, 140)  # between the square and the circle
    (ring,) = fills(win)
    assert len(ring.geometry().polys) == 2  # outer edge and a hole
    assert not ring.shape().contains(QPointF(300, 300))  # the circle inside is not filled
    click(win.view, 300, 300)  # inside the circle: the circle itself is filled (exact)
    assert len(fills(win)) == 1 and circle.fill_color == win.scene.pen_style.color


def test_bucket_dashed_and_curved_borders_still_close_the_area(win):
    from ohmplan.gui.style import DASHED, LineStyle

    for s in [
        (200, 200, 400, 200),
        (400, 200, 400, 360),
        (400, 360, 200, 360),
        (200, 360, 200, 200),
    ]:
        w = add_wire(win, *s)
        w.set_style(
            LineStyle("#1a1a1a", 2.0, DASHED)
        )  # gaps between dashes must not let the fill through
    win.view.set_tool("bucket")
    click(win.view, 300, 280)
    assert len(fills(win)) == 1


def test_bucket_click_on_line_uses_neighbouring_area(win):
    _keep = add_box(win, 200, 200, 400, 360)
    win.view.set_tool("bucket")
    click(win.view, 200, 280)  # right on the left line
    assert len(fills(win)) == 1
    win.scene.undo_stack.undo()
    for x in (199.5, 200.5):  # just outside or just inside: the closed side is filled
        win.view.tools["bucket"].fill_at(win.view, QPointF(x, 280))
        (f,) = fills(win)
        assert f.scene_bounds().left() >= 195
        win.scene.undo_stack.undo()


def test_bucket_right_click_returns_to_select(win):
    win.view.set_tool("bucket")
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(300, 300))
    )
    assert win.view.tool is win.view.tools["select"]


def test_bucket_does_not_count_symbol_ghost_and_uses_symbol_lines(win):
    # lines inside a symbol close an area too
    from ohmplan.gui.items import SymbolGeom, SymbolItem
    from ohmplan.io.symbol_library import parse_symbol

    sides = [([0, 0], [80, 0]), ([80, 0], [80, 80]), ([80, 80], [0, 80]), ([0, 80], [0, 0])]
    d = {"format": "ohmplan-symbol", "version": 1, "name": "Box",
         "items": [{"type": "line", "p1": a, "p2": b} for a, b in sides]}  # fmt: skip
    sym = SymbolItem(parse_symbol(d, "T"), SymbolGeom(300, 300, 0, 1.5))
    win.scene.addItem(sym)
    win.view.set_tool("bucket")
    click(win.view, 340, 340)
    (f,) = fills(win)
    r = f.scene_bounds()
    assert abs(r.left() - 300) <= 2 and abs(r.right() - 420) <= 2  # scaled 1.5×


def test_selected_fill_can_be_recolored_moved_and_deleted(win):
    _keep = add_box(win, 200, 200, 400, 360)
    win.view.set_tool("bucket")
    click(win.view, 300, 280)
    (f,) = fills(win)
    win.view.set_tool("select")
    f.setSelected(True)
    win.style_controls.apply(color="#188038")
    assert f.color == "#188038"
    old = f.scene_bounds()
    win.scene.selection.rebuild_now()
    f.set_geometry(
        f.mapped_geometry(
            f.geometry(), __import__("PySide6.QtGui").QtGui.QTransform.fromTranslate(100, 0)
        )
    )
    assert f.scene_bounds().left() == pytest.approx(old.left() + 100)
    win.scene.delete_selected()
    assert fills(win) == []


def test_fill_in_symbol_save_place_scale_explode(win):
    from ohmplan.gui.items import SymbolGeom
    from ohmplan.gui.serialize import scene_primitives

    _keep = add_box(win, 200, 200, 280, 280, selected=True)
    win.view.set_tool("bucket")
    click(win.view, 240, 240)
    win.view.set_tool("select")
    for it in win.scene.items():
        if it.parentItem() is None:
            it.setSelected(True)
    sym = win.symbol_panel.save_selection("Filled box", "Shapes")
    kinds = sorted(d["type"] for d in sym.items)
    assert kinds == ["fill", "line", "line", "line", "line"]
    placed = place_symbol(win, "Filled box", 600, 400, library="Shapes")
    out = [d for d in scene_primitives(placed) if d["type"] == "fill"]
    xs = [p[0] for p in out[0]["polys"][0]]
    assert 555 <= min(xs) <= 565 and 635 <= max(xs) <= 645
    placed.set_geometry(SymbolGeom(600, 400, 0, 2.0))
    xs = [
        p[0] for p in next(d for d in scene_primitives(placed) if d["type"] == "fill")["polys"][0]
    ]
    assert max(xs) - min(xs) == pytest.approx(2 * 80, abs=6)
    win.view.set_tool("select")
    placed.setSelected(True)
    win.symbol_panel.explode_selected()
    assert len(fills(win)) >= 1


def test_fill_validation_and_unclosed_full_page_is_fast(win):
    import time

    from ohmplan.io.symbol_library import SymbolError, validate_item

    ok = validate_item({"type": "fill", "polys": [[[0, 0], [10, 0], [10, 10]]], "color": "#ff0000"})
    assert ok["color"] == "#ff0000"
    for bad in (
        {"polys": []},
        {"polys": [[[0, 0], [1, 1]]]},
        {"polys": [[[0, 0], [1, 1], "x"]]},
        {},
    ):
        with pytest.raises(SymbolError):
            validate_item({"type": "fill", **bad})
    for bad in ({"p": [[0, 0]] * 3}, {"p": "abc"}, {}):
        with pytest.raises(SymbolError):
            validate_item({"type": "curve", **bad})
    assert (
        validate_item({"type": "curve", "p": [[0, 0], [1, 1], [2, 2], [3, 3]]})["dash"] == "solid"
    )
    start = time.perf_counter()
    win.view.set_tool("bucket")
    click(win.view, 500, 400)  # empty page: not closed
    assert time.perf_counter() - start < 2.0
    assert fills(win) == []


# --- half circle ---
def semicircles(win):
    from ohmplan.gui.items import SemicircleItem

    return [
        i for i in win.scene.items() if isinstance(i, SemicircleItem) and i.parentItem() is None
    ]


def edges(rect):
    return tuple(round(v, 1) for v in (rect.left(), rect.top(), rect.right(), rect.bottom()))


def test_semicircle_arc_is_left_of_p1_to_p2():
    from ohmplan.gui.items import semicircle_ends, semicircle_path

    p1, p2 = semicircle_ends(QPointF(0, 0), 20, 90)  # arc top up
    assert (p1, p2) == (QPointF(-20, 0), QPointF(20, 0))
    assert edges(semicircle_path(p1, p2).boundingRect()) == (-20, -20, 20, 0)
    assert edges(semicircle_path(p2, p1).boundingRect()) == (-20, 0, 20, 20)  # reversed: down
    p1, p2 = semicircle_ends(QPointF(0, 0), 20, 0)  # arc top right
    assert edges(semicircle_path(p1, p2).boundingRect()) == (0, -20, 20, 20)


def test_semicircle_tool_bulges_toward_mouse_snaps_and_undoes(win):
    assert win._tool_actions["semicircle"].shortcut().toString() == "H"
    win.view.set_tool("semicircle")
    click(win.view, 203, 197)  # the center snaps to the grid (200, 200)
    assert win.view.tools["semicircle"].start == QPointF(200, 200)
    click(win.view, 210, 122)  # the mouse is above: arc up, radius 80 (snaps to the grid)
    (s,) = semicircles(win)
    assert (s.center(), s.radius()) == (QPointF(200, 200), 80)
    assert edges(s.scene_bounds()) == (120, 120, 280, 200)
    assert win.view.tools["semicircle"]._preview is None  # the preview is removed
    win.view.set_tool("semicircle")
    click(win.view, 400, 200)
    click(win.view, 395, 263)  # the mouse is below: arc down, radius 60
    s2 = next(i for i in semicircles(win) if i is not s)
    assert edges(s2.scene_bounds()) == (340, 200, 460, 260)
    win.scene.undo_stack.undo()
    assert semicircles(win) == [s]
    win.scene.undo_stack.redo()
    assert len(semicircles(win)) == 2


def test_semicircle_tool_shift_free_angle_zero_radius_and_cancel(win):
    win.view.set_tool("semicircle")
    click(win.view, 200, 200)
    click(win.view, 300, 300, Qt.ShiftModifier)  # Shift: the arc is slanted, toward bottom right
    (s,) = semicircles(win)
    assert s.center() == QPointF(200, 200) and s.radius() == pytest.approx(140, abs=5)
    assert s.abs_angle(s.geometry()) == pytest.approx(315, abs=0.01)
    win.view.set_tool("semicircle")
    click(win.view, 500, 300)
    click(win.view, 500, 300)  # same click: radius 0, nothing is added
    assert len(semicircles(win)) == 1 and win.view.tools["semicircle"].start is not None
    QTest.keyClick(win.view, Qt.Key_Escape)  # Esc cancels, the tool stays
    assert win.view.tools["semicircle"].start is None
    assert win.view.tool is win.view.tools["semicircle"]
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(300, 300))
    )
    assert win.view.tool is win.view.tools["select"]  # right click goes back to Select


def test_semicircle_style_select_by_arc_and_transforms(win):
    from PySide6.QtGui import QTransform

    from ohmplan.gui.items import SemicircleItem
    from ohmplan.gui.style import DASHED

    win.style_controls.apply(color="#d93025", width=4.0, dash=DASHED)
    win.view.set_tool("semicircle")
    click(win.view, 400, 300)
    click(win.view, 400, 200)  # arc up, radius 100
    (s,) = semicircles(win)
    assert (s.style.color, s.style.width, s.style.dash) == ("#d93025", 4.0, DASHED)
    win.view.set_tool("select")
    click(win.view, 400, 260)  # the inside is not part of the half circle
    assert not s.isSelected()
    click(win.view, 400, 200)  # top of the arc
    assert s.isSelected()
    win.style_controls.apply(color="#188038")
    assert s.style.color == "#188038"
    # rotating by 180° turns the arc to the other side; a mirror keeps it on the right side
    g = s.geometry()
    turned = SemicircleItem.mapped_geometry(g, QTransform().rotate(180))
    assert SemicircleItem.abs_angle(turned) == pytest.approx(270)
    mirrored = SemicircleItem.mapped_geometry(g, QTransform.fromScale(-1, 1))
    assert SemicircleItem.abs_angle(mirrored) == pytest.approx(90)
    # resizing with a box handle
    sel = win.scene.selection
    settle()
    handle = next(h for h in sel._handles if h.index == 2)
    start = handle.pos()
    sel.begin_drag(handle, start)
    sel.drag(QPointF(start.x() + 100, start.y() + 100), False)
    sel.end_drag()
    assert s.radius() > 130
    win.scene.undo_stack.undo()
    assert s.radius() == 100


def test_semicircle_in_symbol_save_place_scale_and_explode(win):
    from ohmplan.gui.items import SemicircleItem, SymbolGeom
    from ohmplan.gui.serialize import scene_primitives

    s = SemicircleItem(QPointF(260, 300), QPointF(340, 300))  # arc up
    win.scene.addItem(s)
    s.setSelected(True)
    sym = win.symbol_panel.save_selection("Half circle test", "Shapes")
    (d,) = sym.items
    assert d["type"] == "semicircle" and d["p1"][1] == d["p2"][1]
    assert d["p2"][0] - d["p1"][0] == 80
    win.scene.removeItem(s)
    placed = place_symbol(win, "Half circle test", 400, 400, library="Shapes")
    placed.set_geometry(SymbolGeom(400, 400, 180, 2.0))  # turned and twice as large
    (out,) = scene_primitives(placed)
    assert out["type"] == "semicircle"
    assert abs(out["p1"][0] - out["p2"][0]) == pytest.approx(160)
    win.view.set_tool("select")
    placed.setSelected(True)
    assert win.symbol_panel.explode_selected() == 1
    (s2,) = semicircles(win)
    assert s2.radius() == pytest.approx(80)
    assert SemicircleItem.abs_angle(s2.geometry()) == pytest.approx(270)  # the arc now points down


def test_bucket_fills_area_closed_by_semicircle_and_line(win):
    from ohmplan.gui.items import SemicircleItem

    s = SemicircleItem(QPointF(200, 300), QPointF(400, 300))  # arc up
    win.scene.addItem(s)
    _keep = [s, add_wire(win, 200, 300, 400, 300)]  # the diameter closes the area
    win.view.set_tool("bucket")
    click(win.view, 300, 250)
    (f,) = fills(win)
    r = f.scene_bounds()
    assert abs(r.top() - 200) <= 3 and abs(r.bottom() - 300) <= 3
    assert abs(r.left() - 200) <= 3 and abs(r.right() - 400) <= 3


def test_semicircle_validation_rejects_bad_values():
    from ohmplan.io.symbol_library import SymbolError, validate_item

    ok = validate_item({"type": "semicircle", "p1": [-20, 0], "p2": [20, 0]})
    assert ok["width"] == 2.0 and ok["dash"] == "solid" and ok["p1"] == [-20.0, 0.0]
    for bad in (
        {"p1": [0, 0], "p2": [0, 0]},
        {"p1": [0, 0]},
        {"p1": [0], "p2": [1, 1]},
        {"p1": [0, 0], "p2": [10, 0], "width": 0},
    ):
        with pytest.raises(SymbolError):
            validate_item({"type": "semicircle", **bad})


# --- pages (papers) ---
def page_names(win):
    return [p.name for p in win.project.pages]


def tab_names(win):
    bar = win.page_tabs.bar
    return [bar.tabText(i) for i in range(bar.count())]


def test_new_window_has_one_page_and_no_changes(win):
    assert page_names(win) == tab_names(win) == ["Page 1"]
    assert not win.project.is_modified() and not win.isWindowModified()
    assert win.windowTitle() == "Untitled[*] — OhmPlan"


def test_pages_have_their_own_drawing_and_undo(win):
    first = win.scene
    add_wire(win, 100, 100, 200, 100)
    win.view.set_tool("pen")
    click(win.view, 100, 300)
    click(win.view, 300, 300)
    win.add_page()
    assert page_names(win) == tab_names(win) == ["Page 1", "Page 2"]
    assert win.project.current == 1 and win.page_tabs.bar.currentIndex() == 1
    second = win.scene
    assert second is not first and win.view.scene() is second and wires(second) == []
    assert win.view.tool is win.view.tools["pen"]  # the tool stays when switching pages
    click(win.view, 100, 200)
    click(win.view, 200, 200)
    assert len(wires(second)) == 1 and len(wires(first)) == 2
    undo = win.project.undo_group
    undo.undo()  # undo works on the page shown
    assert wires(second) == [] and len(wires(first)) == 2
    win.page_tabs.bar.setCurrentIndex(0)  # clicking a tab shows that page
    assert win.scene is first and win.view.scene() is first
    undo.undo()
    assert len(wires(first)) == 1


def test_rename_move_and_delete_pages(win):
    win.add_page()
    win.add_page("Wiring")
    assert page_names(win) == ["Page 1", "Page 2", "Wiring"]
    win.project.rename_page(0, "  Power ")
    assert page_names(win) == tab_names(win) == ["Power", "Page 2", "Wiring"]
    with pytest.raises(SymbolError):
        win.project.rename_page(0, "   ")
    add_wire(win, 100, 100, 200, 100)  # on "Wiring", the current page
    win.page_tabs.bar.moveTab(2, 0)  # dragging a tab reorders the pages
    assert page_names(win) == tab_names(win) == ["Wiring", "Power", "Page 2"]
    assert win.project.current_page.name == "Wiring" and len(wires(win.scene)) == 1
    win.delete_page(0, confirm=False)
    assert page_names(win) == tab_names(win) == ["Power", "Page 2"]
    assert win.view.scene() is win.scene and win.page_tabs.bar.currentIndex() == win.project.current
    win.delete_page(0, confirm=False)
    win.delete_page(0, confirm=False)  # the last page is never deleted
    assert page_names(win) == ["Page 2"]
    assert "at least one page" in win.statusBar().currentMessage()


def test_new_page_names_do_not_repeat(win):
    win.add_page()
    win.project.rename_page(0, "Page 3")
    win.add_page()
    assert page_names(win) == ["Page 3", "Page 2", "Page 4"]


def test_pen_style_is_the_same_on_every_page(win):
    win.style_controls.apply(color="#d93025", width=4.0)
    win.add_page()
    assert win.scene.pen_style.color == "#d93025"
    win.style_controls.apply(color="#188038")  # changed on page 2...
    win.page_tabs.bar.setCurrentIndex(0)
    assert win.scene.pen_style.color == "#188038"  # ...is the pen on page 1 too
    add_wire(win, 100, 100, 200, 100, selected=True)
    settle()
    win.style_controls.apply(width=6.0)  # the controls work on the page shown
    assert wires(win.scene)[0].style.width == 6.0


def test_changes_mark_the_project_as_modified(win):
    add = AddItemsCommand(win.scene, [WireItem(QPointF(0, 0), QPointF(40, 0))])
    win.scene.undo_stack.push(add)
    assert win.project.is_modified() and win.isWindowModified()
    win.scene.undo_stack.undo()
    assert not win.project.is_modified()
    win.add_page()  # pages are changes too
    assert win.project.is_modified()


# --- saving and opening projects ---
def test_save_and_open_project_with_all_kinds_of_elements(win, tmp_path):
    from ohmplan.gui.items import (
        CircleItem,
        CurveItem,
        FillItem,
        SemicircleItem,
        SymbolItem,
        TextItem,
        s_curve,
    )
    from ohmplan.gui.serialize import page_records
    from ohmplan.gui.style import DASHED, LineStyle

    _keep = add_box(win, 200, 200, 400, 360)
    win.view.set_tool("bucket")
    click(win.view, 300, 280)
    win.scene.addItem(CircleItem(QPointF(600, 300), 40, LineStyle("#1a73e8", 4.0, DASHED)))
    win.scene.addItem(SemicircleItem(QPointF(560, 500), QPointF(640, 500)))
    win.scene.addItem(CurveItem(s_curve(QPointF(700, 200), QPointF(780, 200))))
    win.scene.addItem(TextItem("R1\nAB", QPointF(800, 500), "#d93025", 24))
    s = place_symbol(win, "Resistor", 300, 600, rotations=1)
    win.project.rename_page(0, "Main")
    win.add_page("Second")
    add_wire(win, 100, 100, 300, 100)
    before = [page_records(p.scene) for p in win.project.pages]
    path = tmp_path / "board"
    assert win.save_to(path)  # the extension is added
    saved = tmp_path / "board.cep"
    assert saved.exists() and win.project.path == saved
    assert not win.project.is_modified() and win.windowTitle() == "board[*] — OhmPlan"

    other = MainWindow(library_dir=tmp_path / "lib")  # a new program
    other.ask_to_save = False
    assert other.open_project(saved)
    assert [p.name for p in other.project.pages] == ["Main", "Second"]
    assert [page_records(p.scene) for p in other.project.pages] == before
    assert other.project.current == 0 and other.view.scene() is other.scene
    kinds = {type(i) for i in other.scene.items() if i.parentItem() is None}
    assert {CircleItem, SemicircleItem, CurveItem, FillItem, TextItem, SymbolItem} <= kinds
    sym = next(i for i in other.scene.items() if isinstance(i, SymbolItem))
    assert sym.geometry() == s.geometry() and sym.definition.name == "Resistor"
    assert not other.project.is_modified()
    other.scene.undo_stack.undo()  # nothing to undo right after opening
    assert not other.project.is_modified()
    other.close()


def test_symbols_in_a_project_survive_deleting_them_from_the_library(win, tmp_path):
    place_symbol(win, "Diode", 300, 300)
    win.save_to(tmp_path / "p.cep")
    win.library.delete_library(LIB)
    win.project.reset()
    win.project.load(tmp_path / "p.cep")
    (s,) = symbols_on_canvas(win)
    assert s.definition.name == "Diode" and len(s.childItems()) == 6


def test_text_being_typed_is_saved(win, tmp_path):
    from ohmplan.gui.serialize import page_records

    win.view.set_tool("text")
    click(win.view, 100, 100)
    QTest.keyClicks(win.view._text_edit.editor, "Hi")
    win.save_to(tmp_path / "t.cep")
    assert [d["text"] for d in page_records(win.scene)] == ["Hi"]


def test_opening_a_bad_file_keeps_the_project(win, tmp_path):
    from ohmplan.io.project_file import ProjectError

    add_wire(win, 100, 100, 200, 100)
    bad = tmp_path / "bad.cep"
    bad.write_text('{"format": "ohmplan-project", "version": 1, "pages": []}')
    with pytest.raises(ProjectError):
        win.project.load(bad)
    assert len(win.project.pages) == 1 and len(wires(win.scene)) == 1
    assert win.view.scene() is win.scene


def test_new_project_starts_empty(win, tmp_path):
    add_wire(win, 100, 100, 200, 100)
    win.add_page()
    win.save_to(tmp_path / "x.cep")
    win.new_project()
    assert page_names(win) == tab_names(win) == ["Page 1"]
    assert wires(win.scene) == [] and win.project.path is None
    assert not win.project.is_modified() and win.view.scene() is win.scene


def test_closing_with_unsaved_changes_asks_first(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    asked = []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: asked.append(a) or QMessageBox.Cancel
    )
    win.ask_to_save = True
    assert win.maybe_save() and asked == []  # nothing changed: no question
    add_wire(win, 100, 100, 200, 100)
    win.scene.undo_stack.push(AddItemsCommand(win.scene, [WireItem(QPointF(0, 0), QPointF(40, 0))]))
    assert not win.maybe_save() and len(asked) == 1  # Cancel keeps the project open
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Discard)
    assert win.maybe_save()
    win.ask_to_save = False  # (the window closes after the real dialog is back)


# --- printing ---
def pdf_page_count(path):
    import re

    return len(re.findall(rb"/Type\s*/Page[^s]", path.read_bytes()))


def test_print_all_pages_or_only_the_current_one(win, tmp_path):
    from PySide6.QtPrintSupport import QPrinter

    from ohmplan.gui.printing import print_pages, setup_printer

    add_wire(win, 100, 100, 600, 100, selected=True)
    win.add_page()
    win.add_page()
    win.view.set_tool("pen")
    click(win.view, 100, 200)  # a line half drawn: its preview is not printed

    printer = QPrinter(QPrinter.HighResolution)
    setup_printer(printer)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "all.pdf"))
    assert win.pages_to_print(printer) == win.project.pages  # default: all pages
    assert print_pages(printer, [p.scene for p in win.pages_to_print(printer)])
    assert pdf_page_count(tmp_path / "all.pdf") == 3

    printer.setOutputFileName(str(tmp_path / "one.pdf"))
    printer.setPrintRange(QPrinter.CurrentPage)
    assert win.pages_to_print(printer) == [win.project.current_page]
    assert print_pages(printer, [p.scene for p in win.pages_to_print(printer)])
    assert pdf_page_count(tmp_path / "one.pdf") == 1

    printer.setPrintRange(QPrinter.PageRange)
    printer.setFromTo(2, 3)
    assert win.pages_to_print(printer) == win.project.pages[1:]

    first = win.project.pages[0].scene
    assert [i.isSelected() for i in wires(first)] == [True]  # the selection comes back
    assert not first.printing


def test_printed_page_has_no_grid(win):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QImage, QPainter

    from ohmplan.gui.printing import render_page
    from ohmplan.gui.title_block import TitleBlock

    win.project.set_title_block(TitleBlock(show=False))
    img = QImage(594, 420, QImage.Format_RGB32)
    img.fill(0)
    p = QPainter(img)
    render_page(p, win.scene, QRect(0, 0, 594, 420).toRectF())
    p.end()
    colors = {img.pixel(x, y) for x in range(0, 594, 7) for y in range(0, 420, 7)}
    assert colors == {0xFFFFFFFF}  # an empty page prints white: no grid dots, no border


# --- copy and paste ---
def paste_at(win, point):
    """Ctrl+V, one click at `point` (scene), then Esc. Returns what was placed."""
    win.paste(at=point)
    tool = win.view.tools["paste"]
    if win.view.tool is not tool:
        return []
    items = tool.place(win.view, point)
    QTest.keyClick(win.view, Qt.Key_Escape)
    return items


def test_copy_paste_at_the_mouse_keeps_style_and_snaps(win):
    from ohmplan.gui.items import CircleItem, TextItem
    from ohmplan.gui.style import DASHED, LineStyle

    a = add_wire(win, 100, 100, 200, 100, selected=True)
    c = CircleItem(QPointF(150, 160), 40, LineStyle("#d93025", 4.0, DASHED))
    win.scene.addItem(c)
    c.setSelected(True)
    other = add_wire(win, 600, 600, 700, 600)  # not selected: not copied
    assert win.copy() == 2
    pasted = paste_at(win, QPointF(413, 488))
    assert len(pasted) == 2 and not a.isSelected()
    (w2,) = [i for i in pasted if isinstance(i, WireItem)]
    (c2,) = [i for i in pasted if isinstance(i, CircleItem)]
    # the middle of the copied group, on the grid (160, 160), went to the mouse's grid point
    # (410, 490): everything moved by (250, 330)
    assert w2.line() == QLineF(350, 430, 450, 430)
    assert (c2.center(), c2.radius()) == (QPointF(400, 490), 40)
    assert (c2.style.color, c2.style.width, c2.style.dash) == ("#d93025", 4.0, DASHED)
    assert len(wires(win.scene)) == 3 and other in wires(win.scene)
    win.scene.undo_stack.undo()  # paste is one undo step
    assert len(wires(win.scene)) == 2 and c2 not in win.scene.items()
    assert not any(isinstance(i, TextItem) for i in win.scene.items())


def test_paste_follows_the_mouse_and_places_until_right_click(win):
    from ohmplan.gui.serialize import page_records

    add_wire(win, 100, 100, 200, 100, selected=True)
    win.copy()
    QTest.keyClick(win.view, Qt.Key_V, Qt.ControlModifier)  # Ctrl+V places nothing yet...
    tool = win.view.tools["paste"]
    assert win.view.tool is tool and len(page_records(win.scene)) == 1
    hover(win.view, 403, 297)
    ghost = tool._ghost
    assert ghost is not None and ghost.pos() == QPointF(400, 300)  # ...a copy follows the mouse
    assert ghost.opacity() < 1
    assert len(page_records(win.scene)) == 1  # the moving copy is not part of the drawing
    for x in (300, 500, 700):  # every click places one more copy
        click(win.view, x, 400)
    lines = [w.line() for w in wires(win.scene) if w.parentItem() is None]
    assert QLineF(240, 400, 340, 400) in lines and QLineF(640, 400, 740, 400) in lines
    assert len(page_records(win.scene)) == 4
    win.scene.undo_stack.undo()  # each copy is its own undo step
    assert len(page_records(win.scene)) == 3
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(500, 500))
    )
    assert win.view.tool is win.view.tools["select"] and tool._ghost is None
    assert len(page_records(win.scene)) == 3


def test_paste_r_turns_the_copy(win):
    add_wire(win, 100, 100, 200, 100, selected=True)
    win.copy()
    win.paste(at=QPointF(400, 400))
    QTest.keyClick(win.view, Qt.Key_R)
    (p,) = win.view.tools["paste"].place(win.view, QPointF(400, 400))
    # upright now, turned around the copy's middle on the grid (160, 100), which is at the mouse
    assert p.line() == QLineF(400, 340, 400, 440)
    QTest.keyClick(win.view, Qt.Key_Escape)


def test_paste_with_the_mouse_off_the_drawing_waits_for_it(win, monkeypatch):
    monkeypatch.setattr(win, "_mouse_on_drawing", lambda: None)
    add_wire(win, 100, 100, 200, 100, selected=True)
    win.copy()
    win.paste()
    tool = win.view.tools["paste"]
    assert win.view.tool is tool and tool._ghost is None
    hover(win.view, 300, 300)
    assert tool._ghost is not None


def test_cut_and_paste_to_another_page_with_symbols_text_and_fill(win):
    from ohmplan.gui.items import FillItem, SemicircleItem, TextItem

    _keep = add_box(win, 200, 200, 400, 360)
    win.view.set_tool("bucket")
    click(win.view, 300, 280)
    place_symbol(win, "Diode", 600, 300, rotations=1)
    t = TextItem("R1", QPointF(300, 400), "#188038", 24)
    win.scene.addItem(t)
    half = SemicircleItem(QPointF(500, 500), QPointF(560, 500))
    win.scene.addItem(half)
    win.view.set_tool("select")
    win.select_all()
    assert len(win.scene.selectedItems()) == 8  # 4 lines, fill, symbol, text, half circle
    first = win.scene
    assert win.cut() == 8
    assert [i for i in first.items() if i.parentItem() is None] == []
    win.add_page()
    pasted = paste_at(win, QPointF(400, 300))
    kinds = {type(i).__name__ for i in pasted}
    assert kinds == {"WireItem", "FillItem", "SymbolItem", "TextItem", "SemicircleItem"}
    sym = next(i for i in pasted if type(i).__name__ == "SymbolItem")
    assert sym.definition.name == "Diode" and sym.geometry().angle == 90
    assert next(i for i in pasted if isinstance(i, TextItem)).color == "#188038"
    fill = next(i for i in pasted if isinstance(i, FillItem))
    assert fill.zValue() < 0  # the fill stays below the lines
    first.undo_stack.undo()  # undoing the cut on page 1 brings everything back there
    assert len([i for i in first.items() if i.parentItem() is None]) == 8


def test_copy_with_nothing_selected_keeps_the_clipboard(win):
    add_wire(win, 100, 100, 200, 100, selected=True)
    win.copy()
    win.scene.clearSelection()
    assert win.copy() == 0 and win.cut() == 0
    assert len(paste_at(win, QPointF(400, 400))) == 1


def test_paste_ignores_foreign_or_broken_clipboard(win):
    from PySide6.QtCore import QMimeData
    from PySide6.QtGui import QGuiApplication

    from ohmplan.gui.clipboard import MIME_TYPE

    QGuiApplication.clipboard().setText("just some text")
    assert paste_at(win, QPointF(400, 400)) == []
    assert win.view.tool is win.view.tools["select"]  # nothing to paste: nothing starts
    mime = QMimeData()
    mime.setData(
        MIME_TYPE, b'{"format": "ohmplan-clipboard", "version": 1, "items": [{"type": "x"}]}'
    )
    QGuiApplication.clipboard().setMimeData(mime)
    assert paste_at(win, QPointF(400, 400)) == []
    assert [i for i in win.scene.items() if i.parentItem() is None] == []


def test_paste_replaces_symbol_placing_and_ends_in_select(win):
    add_wire(win, 100, 100, 200, 100, selected=True)
    win.copy()
    win.symbol_panel.activate(win.symbol_panel._rows["resistor"])
    hover(win.view, 500, 500)
    assert win.view.tools["symbol"]._ghost is not None
    assert len(paste_at(win, QPointF(300, 300))) == 1
    assert win.view.tools["symbol"]._ghost is None
    assert win.view.tool is win.view.tools["select"]
    win.select_all()
    assert len(win.scene.selectedItems()) == 2  # the two lines; no ghosts


def test_edit_menu_has_the_usual_shortcuts(win):
    edit = next(a.menu() for a in win.menuBar().actions() if a.text() == "&Edit")
    keys = {a.text(): a.shortcut().toString() for a in edit.actions() if a.text()}
    assert keys["Cu&t"] == "Ctrl+X" and keys["&Copy"] == "Ctrl+C"
    assert keys["&Paste"] == "Ctrl+V" and keys["Select &all"] == "Ctrl+A"
    assert [a.text() for a in win.menuBar().actions()] == [
        "&File",
        "&Edit",
        "&Page",
        "&Title block",
        "&Options",
        "&Help",
    ]


# --- rectangle ---
def rects(win):
    from ohmplan.gui.items import RectItem

    return [i for i in win.scene.items() if isinstance(i, RectItem) and i.parentItem() is None]


def test_rect_tool_draws_snaps_and_undoes(win):
    assert win._tool_actions["rect"].shortcut().toString() == "Q"
    win.view.set_tool("rect")
    click(win.view, 303, 197)  # first corner snaps to (300, 200)
    assert win.view.tools["rect"].start == QPointF(300, 200)
    click(win.view, 118, 282)  # opposite corner (120, 280), up-left is fine too
    (r,) = rects(win)
    assert r.corners() == ((120, 200), (300, 200), (300, 280), (120, 280))
    assert win.view.tools["rect"]._preview is None and win.view.tools["rect"].start is None
    win.scene.undo_stack.undo()
    assert rects(win) == []


def test_rect_tool_shift_makes_a_square(win):
    win.view.set_tool("rect")
    click(win.view, 200, 200)
    click(win.view, 260, 340, Qt.ShiftModifier)  # the longer side wins: 140 × 140
    (r,) = rects(win)
    assert r.corners() == ((200, 200), (340, 200), (340, 340), (200, 340))


def test_rect_tool_flat_rectangle_adds_nothing_and_right_click_selects(win):
    win.view.set_tool("rect")
    click(win.view, 200, 200)
    click(win.view, 400, 200)  # zero height
    assert rects(win) == [] and win.view.tools["rect"].start is not None
    QTest.keyClick(win.view, Qt.Key_Escape)
    assert win.view.tools["rect"].start is None and win.view.tool is win.view.tools["rect"]
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(300, 300))
    )
    assert win.view.tool is win.view.tools["select"]


def test_rect_style_select_by_outline_rotate_and_fill(win):
    from PySide6.QtGui import QTransform

    from ohmplan.gui.items import RectItem
    from ohmplan.gui.style import DASHED

    win.style_controls.apply(color="#d93025", width=4.0, dash=DASHED)
    win.view.set_tool("rect")
    click(win.view, 200, 200)
    click(win.view, 400, 320)
    (r,) = rects(win)
    assert (r.style.color, r.style.width, r.style.dash) == ("#d93025", 4.0, DASHED)
    win.view.set_tool("select")
    click(win.view, 300, 260)  # the inside is not part of the rectangle
    assert not r.isSelected()
    click(win.view, 300, 200)  # the top side
    assert r.isSelected()
    win.style_controls.apply(color="#188038")
    assert r.style.color == "#188038"
    turned = RectItem.mapped_geometry(r.geometry(), QTransform().rotate(90))
    assert RectItem.abs_angle(turned) % 90 == pytest.approx(0)
    win.scene.clearSelection()
    win.view.set_tool("bucket")
    click(win.view, 300, 260)  # inside a rectangle: the rectangle itself is filled
    assert r.fill_color == win.scene.pen_style.color and fills(win) == []


def test_rect_in_symbol_project_and_clipboard(win, tmp_path):
    from ohmplan.gui.items import RectItem, SymbolGeom, rect_corners
    from ohmplan.gui.serialize import page_records, scene_primitives

    r = RectItem(rect_corners(QPointF(260, 280), QPointF(340, 320)))
    win.scene.addItem(r)
    r.setSelected(True)
    sym = win.symbol_panel.save_selection("Box", "Shapes")
    (d,) = sym.items
    assert d["type"] == "rect" and d["p"][0] == [-40, -20] and d["p"][2] == [40, 20]
    placed = place_symbol(win, "Box", 400, 400, library="Shapes")
    placed.set_geometry(SymbolGeom(400, 400, 90, 2.0))
    (out,) = scene_primitives(placed)
    xs = [p[0] for p in out["p"]]
    assert max(xs) - min(xs) == pytest.approx(80)  # turned by 90°: the 40-high side is now wide, ×2
    win.scene.clearSelection()
    r.setSelected(True)
    win.copy()
    (r2,) = paste_at(win, QPointF(600, 500))
    assert isinstance(r2, RectItem) and r2.scene_bounds().center() == QPointF(600, 500)
    win.save_to(tmp_path / "r.cep")
    records = page_records(win.scene)
    win.project.load(tmp_path / "r.cep")
    assert page_records(win.scene) == records


def test_rect_validation():
    from ohmplan.io.symbol_library import SymbolError, validate_item

    ok = validate_item({"type": "rect", "p": [[0, 0], [10, 0], [10, 5], [0, 5]]})
    assert ok["width"] == 2.0 and ok["p"][2] == [10.0, 5.0]
    for bad in ([[0, 0], [10, 0], [10, 5]], [[0, 0], [0, 0], [5, 5], [5, 5]], "no"):
        with pytest.raises(SymbolError):
            validate_item({"type": "rect", "p": bad})


# --- F: fill a closed shape ---
def test_f_fills_the_shape_just_drawn_with_the_current_color(win):
    from PySide6.QtGui import QAction

    from ohmplan.gui.items import RectItem

    assert not any(a.text() == "Whole page" for a in win.findChildren(QAction))
    win.style_controls.apply(color="#d93025")
    win.view.set_tool("rect")
    click(win.view, 200, 200)
    click(win.view, 400, 320)
    (r,) = rects(win)
    QTest.keyClick(win.view, Qt.Key_F)
    assert r.fill_color == "#d93025" and isinstance(r, RectItem)
    win.view.set_tool("select")
    click(win.view, 300, 260)  # a filled shape can be picked by its inside
    assert r.isSelected()
    win.scene.undo_stack.undo()
    assert r.fill_color is None


def test_f_fills_selected_circles_and_ovals_and_shift_f_removes(win, tmp_path):
    from ohmplan.gui.items import CircleItem, EllipseItem, rect_corners
    from ohmplan.gui.serialize import page_records

    old = CircleItem(QPointF(500, 400), 60)  # a circle from an older file
    oval = EllipseItem(rect_corners(QPointF(100, 100), QPointF(300, 200)))
    line = add_wire(win, 100, 500, 300, 500)
    for i in (old, oval):
        win.scene.addItem(i)
        i.setSelected(True)
    line.setSelected(True)  # lines are skipped
    win.style_controls.apply(color="#1a73e8")
    assert win.fill_shapes() == 2
    assert old.fill_color == oval.fill_color == "#1a73e8"
    records = page_records(win.scene)
    assert sum(1 for d in records if d.get("fill") == "#1a73e8") == 2
    win.copy()
    pasted = paste_at(win, QPointF(600, 600))
    assert {i.fill_color for i in pasted if hasattr(i, "fill_color")} == {"#1a73e8"}
    win.scene.undo_stack.undo()
    win.save_to(tmp_path / "f.cep")
    win.project.load(tmp_path / "f.cep")
    assert page_records(win.scene) == records
    win.select_all()
    QTest.keyClick(win.view, Qt.Key_F, Qt.ShiftModifier)
    assert all(d.get("fill") is None for d in page_records(win.scene))


def test_f_with_nothing_to_fill_says_so(win):
    add_wire(win, 100, 100, 200, 100, selected=True)
    assert win.fill_shapes() == 0
    win.scene.clearSelection()
    assert win.fill_shapes() == 0
    assert "closed shape" in win.statusBar().currentMessage()


def test_filled_shape_in_a_symbol(win):
    from ohmplan.gui.items import RectItem, rect_corners

    r = RectItem(rect_corners(QPointF(260, 280), QPointF(340, 320)), fill="#188038")
    win.scene.addItem(r)
    r.setSelected(True)
    sym = win.symbol_panel.save_selection("Block", "Shapes")
    assert sym.items[0]["fill"] == "#188038"
    placed = place_symbol(win, "Block", 400, 400, library="Shapes")
    win.scene.clearSelection()
    placed.setSelected(True)
    win.symbol_panel.explode_selected()
    (r2,) = [i for i in rects(win) if i is not r]
    assert r2.fill_color == "#188038"


# --- the panel on the left and the Shapes button ---
def toolbar_texts(win):
    from PySide6.QtWidgets import QToolBar

    (bar,) = win.findChildren(QToolBar)
    return [a.text() for a in bar.actions() if a.text()]


def test_toolbar_has_one_shapes_button_and_no_style_buttons(win):
    texts = toolbar_texts(win)
    assert "Shapes" in texts
    for gone in ("Circle", "Half circle", "Rectangle", "Wave", "Triangle", "Arrow"):
        assert gone not in texts
    assert set(win.side_panel.shape_buttons) == {
        "circle",
        "ellipse",
        "semicircle",
        "halfellipse",
        "arc",
        "rect",
        "triangle",
        "diamond",
        "hexagon",
        "cross",
        "curve",
        "arrow",
    }
    QTest.keyClick(win.view, Qt.Key_K)  # the old keys still pick the shapes
    assert win.view.tool is win.view.tools["circle"]
    assert win._shapes_action.isChecked()


def test_shapes_button_opens_the_list_and_remembers_the_shape(win):
    panel = win.side_panel
    assert panel.shapes_box.isHidden() and win.style_controls.isHidden()  # Select, nothing picked
    win._shapes_action.trigger()
    assert win.view.tool is win.view.tools["rect"]  # the first time: rectangle
    assert not panel.shapes_box.isHidden() and not win.style_controls.isHidden()
    panel.shape_buttons["hexagon"].click()
    assert win.view.tool is win.view.tools["hexagon"]
    assert win._tool_actions["hexagon"].isChecked() and win._shapes_action.isChecked()
    win.view.set_tool("select")
    assert panel.shapes_box.isHidden() and not win._shapes_action.isChecked()
    win._shapes_action.trigger()
    assert win.view.tool is win.view.tools["hexagon"]  # the last shape used


def test_panel_shows_line_options_for_pen_and_selected_lines(win):
    from ohmplan.gui.style import DASHED

    sc = win.style_controls
    win.view.set_tool("pen")
    assert (
        not sc.isHidden() and not sc.width_box.isHidden() and win.side_panel.shapes_box.isHidden()
    )
    win.view.set_tool("select")
    assert sc.isHidden()
    w = add_wire(win, 100, 100, 300, 100)
    win.view.set_tool("select")
    click(win.view, 200, 100)  # clicking a line opens its options
    assert w.isSelected() and not sc.isHidden() and not sc.dash_box.isHidden()
    thick = max(sc._width_buttons)
    sc._width_buttons[thick].click()
    sc._dash_buttons[DASHED].click()
    sc._color_buttons["#188038"].click()
    assert (w.style.width, w.style.dash, w.style.color) == (thick, DASHED, "#188038")
    assert sc._width_buttons[thick].isChecked() and sc._dash_buttons[DASHED].isChecked()
    win.scene.clearSelection()
    assert sc.isHidden()


def test_panel_shows_only_color_for_text_and_fill(win):
    from ohmplan.gui.items import TextItem

    sc = win.style_controls
    win.view.set_tool("bucket")
    assert not sc.isHidden() and sc.width_box.isHidden() and sc.color_title.text() == "Color"
    win.view.set_tool("select")
    t = TextItem("R1", QPointF(300, 300), "#1a1a1a", 24)
    win.scene.addItem(t)
    t.setSelected(True)
    assert not sc.isHidden() and sc.dash_box.isHidden()
    sc._color_buttons["#d93025"].click()
    assert t.color == "#d93025"
    add_wire(win, 100, 100, 300, 100, selected=True)  # a line too: all options again
    assert not sc.width_box.isHidden()


def test_panel_does_not_move_the_drawing(win):
    before = win.view.viewport().mapToGlobal(win.view.mapFromScene(QPointF(500, 400)))
    win._shapes_action.trigger()
    win.view.set_tool("select")
    add_wire(win, 100, 100, 300, 100, selected=True)
    settle()
    after = win.view.viewport().mapToGlobal(win.view.mapFromScene(QPointF(500, 400)))
    assert before == after


# --- triangle, diamond, hexagon, arrow ---
def test_new_box_shapes_draw_fill_save_and_paste(win, tmp_path):
    from ohmplan.gui.items import DiamondItem, HexagonItem, TriangleItem
    from ohmplan.gui.serialize import page_records

    made = {}
    for key, cls, x in (
        ("triangle", TriangleItem, 100),
        ("diamond", DiamondItem, 300),
        ("hexagon", HexagonItem, 500),
    ):
        win.view.set_tool(key)
        click(win.view, x, 100)
        click(win.view, x + 120, 220)
        (item,) = [i for i in win.scene.items() if type(i) is cls]
        assert item.scene_bounds() == QRectF(x, 100, 120, 120)
        made[key] = item
    QTest.keyClick(win.view, Qt.Key_F)  # fills the hexagon just drawn
    assert made["hexagon"].fill_color is not None
    tri = made["triangle"]
    win.view.set_tool("select")
    click(win.view, 160, 105)  # the top corner of the triangle is empty space...
    click(win.view, 160, 220)  # ...its bottom side is the outline
    assert tri.isSelected()
    win.view.set_tool("bucket")
    win.scene.clearSelection()
    click(win.view, 160, 190)  # the fill tool fills the triangle itself
    assert tri.fill_color is not None and fills(win) == []
    records = page_records(win.scene)
    assert {d["type"] for d in records} >= {"triangle", "diamond", "hexagon"}
    win.save_to(tmp_path / "s.cep")
    win.project.load(tmp_path / "s.cep")
    assert page_records(win.scene) == records
    win.select_all()
    win.copy()
    pasted = paste_at(win, QPointF(600, 500))
    assert len(pasted) == 3  # the fills are part of the shapes
    assert sum(i.fill_color is not None for i in pasted) == 2  # triangle and hexagon


def test_arrow_tool_draws_an_arrow_that_never_merges(win, tmp_path):
    from ohmplan.gui.items import ArrowItem
    from ohmplan.gui.serialize import page_records

    win.view.set_tool("arrow")
    click(win.view, 100, 300)
    click(win.view, 300, 320)  # snaps to horizontal, like the wave
    (a,) = [i for i in win.scene.items() if isinstance(i, ArrowItem) and i.opacity() == 1]
    assert a.line() == QLineF(100, 300, 300, 300)
    win.view.set_tool("pen")
    click(win.view, 300, 300)
    click(win.view, 500, 300)  # a plain line continuing the arrow stays separate
    QTest.keyClick(win.view, Qt.Key_Escape)
    assert a.scene() is win.scene and a.line() == QLineF(100, 300, 300, 300)
    (d,) = [d for d in page_records(win.scene) if d["type"] == "arrow"]
    assert d["p2"] == [300, 300]
    win.save_to(tmp_path / "a.cep")
    win.project.load(tmp_path / "a.cep")
    assert sum(isinstance(i, ArrowItem) for i in win.scene.items()) == 1


def test_new_shape_validation():
    from ohmplan.io.symbol_library import SymbolError, validate_item

    for kind in ("triangle", "diamond", "hexagon"):
        ok = validate_item(
            {"type": kind, "p": [[0, 0], [10, 0], [10, 5], [0, 5]], "fill": "#d93025"}
        )
        assert ok["type"] == kind and ok["fill"] == "#d93025"
    assert validate_item({"type": "arrow", "p1": [0, 0], "p2": [10, 0]})["type"] == "arrow"
    with pytest.raises(SymbolError):
        validate_item({"type": "arrow", "p1": [0, 0], "p2": [0, 0]})


# --- the panel hides when empty; two-color dashes and dots ---
def test_panel_hides_when_empty_and_is_full_height_on_the_right(win):
    panel = win.side_panel
    assert panel.isHidden()  # Select tool, nothing selected
    view_width = win.view.width()
    win.view.set_tool("pen")
    assert not panel.isHidden() and panel.parent() is win.view
    assert win.view.width() == view_width  # the drawing keeps its full width
    area = win.view.viewport().geometry()
    g = panel.geometry()
    assert (g.right(), g.top(), g.height()) == (area.right(), area.top(), area.height())
    assert g.width() == 230
    win._shapes_action.trigger()
    assert panel.geometry() == g  # the same size with the shape list in it
    win.resize(win.width() + 100, win.height() + 80)  # follows the window
    settle()
    area = win.view.viewport().geometry()
    assert (panel.geometry().right(), panel.height()) == (area.right(), area.height())
    win.view.set_tool("select")
    assert panel.isHidden()
    add_wire(win, 100, 100, 300, 100, selected=True)
    assert not panel.isHidden()
    win.scene.clearSelection()
    assert panel.isHidden()


def test_dashed_and_dotted_have_two_color_variants(win):
    from ohmplan.gui.style import DASHED, DASHED2, DOTTED2, STRIPED

    sc = win.style_controls
    w = add_wire(win, 100, 100, 400, 100, selected=True)
    sc.apply(dash=DASHED)
    assert sc.color2_box.isHidden()  # plain dashes: no second color
    for dash in (DASHED2, DOTTED2, STRIPED):
        sc._dash_buttons[dash].click()
        assert w.style.dash == dash and not sc.color2_box.isHidden()
    sc._dash_buttons[DASHED2].click()
    sc._color_buttons["#d93025"].click()
    sc._color2_buttons["#1a73e8"].click()
    assert (w.style.color, w.style.color2) == ("#d93025", "#1a73e8")
    win.scene.clearSelection()
    colors = render_colors(win.scene, QRectF(90, 90, 320, 20))
    assert "#d93025" in colors and "#1a73e8" in colors  # red dashes, blue gaps


@pytest.mark.parametrize("dash", ["dashed2", "dotted2", "striped"])
def test_two_color_lines_work_on_every_shape(win, dash):
    from ohmplan.gui.items import (
        ArrowItem,
        CircleItem,
        CurveItem,
        DiamondItem,
        EllipseItem,
        HexagonItem,
        RectItem,
        SemicircleItem,
        TriangleItem,
        WireItem,
        rect_corners,
        s_curve,
    )
    from ohmplan.gui.style import LineStyle

    st = LineStyle("#d93025", 6.0, dash, "#1a73e8")
    box = rect_corners(QPointF(0, 0), QPointF(160, 120))
    shapes = [
        WireItem(QPointF(0, 60), QPointF(160, 60), st),
        ArrowItem(QPointF(0, 60), QPointF(160, 60), st),
        CircleItem(QPointF(80, 60), 50, st),
        SemicircleItem(QPointF(0, 100), QPointF(160, 100), st),
        CurveItem(s_curve(QPointF(0, 60), QPointF(160, 60)), st),
        *(cls(box, st) for cls in (RectItem, EllipseItem, TriangleItem, DiamondItem, HexagonItem)),
    ]
    for n, item in enumerate(shapes):
        win.scene.addItem(item)
        colors = render_colors(win.scene, QRectF(-20, -60, 200, 200))
        assert "#d93025" in colors and "#1a73e8" in colors, type(item).__name__
        win.scene.removeItem(item)


def test_two_color_dashes_are_saved_and_checked(win, tmp_path):
    from ohmplan.gui.items import RectItem, rect_corners
    from ohmplan.gui.serialize import page_records
    from ohmplan.gui.style import LineStyle
    from ohmplan.io.symbol_library import SymbolError, validate_item

    r = RectItem(rect_corners(QPointF(100, 100), QPointF(300, 200)), LineStyle(dash="dotted2"))
    win.scene.addItem(r)
    records = page_records(win.scene)
    assert records[0]["dash"] == "dotted2"
    win.save_to(tmp_path / "d.cep")
    win.project.load(tmp_path / "d.cep")
    assert page_records(win.scene) == records
    assert validate_item({"type": "line", "p1": [0, 0], "p2": [9, 0], "dash": "dashed2"})
    with pytest.raises(SymbolError):
        validate_item({"type": "line", "p1": [0, 0], "p2": [9, 0], "dash": "wavy"})


def test_page_tabs_are_bigger_and_the_current_one_has_a_bar(win):
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QTabBar

    bar = win.page_tabs.bar
    win.add_page()
    assert bar.tabSizeHint(0).height() >= QTabBar().tabSizeHint(0).height() + 14
    assert bar.font().pointSizeF() > QTabBar().font().pointSizeF()
    for ink in ("#000000", "#ffffff"):  # light mode: black bar; dark mode: white bar
        pal = bar.palette()
        pal.setColor(QPalette.WindowText, QColor(ink))
        bar.setPalette(pal)
        for current in (0, 1):
            win.project.set_current(current)
            img = bar.grab().toImage()
            for index in (0, 1):
                r = bar.tabRect(index)
                bottom = min(r.bottom(), bar.height() - 1)
                color = QColor(img.pixel(r.center().x(), bottom)).name()
                top = QColor(img.pixel(r.center().x(), bottom - 3)).name()
                assert (top == ink) == (index == current)  # the whole bar thickness shows
                assert (color == ink) == (index == current)


def test_tab_close_button_asks_first_and_hides_on_the_last_page(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QTabBar

    bar = win.page_tabs.bar
    assert bar.tabButton(0, QTabBar.RightSide) is None  # one page: no ×
    win.add_page()
    win.add_page()
    assert bar.tabSizeHint(0).width() >= 150  # wider tabs
    asked = []
    answer = [QMessageBox.No]
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or answer[0])
    close = bar.tabButton(1, QTabBar.RightSide)
    close.click()  # an empty page: it still asks
    assert asked == ['Delete the page "Page 2"?'] and len(win.project.pages) == 3
    answer[0] = QMessageBox.Yes
    bar.tabButton(1, QTabBar.RightSide).click()
    assert [p.name for p in win.project.pages] == ["Page 1", "Page 3"]
    win.project.set_current(1)
    add_wire(win, 100, 100, 200, 100)
    bar.tabButton(1, QTabBar.RightSide).click()  # a page with a drawing: the stronger warning
    assert "cannot be undone" in asked[-1] and [p.name for p in win.project.pages] == ["Page 1"]
    assert bar.tabButton(0, QTabBar.RightSide) is None


def test_tab_close_button_follows_dragged_tabs(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox, QTabBar

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    win.add_page()
    win.add_page()
    third = win.page_tabs.bar.tabButton(2, QTabBar.RightSide)
    win.page_tabs.bar.moveTab(2, 0)  # "Page 3" dragged to the front, its × goes with it
    assert win.page_tabs.bar.tabButton(0, QTabBar.RightSide) is third
    third.click()
    assert [p.name for p in win.project.pages] == ["Page 1", "Page 2"]


def test_toolbar_is_bigger_and_centered(win):
    bar = win.toolbar
    assert bar.iconSize().width() >= 34
    actions = [a for a in bar.actions() if a.text()]
    buttons = [bar.widgetForAction(a) for a in actions if a not in win._file_buttons]
    left = min(b.geometry().left() for b in buttons)
    right = bar.width() - max(b.geometry().right() for b in buttons)
    assert abs(left - right) <= 12  # the same space on both sides


def test_save_print_and_parts_are_on_the_left(win, monkeypatch):
    called = []
    for name in ("save_as_dialog", "print_dialog", "parts_dialog"):
        monkeypatch.setattr(type(win), name, lambda _self, n=name: called.append(n))
    win._build_menus()  # (the first ones hold the real functions)
    win._build_toolbar()
    settle()
    bar = win.toolbar
    first = [a for a in bar.actions() if a.text()][:3]
    assert first == win._file_buttons
    buttons = [bar.widgetForAction(a) for a in first]
    assert buttons[0].geometry().left() < 20
    for button in buttons:
        assert not button.icon().isNull() and button.toolTip()
        button.click()
    assert called == ["save_as_dialog", "print_dialog", "parts_dialog"]


def test_dialogs_put_yes_on_the_left(app):
    """GNOME-style desktops (also Xfce, as on MX Linux) put Yes on the right; the program
    moves it to the left."""
    from PySide6.QtWidgets import QDialogButtonBox, QMessageBox, QProxyStyle, QStyle

    from ohmplan.gui.button_order import use_yes_first

    class LinuxDesktop(QProxyStyle):  # what the user's desktop asks for
        def styleHint(self, hint, option=None, widget=None, data=None):
            if hint == QStyle.SH_DialogButtonLayout:
                return QDialogButtonBox.GnomeLayout.value
            return super().styleHint(hint, option, widget, data)

    def x_of(box, button):
        b = box.button(button)
        return b.mapTo(box, b.rect().topLeft()).x()

    def yes_is_left():
        box = QMessageBox(QMessageBox.Question, "Delete page", "Delete?")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.show()
        settle()
        left = x_of(box, QMessageBox.Yes) < x_of(box, QMessageBox.No)
        box.close()
        return left

    old = app.style().name()
    app.setStyle(LinuxDesktop(old))
    try:
        assert not yes_is_left()  # the desktop's order: No, Yes
        use_yes_first(app)
        assert yes_is_left()  # now: Yes, No
        use_yes_first(app)  # calling it again changes nothing
        assert yes_is_left()
        save = QMessageBox(QMessageBox.Question, "Save", "Save?")
        save.setStandardButtons(QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        save.show()
        settle()
        xs = [x_of(save, b) for b in (QMessageBox.Save, QMessageBox.Discard, QMessageBox.Cancel)]
        save.close()
        assert xs == sorted(xs)  # Save, Don't save, Cancel: left to right
    finally:
        app.setStyle(old)
        use_yes_first(app)


# --- folders in the Symbols panel ---
def test_folders_show_as_a_tree_and_open_with_a_click(win):
    panel = win.symbol_panel
    panel.create_folder("Passive")
    panel.move_symbol(win.library.find(LIB, "Resistor"), "Passive")
    panel.move_symbol(win.library.find(LIB, "Capacitor"), "Passive")
    tree = panel.tree
    folder = panel.folder_row("passive")
    assert tree.topLevelItem(0) is folder  # folders first
    assert folder.text(0) == "Passive  (2)" and folder.childCount() == 2
    panel._set_open(folder, False)
    assert "Resistor" not in visible_symbols(panel) and "Diode" in visible_symbols(panel)
    panel._clicked(folder)  # a click opens it...
    assert folder.isExpanded() and "Resistor" in visible_symbols(panel)
    assert win.view.tool is not win.view.tools["symbol"]  # ...and places nothing
    panel.reload()  # stays open after the list is rebuilt
    assert panel.folder_row("Passive").isExpanded()
    panel._clicked(panel.folder_row("Passive"))  # a second click closes it
    assert not panel.folder_row("Passive").isExpanded()
    panel._clicked(panel._rows["diode"])  # a symbol still starts placing
    assert win.view.tool is win.view.tools["symbol"]


def test_search_looks_inside_closed_folders(win):
    panel = win.symbol_panel
    panel.create_folder("Transistors")
    for name in ("NPN transistor", "PNP transistor"):
        panel.move_symbol(win.library.find(LIB, name), "Transistors")
    folder = panel.folder_row("Transistors")
    panel._set_open(folder, False)
    panel.search.setText("npn")
    assert visible_symbols(panel) == ["NPN transistor"] and folder.isExpanded()
    panel.search.setText("transistors")  # the folder's name finds all of its symbols
    assert sorted(visible_symbols(panel)) == ["NPN transistor", "PNP transistor"]
    panel.search.setText("diode")
    assert folder.isHidden()
    panel.search.clear()
    assert not folder.isHidden() and not folder.isExpanded()  # back as the user left it


def test_drop_targets_and_moving_by_drag(win):
    from ohmplan.gui.symbol_panel import SymbolTree

    panel = win.symbol_panel
    panel.create_folder("Motors")
    folder = panel.folder_row("Motors")
    assert SymbolTree.target_folder(folder) == "Motors"
    assert SymbolTree.target_folder(None) == ""  # empty space: no folder
    assert SymbolTree.target_folder(panel._rows["diode"]) == ""
    panel.tree.dropped.emit("motor", "Motors")  # what a drop of "Motor" on the folder sends
    assert win.library.find(LIB, "Motor").folder == "Motors"
    assert SymbolTree.target_folder(panel._rows["motor"]) == "Motors"  # dropping on a sibling
    panel.tree.dropped.emit("motor", "")
    assert win.library.find(LIB, "Motor").folder == ""


def test_folder_rename_and_delete_from_the_panel(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    panel = win.symbol_panel
    panel.create_folder("Diodes")
    panel.move_symbol(win.library.find(LIB, "Diode"), "Diodes")
    panel.rename_folder("Diodes", "Semiconductors")
    assert panel.folder_row("Semiconductors").isExpanded()  # still open after renaming
    asked = []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or QMessageBox.No
    )
    panel.delete_folder("Semiconductors")
    assert "1 symbol" in asked[0] and win.library.find(LIB, "Diode") is not None
    panel.delete_folder("Semiconductors", confirm=False)
    assert panel.folder_row("Semiconductors") is None and win.library.find(LIB, "Diode") is None


def test_save_into_a_folder_and_the_dialog_lists_folders(win):
    from ohmplan.gui.symbol_panel import SaveSymbolDialog

    panel = win.symbol_panel
    panel.create_folder("Shapes2")
    add_wire(win, 100, 100, 200, 100, selected=True)
    sym = panel.save_selection("Bar", LIB, "Shapes2")
    assert sym.folder == "Shapes2" and panel.tree.currentItem() is panel._rows["bar"]
    assert panel.current_folder() == "Shapes2"  # selected: new symbols go there by default
    d = SaveSymbolDialog(win, win.library, win.library.libraries(), LIB, panel.current_folder())
    assert d.folder.currentText() == "Shapes2"
    assert [d.folder.itemText(i) for i in range(d.folder.count())] == ["", "Shapes2"]
    d.library.setCurrentText("Somewhere else")  # another library: its folders (none)
    assert d.folder.count() == 1 and d.folder.currentText() == ""


def test_a_drawing_keeps_its_symbol_after_it_is_moved(win, tmp_path):
    panel = win.symbol_panel
    place_symbol(win, "Resistor", 300, 300)
    win.save_to(tmp_path / "p.cep")
    panel.create_folder("Passive")
    panel.move_symbol(win.library.find(LIB, "Resistor"), "Passive")
    win.project.load(tmp_path / "p.cep")
    (sym,) = [i for i in win.scene.items() if type(i).__name__ == "SymbolItem"]
    assert sym.definition.name == "Resistor"


def test_dropping_a_symbol_row_on_a_folder_moves_it(win):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QDropEvent

    panel = win.symbol_panel
    panel.create_folder("Grounds")
    tree = panel.tree
    row = panel._rows["ground"]
    tree.setCurrentItem(row)
    mime = tree.mimeData([row])
    target = tree.visualItemRect(panel.folder_row("Grounds")).center()
    event = QDropEvent(QPointF(target), Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
    tree.dropEvent(event)
    assert win.library.find(LIB, "Ground").folder == "Grounds"
    assert panel._rows["ground"].parent() is panel.folder_row("Grounds")


# --- side handles: stretch in one direction ---
def side_handle(win, index):
    """0 top, 1 right, 2 bottom, 3 left."""
    sel = win.scene.selection
    return next(h for h in sel._handles if h.kind == "side" and h.index == index)


def drag_handle(win, handle, to, shift=False):
    sel = win.scene.selection
    sel.begin_drag(handle, handle.pos())
    sel.drag(to, shift)
    sel.end_drag()
    settle()


def test_side_handles_sit_in_the_middle_of_each_side(win):
    from PySide6.QtCore import Qt as _Qt

    add_box(win, 200, 200, 400, 300, selected=True)
    settle()
    sel = win.scene.selection
    box = sel._box.rect()
    sides = [side_handle(win, i).pos() for i in range(4)]
    c = box.center()
    assert sides == [
        QPointF(c.x(), box.top()),
        QPointF(box.right(), c.y()),
        QPointF(c.x(), box.bottom()),
        QPointF(box.left(), c.y()),
    ]
    assert side_handle(win, 0).cursor().shape() == _Qt.SizeVerCursor
    assert side_handle(win, 1).cursor().shape() == _Qt.SizeHorCursor
    sel.toggle_mode()  # rotating: only the 4 round corner handles
    assert len(sel._handles) == 4 and all(h.kind == "corner" for h in sel._handles)


def line_edges(lines):
    xs = sorted({round(v, 3) for w in lines for v in (w.line().x1(), w.line().x2())})
    ys = sorted({round(v, 3) for w in lines for v in (w.line().y1(), w.line().y2())})
    return xs, ys


def test_right_handle_changes_only_the_width(win):
    lines = add_box(win, 200, 200, 400, 300, selected=True)
    settle()
    h = side_handle(win, 1)
    drag_handle(win, h, QPointF(h.pos().x() + 203, h.pos().y() + 87))  # up/down is ignored
    assert line_edges(lines) == ([200, 600], [200, 300])  # left side stayed, right on the grid
    win.scene.undo_stack.undo()
    assert line_edges(lines) == ([200, 400], [200, 300])
    assert lines[0].line() == QLineF(200, 200, 400, 200)


def test_top_handle_changes_only_the_height_and_snaps(win):
    lines = add_box(win, 200, 200, 400, 300, selected=True)
    settle()
    h = side_handle(win, 0)
    drag_handle(win, h, QPointF(h.pos().x() + 55, h.pos().y() - 103))
    assert line_edges(lines) == ([200, 400], [100, 300])  # the bottom stayed; 97 snapped to 100
    assert win.scene.undo_stack.undoText() == "Resize"


def test_left_and_bottom_handles_by_mouse(win):
    lines = add_box(win, 200, 200, 400, 300, selected=True)
    settle()
    p = side_handle(win, 3).pos()
    drag(win.view, p.x(), p.y(), p.x() - 100, p.y())  # the left side moves left
    assert line_edges(lines) == ([100, 400], [200, 300])
    p = side_handle(win, 2).pos()
    drag(win.view, p.x(), p.y(), p.x(), p.y() + 100)  # the bottom moves down
    assert line_edges(lines) == ([100, 400], [200, 400])


def test_side_handle_on_shapes_and_a_flat_selection(win):
    from ohmplan.gui.items import EllipseItem, rect_corners

    e = EllipseItem(rect_corners(QPointF(200, 200), QPointF(300, 300)))  # a circle...
    win.scene.addItem(e)
    e.setSelected(True)
    settle()
    h = side_handle(win, 1)
    drag_handle(win, h, QPointF(h.pos().x() + 100, h.pos().y()))
    b = e.scene_bounds()
    assert (b.left(), b.width(), b.height()) == (200, 200, 100)  # ...becomes a wide oval
    win.scene.clearSelection()
    a = add_wire(win, 100, 500, 300, 500, selected=True)
    b2 = add_wire(win, 400, 500, 500, 500, selected=True)  # only horizontal lines: no height
    settle()
    top = side_handle(win, 0)
    drag_handle(win, top, QPointF(top.pos().x(), top.pos().y() - 100))
    assert a.line() == QLineF(100, 500, 300, 500) and b2.line() == QLineF(400, 500, 500, 500)
    right = side_handle(win, 1)
    drag_handle(win, right, QPointF(right.pos().x() + 100, right.pos().y()))
    # the whole row is stretched from its left end (100): 400 wide becomes 500 wide
    assert a.line() == QLineF(100, 500, 350, 500) and b2.line() == QLineF(475, 500, 600, 500)


def test_handles_never_cover_the_selected_lines_when_zoomed_out(win):
    a = add_wire(win, 100, 100, 300, 100, selected=True)
    b = add_wire(win, 100, 200, 300, 200, selected=True)
    for zoom in (0.3, 0.7, 2.0):
        win.view.resetTransform()
        win.view.scale(zoom, zoom)
        win.view._zoom_changed()
        settle()
        top = side_handle(win, 0)
        gap_px = (a.line().y1() - top.pos().y()) * zoom
        assert gap_px > win.scene.selection._size / 2  # the handle ends before the line starts
    win.view.fit_page()
    settle()
    drag(win.view, 200, 100, 200, 160)  # grabbing the top line moves the selection
    assert a.line().y1() == 160 and b.line().y1() == 260


# --- clicking the tool's button again closes the panel ---
def click_tool_button(win, text):
    bar = win.toolbar
    action = next(a for a in bar.actions() if a.text() == text)
    QTest.mouseClick(bar.widgetForAction(action), Qt.LeftButton)
    settle()
    return action


def test_clicking_the_same_tool_again_closes_and_reopens_the_panel(win):
    panel = win.side_panel
    for text, key in (("Pen", "pen"), ("Fill", "bucket"), ("Text", "text")):
        action = click_tool_button(win, text)
        assert win.view.tool is win.view.tools[key] and panel.isVisible()
        click_tool_button(win, text)  # again: the panel closes, the tool stays
        assert not panel.isVisible()
        assert win.view.tool is win.view.tools[key] and action.isChecked()
        click_tool_button(win, text)  # and once more: it opens again
        assert panel.isVisible() and action.isChecked()
        click_tool_button(win, text)
        assert not panel.isVisible()
    click_tool_button(win, "Pen")  # another tool opens its panel even after closing
    assert panel.isVisible()


def test_clicking_shapes_again_closes_the_panel(win):
    panel = win.side_panel
    shapes = click_tool_button(win, "Shapes")
    assert panel.isVisible() and panel.shapes_box.isVisible()
    tool = win.view.tool
    click_tool_button(win, "Shapes")
    assert not panel.isVisible() and win.view.tool is tool and shapes.isChecked()
    click_tool_button(win, "Shapes")
    assert panel.isVisible() and win.view.tool is tool


def test_closing_the_panel_does_not_cancel_a_line_in_progress(win):
    click_tool_button(win, "Pen")
    click(win.view, 100, 100)
    pen = win.view.tools["pen"]
    assert pen._preview is not None
    click_tool_button(win, "Pen")
    assert not win.side_panel.isVisible() and pen._preview is not None


def test_backspace_deletes_the_selection_like_delete(win):
    from ohmplan.gui.text_edit import TextEditor

    a = add_wire(win, 100, 100, 300, 100, selected=True)
    b = add_wire(win, 100, 200, 300, 200, selected=True)
    keep = add_wire(win, 100, 300, 300, 300)
    win.view.setFocus()
    QTest.keyClick(win.view, Qt.Key_Backspace)
    settle()
    assert a.scene() is None and b.scene() is None and keep.scene() is win.scene
    win.scene.undo_stack.undo()  # one undo step, as with Delete
    assert a.scene() is win.scene and b.scene() is win.scene
    # while typing, Backspace erases a letter and deletes nothing
    keep.setSelected(True)
    win.symbol_panel.search.setFocus()
    QTest.keyClicks(win.symbol_panel.search, "res")
    QTest.keyClick(win.symbol_panel.search, Qt.Key_Backspace)
    assert win.symbol_panel.search.text() == "re" and keep.scene() is win.scene
    win.view.edit_text(anchor=QPointF(400, 400))
    (editor,) = win.view.viewport().findChildren(TextEditor)
    QTest.keyClicks(editor, "R12")
    QTest.keyClick(editor, Qt.Key_Backspace)
    assert editor.toPlainText() == "R1" and keep.scene() is win.scene


def right_click(win, x, y):
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(x, y))
    )
    settle()


def test_pen_first_right_click_ends_the_line_second_goes_to_select(win):
    pen = win.view.tools["pen"]
    win.view.set_tool("pen")
    click(win.view, 100, 100)
    click(win.view, 300, 100)
    assert pen.start is not None
    right_click(win, 400, 400)  # the line ends, the pen stays
    assert pen.start is None and pen._preview is None and win.view.tool is pen
    assert len(lines_of(win)) == 1
    click(win.view, 100, 200)  # a new line can start right away
    click(win.view, 300, 200)
    right_click(win, 400, 400)
    right_click(win, 400, 400)  # the second right click: back to Select
    assert win.view.tool is win.view.tools["select"] and win._tool_actions["select"].isChecked()
    assert len(lines_of(win)) == 2
    win.view.set_tool("pen")  # with nothing drawn yet, one right click is enough
    right_click(win, 400, 400)
    assert win.view.tool is win.view.tools["select"]


def test_shapes_first_right_click_cancels_second_goes_to_select(win):
    for key in ("rect", "semicircle", "arrow", "triangle"):
        win.view.set_tool(key)
        tool = win.view.tools[key]
        click(win.view, 100, 100)
        assert tool.start is not None
        right_click(win, 300, 300)
        assert tool.start is None and win.view.tool is tool
        right_click(win, 300, 300)
        assert win.view.tool is win.view.tools["select"]


# --- connection dots ---
def dots(win):
    from ohmplan.gui.items import DotItem

    return [i for i in win.scene.items() if isinstance(i, DotItem) and i.parentItem() is None]


def placed_dots(win):
    from PySide6.QtWidgets import QGraphicsItem

    return [d for d in dots(win) if d.flags() & QGraphicsItem.ItemIsSelectable]


def test_dot_button_sits_next_to_the_pen(win):
    texts = toolbar_texts(win)
    assert texts.index("Dot") == texts.index("Pen") + 1
    assert texts.index("Shapes") == texts.index("Dot") + 1
    action = win._tool_actions["dot"]
    assert action.shortcut().toString() == "D"


def test_dot_tool_places_dots_on_the_grid_in_the_pen_color(win):
    from ohmplan.gui.items import DOT_RADIUS

    win.view.set_tool("dot")
    assert win.side_panel.isVisible() and win.style_controls.mode == "color"
    win.style_controls.apply(color="#d93025")
    hover(win.view, 203, 198)
    (ghost,) = [d for d in dots(win) if d not in placed_dots(win)]
    assert ghost.center() == QPointF(200, 200) and ghost.opacity() < 1
    click(win.view, 203, 198)
    click(win.view, 297, 302)
    click(win.view, 300, 300)  # the same point again: no second dot
    centers = sorted((d.center().x(), d.center().y()) for d in placed_dots(win))
    assert centers == [(200, 200), (300, 300)]
    assert all(d.color == "#d93025" and d.radius() == DOT_RADIUS for d in placed_dots(win))
    assert 2 * DOT_RADIUS / 4 == pytest.approx(1.6)  # 1.6 mm across: ~3x a 0.5 mm line
    win.scene.undo_stack.undo()  # each dot is one undo step
    assert len(placed_dots(win)) == 1
    right_click(win, 500, 500)  # right click: back to Select, the preview goes away
    assert win.view.tool is win.view.tools["select"] and len(dots(win)) == 1


def test_dot_select_recolor_move_resize_copy_and_delete(win):
    win.view.set_tool("dot")
    click(win.view, 200, 200)
    line = add_wire(win, 100, 200, 300, 200)
    win.view.set_tool("select")
    (dot,) = placed_dots(win)
    r = dot.radius()
    click(win.view, 200, 200)  # a click on the dot selects it (it is on top of the line)
    assert dot.isSelected() and not line.isSelected()
    assert win.side_panel.isVisible() and win.style_controls.mode == "color"
    win.style_controls.apply(color="#1a73e8")
    assert dot.color == "#1a73e8"
    win.scene.undo_stack.undo()
    assert dot.color == "#1a1a1a"
    line.setSelected(True)
    settle()
    h = side_handle(win, 1)
    drag_handle(win, h, QPointF(h.pos().x() + 200, h.pos().y()))
    assert dot.radius() > r  # the dot is resized with the rest of the selection
    assert dot.center().x() > 200
    win.scene.clearSelection()
    dot.setSelected(True)
    win.copy()
    (copy,) = paste_at(win, QPointF(400, 400))
    assert copy.center() == QPointF(400, 400) and copy.color == "#1a1a1a"
    copy.setSelected(True)
    QTest.keyClick(win.view, Qt.Key_Delete)
    assert copy.scene() is None


def test_dot_saved_in_projects_and_symbols(win, tmp_path):
    from ohmplan.gui.items import DotItem
    from ohmplan.gui.serialize import page_records, scene_primitives

    dot = DotItem(QPointF(240, 160), "#188038")
    win.scene.addItem(dot)
    assert page_records(win.scene) == [{"type": "dot", "c": [240, 160], "color": "#188038"}]
    path = tmp_path / "d.cep"
    assert win.save_to(path)
    win.scene.removeItem(dot)
    assert win.open_project(path)
    (back,) = placed_dots(win)
    assert back.center() == QPointF(240, 160) and back.color == "#188038"
    back.setSelected(True)
    wire = add_wire(win, 200, 160, 280, 160, selected=True)
    sym = win.symbol_panel.save_selection("Junction", "Basic")
    assert {d["type"] for d in sym.items} == {"line", "dot"}
    win.scene.removeItem(back)
    win.scene.removeItem(wire)
    placed = place_symbol(win, "Junction", 400, 400)
    kinds = {d["type"] for d in scene_primitives(placed)}
    assert kinds == {"line", "dot"}
    win.view.set_tool("select")
    placed.setSelected(True)
    assert win.symbol_panel.explode_selected() == 1
    (exploded,) = placed_dots(win)
    assert exploded.color == "#188038"


def test_dot_validation():
    from ohmplan.io.symbol_library import SymbolError, validate_item

    assert validate_item({"type": "dot", "c": [1, 2]}) == {
        "type": "dot",
        "c": [1, 2],
        "color": "#1a1a1a",
    }
    for bad in ({}, {"c": [0]}, {"c": "x"}):
        with pytest.raises(SymbolError):
            validate_item({"type": "dot", **bad})


# --- text size ---
def text_items(win):
    from ohmplan.gui.items import TextItem

    return [i for i in win.scene.items() if isinstance(i, TextItem) and i.parentItem() is None]


def start_typing(win, x, y, text):
    win.view.set_tool("text")
    click(win.view, x, y)
    editor = win.view._text_edit.editor
    QTest.keyClicks(editor, text)
    return editor


def test_new_text_is_3_5_mm_by_default(win):
    start_typing(win, 200, 200, "R1")
    QTest.keyClick(win.view.viewport().focusWidget(), Qt.Key_Return)
    (t,) = text_items(win)
    assert t.geometry().size == 14  # 3.5 mm (it was 5 mm)


def test_text_size_comes_before_color_and_only_for_text(win):
    style = win.style_controls
    win.view.set_tool("text")
    assert style.text_box.isVisible() and style.color_title.isVisible()
    assert style.text_box.y() < style.color_title.y()  # above the color
    assert style.text_size_label.text() == "3.5 mm"
    assert style._text_size_buttons[3.5 * 4].isChecked()
    win.view.set_tool("pen")
    assert not style.text_box.isVisible()
    win.view.set_tool("dot")
    assert not style.text_box.isVisible()


def test_text_size_before_placing(win):
    style = win.style_controls
    win.view.set_tool("text")
    style._text_size_buttons[7 * 4].click()  # 7 mm
    editor = start_typing(win, 200, 200, "Hello")
    style.text_bigger_btn.click()  # while typing: 7.5 mm, the editor grows too
    assert win.view.editing_text_size() == 30
    assert style.text_size_label.text() == "7.5 mm"
    QTest.keyClick(editor, Qt.Key_Return)
    (t,) = text_items(win)
    assert t.geometry().size == 30
    start_typing(win, 200, 400, "Next")  # the next text keeps the chosen size
    QTest.keyClick(win.view.viewport().focusWidget(), Qt.Key_Return)
    assert sorted(i.geometry().size for i in text_items(win)) == [30, 30]


def test_selected_text_size_with_undo_and_minus_plus(win):
    from ohmplan.gui.items import TextItem

    style = win.style_controls
    a = TextItem("A", QPointF(200, 200), size=20)
    b = TextItem("B", QPointF(300, 200), size=20)
    line = add_wire(win, 100, 300, 300, 300)
    for t in (a, b):
        win.scene.addItem(t)
        t.setSelected(True)
    line.setSelected(True)  # lines with text: line options and text size both show
    settle()
    assert style.text_box.isVisible() and style.width_box.isVisible()
    assert style.text_size_label.text() == "5 mm"
    style._text_size_buttons[2.5 * 4].click()
    assert a.geometry().size == b.geometry().size == 10
    assert a.geometry().x == 200 and line.line().y1() == 300  # same place; lines unchanged
    win.scene.undo_stack.undo()  # one undo step for all
    assert a.geometry().size == b.geometry().size == 20
    style.text_smaller_btn.click()
    assert a.geometry().size == 18 and style.text_size_label.text() == "4.5 mm"
    style.text_bigger_btn.click()
    style.text_bigger_btn.click()
    assert a.geometry().size == 22
    assert win.scene.text_size == 14  # new text keeps its own size


def test_retyping_text_shows_and_changes_its_size(win):
    from ohmplan.gui.items import TextItem

    style = win.style_controls
    t = TextItem("Old", QPointF(300, 300), size=28)  # 7 mm
    win.scene.addItem(t)
    top_left = t.top_left()
    win.view.set_tool("text")
    click(win.view, 300, 300)  # opens the editor on the text
    assert style.text_size_label.text() == "7 mm"
    style._text_size_buttons[10 * 4].click()
    QTest.keyClick(win.view.viewport().focusWidget(), Qt.Key_Return)
    assert t.geometry().size == 40
    assert t.top_left().x() == pytest.approx(top_left.x())  # it grows from its top-left corner
    win.scene.undo_stack.undo()
    assert t.geometry().size == 28


def test_text_size_limits(win):
    from ohmplan.gui.items import TextItem

    style = win.style_controls
    t = TextItem("A", QPointF(200, 200), size=4)  # 1 mm: the smallest
    win.scene.addItem(t)
    t.setSelected(True)
    settle()
    assert not style.text_smaller_btn.isEnabled()
    style.step_text_size(-1)
    assert t.geometry().size == 4


# --- arrowhead size ---
def head_length(item):
    from ohmplan.gui.items import arrow_head

    line = item.line()
    head = arrow_head(line, item.style.width)
    return QLineF(line.p2(), head.pointAtPercent(0.5)).length()  # tip to the middle of the base


def test_arrowhead_keeps_its_size_however_long_the_arrow(win):
    from ohmplan.gui.items import ArrowItem
    from ohmplan.gui.style import LineStyle

    sizes = {}
    for width_mm in (0.25, 0.5, 1.0, 2.0):
        style = LineStyle(width=width_mm * 4)
        lengths = [20, 40, 100, 400, 1200]  # 5 mm to 30 cm
        heads = {
            round(head_length(ArrowItem(QPointF(0, 0), QPointF(n, 0), style)), 3) for n in lengths
        }
        assert len(heads) == 1  # the same head for every length
        sizes[width_mm] = heads.pop() / 4  # in mm
    assert sizes == {0.25: 3.0, 0.5: 3.5, 1.0: 4.5, 2.0: 6.5}  # thicker line, bigger head


def test_arrow_preview_head_does_not_grow_while_stretching(win):
    win.view.set_tool("arrow")
    click(win.view, 100, 100)
    tool = win.view.tools["arrow"]
    heads = []
    for x in (120, 140, 200, 400, 700):
        hover(win.view, x, 100)
        heads.append(round(head_length(tool._preview), 3))
    assert len(set(heads)) == 1 and heads[0] == 12  # 3 mm for the 0.25 mm pen


def test_arrow_resized_with_handles_keeps_its_head(win):
    from ohmplan.gui.items import ArrowItem

    a = ArrowItem(QPointF(100, 100), QPointF(200, 100))
    win.scene.addItem(a)
    b = add_wire(win, 100, 200, 200, 200)
    before = head_length(a)
    a.setSelected(True)
    b.setSelected(True)
    settle()
    h = side_handle(win, 1)
    drag_handle(win, h, QPointF(h.pos().x() + 300, h.pos().y()))
    assert a.line().length() > 300 and head_length(a) == pytest.approx(before)


def test_short_arrow_head_is_fully_drawn(win):
    from ohmplan.gui.items import ArrowItem, arrow_head

    a = ArrowItem(QPointF(100, 100), QPointF(105, 100))  # shorter than its head
    head = arrow_head(a.line(), a.style.width).boundingRect()
    assert a.boundingRect().contains(head)


# --- the bucket fills closed shapes exactly (sharp corners too) ---
def no_light_pixels(scene, rect, zoom=20):
    """Renders `rect` enlarged; True if every pixel is dark (filled or line)."""
    from PySide6.QtGui import QColor, QImage, QPainter

    img = QImage(int(rect.width() * zoom), int(rect.height() * zoom), QImage.Format_ARGB32)
    img.fill(Qt.white)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    scene.render(p, source=rect)
    p.end()
    return all(
        QColor(img.pixel(x, y)).lightness() < 100
        for y in range(img.height())
        for x in range(img.width())
    )


def test_bucket_inside_a_triangle_fills_the_triangle_itself(win):
    from ohmplan.gui.items import TriangleItem, rect_corners
    from ohmplan.gui.style import LineStyle

    for width in (2.0, 8.0):  # 0.5 mm and 2 mm lines
        t = TriangleItem(rect_corners(QPointF(100, 100), QPointF(160, 180)), LineStyle(width=width))
        win.scene.addItem(t)
        win.scene.pen_style = LineStyle(color="#1a1a1a")
        win.view.set_tool("bucket")
        click(win.view, 130, 160)
        assert t.fill_color == "#1a1a1a" and fills(win) == []
        # right up to the tip of every corner
        for corner in ((130.0, 100.5), (100.4, 179.8), (159.6, 179.8)):
            assert t.outline_path().contains(QPointF(*corner))
        assert no_light_pixels(win.scene, QRectF(129.8, 101, 0.4, 20))  # the top corner
        win.scene.undo_stack.undo()  # one undo step
        assert t.fill_color is None
        win.scene.removeItem(t)


def test_bucket_inside_a_shape_with_something_in_it_fills_only_the_area(win):
    from ohmplan.gui.items import RectItem, rect_corners

    r = RectItem(rect_corners(QPointF(100, 100), QPointF(300, 300)))
    win.scene.addItem(r)
    add_wire(win, 200, 100, 200, 300)  # splits the rectangle in two
    win.view.set_tool("bucket")
    click(win.view, 140, 200)
    assert r.fill_color is None and len(fills(win)) == 1  # only the left half
    (half,) = fills(win)
    assert half.scene_bounds().right() < 210


def test_bucket_picks_the_innermost_shape(win):
    from ohmplan.gui.items import EllipseItem, RectItem, rect_corners

    big = RectItem(rect_corners(QPointF(100, 100), QPointF(500, 500)))
    small = EllipseItem(rect_corners(QPointF(250, 250), QPointF(350, 350)))
    win.scene.addItem(big)
    win.scene.addItem(small)
    win.view.set_tool("bucket")
    click(win.view, 300, 300)  # inside the small one
    assert small.fill_color is not None and big.fill_color is None
    click(win.view, 150, 150)  # between them: a ring (the big shape has the oval inside)
    assert big.fill_color is None and len(fills(win)) == 1


def test_bucket_on_a_shape_touched_from_outside_still_fills_the_shape(win):
    from ohmplan.gui.items import TriangleItem, rect_corners

    t = TriangleItem(rect_corners(QPointF(100, 100), QPointF(160, 180)))
    win.scene.addItem(t)
    add_wire(win, 130, 40, 130, 100)  # a wire ends at the tip, outside
    add_wire(win, 160, 180, 240, 180)  # one continues from a corner
    win.view.set_tool("bucket")
    click(win.view, 130, 160)
    assert t.fill_color is not None and fills(win) == []


# --- Shift: fine moving at every zoom ---
def shift_drag(view, x1, y1, x2, y2):
    """A drag with Shift held the whole time (also during the moves, as on a real keyboard)."""
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent

    vp = view.viewport()

    def send(kind, x, y, button, buttons):
        local = QPointF(view.mapFromScene(QPointF(x, y)))
        glob = QPointF(vp.mapToGlobal(local.toPoint()))
        QApplication.sendEvent(
            vp, QMouseEvent(kind, local, glob, button, buttons, Qt.ShiftModifier)
        )

    send(QEvent.MouseButtonPress, x1, y1, Qt.LeftButton, Qt.LeftButton)
    for i in range(1, 6):
        x, y = x1 + (x2 - x1) * i / 5, y1 + (y2 - y1) * i / 5
        send(QEvent.MouseMove, x, y, Qt.NoButton, Qt.LeftButton)
    send(QEvent.MouseButtonRelease, x2, y2, Qt.LeftButton, Qt.NoButton)
    settle()


def test_shift_moves_shapes_and_lines_finer_at_every_zoom(win):
    from ohmplan.gui.items import EllipseItem, RectItem, TriangleItem, rect_corners

    for zoom, expected in ((1.0, 2.5), (3.0, 1.25), (12.0, 0.25)):
        win.view.fit_page()
        win.view.scale(zoom, zoom)
        win.view.centerOn(QPointF(300, 260))
        step = win.scene.step()
        assert win.scene.step(True) == expected < step
        shapes = {
            "line": (add_wire(win, 200, 200, 300, 200), (250, 200)),
            "rect": (RectItem(rect_corners(QPointF(200, 260), QPointF(300, 320))), (250, 260)),
            "oval": (EllipseItem(rect_corners(QPointF(320, 200), QPointF(400, 280))), (320, 240)),
            "triangle": (
                TriangleItem(rect_corners(QPointF(420, 200), QPointF(480, 280))),
                (450, 280),
            ),
        }
        for name, (item, (x, y)) in shapes.items():
            if item.scene() is None:
                win.scene.addItem(item)
            win.scene.clearSelection()
            before = item.scene_bounds().topLeft()
            shift_drag(win.view, x, y, x + expected * 3, y + expected)  # less than one grid step
            moved = item.scene_bounds().topLeft() - before
            assert (moved.x(), moved.y()) == pytest.approx((expected * 3, expected)), name
            win.scene.undo_stack.undo()  # one undo step, back where it was
            assert item.scene_bounds().topLeft() == before
            win.scene.removeItem(item)


def test_a_dot_can_be_resized_with_its_handles(win, tmp_path):
    from ohmplan.gui.items import DOT_RADIUS, DotItem
    from ohmplan.gui.serialize import page_records

    dot = DotItem(QPointF(300, 300))
    win.scene.addItem(dot)
    dot.setSelected(True)
    settle()
    sel = win.scene.selection
    corner = next(h for h in sel._handles if h.kind == "corner" and h.index == 2)
    drag_handle(win, corner, QPointF(corner.pos().x() + 30, corner.pos().y() + 30), shift=True)
    big = dot.radius()
    assert big > DOT_RADIUS * 2  # bigger
    assert win.scene.undo_stack.undoText() == "Resize"
    rec = page_records(win.scene)[0]
    assert rec["r"] == pytest.approx(big, abs=0.001)  # a resized dot stores its size
    path = tmp_path / "dot.cep"
    assert win.save_to(path)
    assert win.open_project(path)
    (back,) = placed_dots(win)
    assert back.radius() == pytest.approx(big, abs=0.001)
    back.setSelected(True)
    settle()
    side = side_handle(win, 1)  # a side handle works too (smaller here)
    drag_handle(win, side, QPointF(side.pos().x() - 8, side.pos().y()), shift=True)
    assert back.radius() < big
    win.scene.undo_stack.undo()
    assert back.radius() == pytest.approx(big, abs=0.001)


def test_dot_size_validation_and_default_records():
    from ohmplan.io.symbol_library import SymbolError, validate_item

    assert "r" not in validate_item({"type": "dot", "c": [0, 0]})  # the usual size
    assert validate_item({"type": "dot", "c": [0, 0], "r": 6})["r"] == 6
    for bad in (0, -1, 5000, "x"):
        with pytest.raises(SymbolError):
            validate_item({"type": "dot", "c": [0, 0], "r": bad})


def test_dot_resizes_smoothly_around_its_middle_without_shift(win):
    from ohmplan.gui.items import DOT_RADIUS, DotItem

    dot = DotItem(QPointF(300, 300))
    win.scene.addItem(dot)
    dot.setSelected(True)
    settle()
    sel = win.scene.selection
    corner = next(h for h in sel._handles if h.kind == "corner" and h.index == 2)
    drag_handle(win, corner, QPointF(corner.pos().x() + 1.6, corner.pos().y() + 1.6))
    # a small drag: a little bigger (not a jump to the next 5 mm grid point)...
    assert DOT_RADIUS < dot.radius() < DOT_RADIUS * 1.8
    assert dot.center() == QPointF(300, 300)  # ...and it stays on its junction
    left = side_handle(win, 3)
    drag_handle(win, left, QPointF(left.pos().x() + 2, left.pos().y()))  # inward: smaller
    assert dot.radius() < DOT_RADIUS * 1.8 and dot.center() == QPointF(300, 300)


# --- moving leaves no traces: everything is drawn inside its drawing area ---
def drawn_outside(item, zoom=3):
    """How far (scene units) the drawing of an element reaches outside its boundingRect."""
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QGraphicsItem, QGraphicsScene

    scene = QGraphicsScene()
    scene.addItem(item)
    if item.flags() & QGraphicsItem.ItemIsSelectable:
        item.setSelected(True)
    br = item.sceneBoundingRect()
    area = br.adjusted(-30, -30, 30, 30)
    img = QImage(int(area.width() * zoom), int(area.height() * zoom), QImage.Format_ARGB32)
    img.fill(Qt.white)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    scene.render(p, QRectF(img.rect()), area)
    p.end()
    worst = 0.0
    for y in range(img.height()):
        for x in range(img.width()):
            if img.pixel(x, y) != 0xFFFFFFFF:
                sx, sy = area.left() + x / zoom, area.top() + y / zoom
                dx = max(br.left() - sx, 0.0, sx - br.right())
                dy = max(br.top() - sy, 0.0, sy - br.bottom())
                worst = max(worst, dx, dy)
    scene.removeItem(item)
    return worst


def test_selected_elements_draw_only_inside_their_area(win):
    from ohmplan.gui.items import (
        ArrowItem,
        CircleItem,
        CurveItem,
        DiamondItem,
        DotItem,
        EllipseItem,
        HexagonItem,
        RectItem,
        RectPreview,
        SemicircleItem,
        TriangleItem,
        WireItem,
        rect_corners,
        s_curve,
    )
    from ohmplan.gui.style import LineStyle

    for width in (1.0, 2.0, 8.0):
        st = LineStyle(width=width)
        thin = rect_corners(QPointF(0, 0), QPointF(20, 120))  # very sharp corners
        preview = RectPreview()
        preview.make_path = TriangleItem.make_path
        preview.set(thin, st)
        items = {
            "line": WireItem(QPointF(0, 0), QPointF(100, 0), st),
            "arrow": ArrowItem(QPointF(0, 0), QPointF(100, 0), st),
            "short arrow": ArrowItem(QPointF(0, 0), QPointF(5, 0), st),
            "circle": CircleItem(QPointF(0, 0), 30, st),
            "rect": RectItem(rect_corners(QPointF(0, 0), QPointF(100, 60)), st),
            "oval": EllipseItem(rect_corners(QPointF(0, 0), QPointF(100, 60)), st),
            "triangle": TriangleItem(thin, st),
            "diamond": DiamondItem(thin, st),
            "hexagon": HexagonItem(rect_corners(QPointF(0, 0), QPointF(100, 60)), st),
            "half circle": SemicircleItem(QPointF(0, 0), QPointF(60, 0), st),
            "wave": CurveItem(s_curve(QPointF(0, 0), QPointF(100, 0)), st),
            "dot": DotItem(QPointF(0, 0)),
            "triangle preview": preview,
        }
        leaks = {name: drawn_outside(item) for name, item in items.items()}
        assert all(v == 0 for v in leaks.values()), (width, leaks)


# --- smooth panning: fills keep a ready edge, the paper is cached ---
def test_fill_edge_is_built_once_and_follows_moves(win):
    from PySide6.QtGui import QTransform

    from ohmplan.gui.items import FILL_OVERLAP, FillItem

    f = FillItem([[(0, 0), (100, 0), (100, 60), (0, 60)]], "#1a73e8")
    win.scene.addItem(f)
    edge = f._edge.boundingRect()
    assert edge.left() == pytest.approx(-FILL_OVERLAP / 2)  # reaches a little under the lines
    f.set_geometry(f.mapped_geometry(f.geometry(), QTransform.fromTranslate(40, 20)))
    assert f._edge.boundingRect().left() == pytest.approx(40 - FILL_OVERLAP / 2)  # moved along


def test_panned_view_looks_the_same_as_a_fresh_redraw(win):
    from PySide6.QtWidgets import QGraphicsView

    from ohmplan.gui.items import CircleItem, CurveItem, s_curve

    assert win.view.cacheMode() == QGraphicsView.CacheBackground
    win.scene.addItem(CircleItem(QPointF(300, 300), 100))
    win.scene.addItem(CurveItem(s_curve(QPointF(300, 200), QPointF(300, 400))))
    win.view.set_tool("bucket")
    click(win.view, 250, 300)
    click(win.view, 350, 300)
    assert len(fills(win)) == 2
    win.view.set_tool("select")
    for zoom in (1, 8):
        win.view.resetTransform()
        win.view.scale(zoom, zoom)
        win.view.centerOn(QPointF(300, 300))
        settle()
        hb, vb = win.view.horizontalScrollBar(), win.view.verticalScrollBar()
        for i in range(15):  # pan in small steps, as with the middle button
            hb.setValue(hb.value() + 7)
            vb.setValue(vb.value() + (3 if i % 3 else -5))
            QApplication.processEvents()
        panned = win.view.viewport().grab().toImage()
        win.view.resetCachedContent()
        win.view.viewport().repaint()
        fresh = win.view.viewport().grab().toImage()
        assert panned == fresh, zoom  # no seams or leftovers from the cached paper


# --- fills follow thin lines closely (fine second tracing) ---
def test_lamp_wedge_fill_stays_inside_thin_lines_without_gaps(win):
    import math

    from ohmplan.gui.fill import region_at
    from ohmplan.gui.items import CircleItem, WireItem
    from ohmplan.gui.style import LineStyle

    thin = LineStyle(width=1.0)
    c, r = QPointF(300, 300), 40
    d = r / math.sqrt(2)
    win.scene.addItem(CircleItem(c, r, thin))
    win.scene.addItem(WireItem(QPointF(300 - d, 300 - d), QPointF(300 + d, 300 + d), thin))
    win.scene.addItem(WireItem(QPointF(300 - d, 300 + d), QPointF(300 + d, 300 - d), thin))
    polys = region_at(win.scene, QPointF(300, 280))  # the top wedge of the X
    assert polys.centered  # its edge lies on the middle of the lines: no strip around it
    reach = 0.0
    for poly in polys:
        assert len(poly) < 300  # straight pieces, not a fine staircase
        for x, y in poly:
            dist = math.hypot(x - 300, y - 300)
            assert dist + reach <= r + 0.5  # never past the outer edge of the thin circle
            # never past the far edge of the X lines (the wedge is above both)
            for sgn in (1, -1):
                side = ((y - 300) + sgn * (x - 300)) / math.sqrt(2)  # < 0 above the line
                assert side - reach <= 0.5
    # and it reaches under the lines everywhere along the arc: no white sliver
    path_pts = [p for poly in polys for p in poly]
    on_arc = [
        p
        for p in path_pts
        if abs(math.hypot(p[0] - 300, p[1] - 300) - r) < 1.5
        and min(abs(p[0] - p[1]), abs(p[0] + p[1] - 600)) / math.sqrt(2) > 1.5  # not at the X
    ]
    assert len(on_arc) > 5
    assert all(math.hypot(x - 300, y - 300) + reach >= r - 0.45 for x, y in on_arc)  # edge: r-0.5


# --- the X shape ---
def test_x_shape_is_drawn_from_the_shapes_list_and_saved(win):
    from ohmplan.gui.items import CrossItem
    from ohmplan.gui.serialize import item_from_record, item_record
    from ohmplan.io.symbol_library import validate_item

    win.side_panel.shape_buttons["cross"].click()
    assert win.view.tool is win.view.tools["cross"]
    click(win.view, 200, 200)
    click(win.view, 260, 240)
    (x,) = [i for i in win.scene.items() if isinstance(i, CrossItem)]
    b = x.scene_bounds()
    assert (b.left(), b.top(), b.right(), b.bottom()) == (200, 200, 260, 240)
    # the click zone is the two diagonals, not the empty corners of the box
    assert x.shape().contains(QPointF(230, 220))  # where they cross
    assert not x.shape().contains(QPointF(230, 203))  # top middle: empty
    # an X has no inside: F does not fill it, the bucket does not take it as a shape
    QTest.keyClick(win.view, Qt.Key_F)
    assert x.fill_color is None
    x.setSelected(True)
    QTest.keyClick(win.view, Qt.Key_F)
    assert x.fill_color is None
    # saved and loaded back
    rec = item_record(x)
    assert rec["type"] == "cross" and "fill" not in rec
    again = item_from_record(validate_item({**rec, "fill": "#ff0000"}))  # fill is ignored
    assert again.fill_color is None
    assert isinstance(again, CrossItem) and again.corners() == x.corners()


def test_x_splits_a_box_into_four_areas_for_the_bucket(win):
    from ohmplan.gui.items import CrossItem, rect_corners

    _keep = add_box(win, 200, 200, 280, 280)
    win.scene.addItem(CrossItem(rect_corners(QPointF(200, 200), QPointF(280, 280))))
    win.view.set_tool("bucket")
    click(win.view, 240, 210)  # the top wedge
    (f,) = fills(win)
    b = f.scene_bounds()
    assert b.top() < 205 and b.bottom() < 242 and b.left() < 205 and b.right() > 275


# --- fills keep touching the lines when the drawing is made bigger ---
def test_lamp_fills_stay_on_the_lines_when_enlarged(win):
    import math

    from ohmplan.gui.items import CircleItem, FillItem, WireItem
    from ohmplan.gui.serialize import item_from_record, item_record
    from ohmplan.gui.style import LineStyle
    from ohmplan.io.symbol_library import validate_item

    thin = LineStyle(width=1.0)
    d = 20 / math.sqrt(2)
    win.scene.addItem(CircleItem(QPointF(300, 300), 20, thin))
    win.scene.addItem(WireItem(QPointF(300 - d, 300 - d), QPointF(300 + d, 300 + d), thin))
    win.scene.addItem(WireItem(QPointF(300 - d, 300 + d), QPointF(300 + d, 300 - d), thin))
    win.view.set_tool("bucket")
    for x, y in ((300, 290), (310, 300), (300, 310), (290, 300)):
        click(win.view, x, y)
    assert len(fills(win)) == 4 and all(f.geometry().centered for f in fills(win))
    win.view.set_tool("select")
    for item in win.scene.items():
        if item.parentItem() is None:
            item.setSelected(True)
    sel = win.scene.selection
    sel.rebuild_now()
    corner = max(sel._handles, key=lambda h: h.pos().x() + h.pos().y())
    sel.begin_drag(corner, corner.pos())
    sel.drag(corner.pos() + QPointF(160, 160), False)  # 5 times bigger
    sel.end_drag()
    settle()
    (circle,) = [i for i in win.scene.items() if isinstance(i, CircleItem)]
    c, r = circle.center(), circle.radius()
    assert r > 90
    # each fill reaches the middle of the circle line, and never past its outside edge
    for f in fills(win):
        dists = [math.hypot(x - c.x(), y - c.y()) for poly in f.geometry().polys for x, y in poly]
        assert max(dists) <= r + 0.5
        assert max(dists) >= r - 0.5  # (the line is 1 unit wide: hidden under it)
    # saved and loaded, it stays centered
    rec = item_record(fills(win)[0])
    assert rec["edge"] == "center"
    again = item_from_record(validate_item(rec))
    assert isinstance(again, FillItem) and again.geometry().centered
    # older fills (without "edge") keep the strip that reaches under the lines
    old = item_from_record(validate_item({k: v for k, v in rec.items() if k != "edge"}))
    assert not old.geometry().centered and not old._edge.isEmpty()


# --- Circle grows from its middle ---
def test_circle_tool_grows_from_the_center_and_can_be_filled(win):
    assert win._tool_actions["circle"].shortcut().toString() == "K"
    win.side_panel.shape_buttons["circle"].click()
    assert win.view.tool is win.view.tools["circle"]
    click(win.view, 302, 298)  # the center snaps to (300, 300)
    hover(win.view, 300, 361)
    preview = win.view.tools["circle"]._preview.boundingRect()
    assert preview.center() == QPointF(300, 300)  # the preview grows from the middle
    click(win.view, 341, 342)  # 41 * sqrt(2) = 58 from the center: radius 60 (grid)
    (c,) = circles(win)
    assert c.center() == QPointF(300, 300) and c.radius() == 60
    assert win.view.tools["circle"]._preview is None and ellipses(win) == []
    QTest.keyClick(win.view, Qt.Key_F)  # F fills the circle just drawn
    assert c.fill_color is not None
    win.scene.undo_stack.undo()
    win.scene.undo_stack.undo()
    assert circles(win) == []


def test_circle_tool_shift_gives_a_finer_radius_and_right_click_stops(win):
    win.view.set_tool("circle")
    click(win.view, 300, 300)
    click(win.view, 300, 300)  # no radius: nothing is drawn, still waiting
    assert circles(win) == [] and win.view.tools["circle"].start is not None
    click(win.view, 300, 335, Qt.ShiftModifier)  # fine step (5): radius 35
    (c,) = circles(win)
    assert c.radius() == 35
    QTest.mouseClick(
        win.view.viewport(), Qt.RightButton, Qt.NoModifier, win.view.mapFromScene(QPointF(300, 300))
    )
    assert win.view.tool is win.view.tools["select"]  # nothing in progress: back to Select


def test_lamp_fill_does_not_spill_past_a_thinner_x(win):
    """Thick circle, thin X whose ends stop just short of the circle's middle (they still
    touch the thick line): each wedge stays on its own side of the X lines."""
    import math

    from ohmplan.gui.fill import region_at
    from ohmplan.gui.items import CircleItem, WireItem
    from ohmplan.gui.style import LineStyle

    thick, thin = LineStyle(width=8.0), LineStyle(width=2.0)
    win.scene.addItem(CircleItem(QPointF(300, 300), 60, thick))
    a = 40  # the X's ends are 56.6 from the center: inside the circle line (56..64)
    win.scene.addItem(WireItem(QPointF(300 - a, 300 - a), QPointF(300 + a, 300 + a), thin))
    win.scene.addItem(WireItem(QPointF(300 - a, 300 + a), QPointF(300 + a, 300 - a), thin))
    for seed, (hu, hv) in ((QPointF(300, 270), (0, -1)), (QPointF(330, 300), (1, 0))):
        polys = region_at(win.scene, seed)
        assert polys.centered
        s1 = 1 if hu - hv > 0 else -1
        s2 = 1 if hu + hv > 0 else -1
        for poly in polys:
            for x, y in poly:
                u, v = x - 300, y - 300
                if math.hypot(u, v) > 56 - 0.05:
                    continue  # under the thick circle line
                past = max(-s1 * (u - v), -s2 * (u + v)) / math.sqrt(2)
                assert past <= 0.5  # at most to the middle of the X line (half width 1)


# --- zooming out stops at the paper ---
def test_zooming_out_stops_when_the_paper_is_shown_whole(win):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QWheelEvent

    from ohmplan.gui.constants import PAGE

    view = win.view
    centre = QPointF(view.viewport().rect().center())
    for _ in range(60):  # roll the wheel far out
        ev = QWheelEvent(centre, view.mapToGlobal(centre), QPoint(0, 0), QPoint(0, -120),
                         Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)  # fmt: skip
        view.wheelEvent(ev)
    zoom = view.transform().m11()
    assert zoom == pytest.approx(view.min_zoom())
    vp = view.viewport()
    # the paper just fits: it fills the view's width or height, less a thin margin
    assert 0.9 < max(PAGE.width() * zoom / vp.width(), PAGE.height() * zoom / vp.height()) < 1


# --- title block ---
def title_values(win, page=0):
    scene = win.project.pages[page].scene
    shown = scene.title_block()
    return None if shown is None else shown[1]


def test_title_block_shows_project_fields_and_counts_pages(win):
    from ohmplan.gui.title_block import TitleBlock

    v = title_values(win)
    assert v["page"] == "1 / 1" and v["date"]  # dated today
    assert "title" not in v  # no page title row (the page number says enough)
    assert v["project"] == "Untitled"  # the project's name until one is typed in
    win.project.set_title_block(
        TitleBlock(company="ACME Elektro", drawn_by="E. K.", date="19.12.2026", project="Lamp")
    )
    assert win.project.is_modified()
    win.add_page()
    win.add_page()
    assert [title_values(win, i)["page"] for i in range(3)] == ["1 / 3", "2 / 3", "3 / 3"]
    assert title_values(win, 1)["company"] == "ACME Elektro"
    win.project.rename_page(1, "Power supply")
    win.project.move_page(2, 0)  # the numbers follow the order of the tabs
    assert win.project.pages[2].name == "Power supply"
    assert title_values(win, 2)["page"] == "3 / 3"
    win.project.remove_page(0)
    assert title_values(win, 1)["page"] == "2 / 2"
    win.project.set_title_block(TitleBlock(show=False))
    assert title_values(win) is None


def test_title_block_is_saved_loaded_and_old_files_have_none(win, tmp_path):
    import json

    from ohmplan.gui.title_block import TitleBlock

    block = TitleBlock(company="ACME", drawn_by="EK", date="1.2.2027", project="")
    win.project.set_title_block(block)
    path = tmp_path / "p.cep"
    win.project.save(path)
    data = json.loads(path.read_text())
    assert data["title_block"] == {"show": True, "company": "ACME", "drawn_by": "EK",
                                   "date": "1.2.2027", "project": "",
                                   "hidden": [], "fields": []}  # fmt: skip
    assert title_values(win)["project"] == "p"  # the file's name, now that it has one
    win.project.reset()
    assert win.project.title_block.company == "ACME"  # kept for the next project
    assert win.project.title_block.project == ""
    win.project.load(path)
    assert win.project.title_block == block
    del data["title_block"]  # a file from before the title block
    path.write_text(json.dumps(data))
    win.project.load(path)
    assert title_values(win) is None


def test_title_block_prints_and_double_click_opens_its_dialog(win, monkeypatch):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor, QImage, QPainter

    from ohmplan.gui import main_window
    from ohmplan.gui.printing import render_page
    from ohmplan.gui.title_block import TitleBlock, box_rect

    win.project.set_title_block(TitleBlock(company="ACME", date="1.2.2027"))
    BOX = box_rect(win.project.title_block)
    img = QImage(594, 420, QImage.Format_RGB32)
    img.fill(0xFFFFFFFF)
    p = QPainter(img)
    render_page(p, win.scene, QRect(0, 0, 594, 420).toRectF())
    p.end()
    k = 594 / 1188  # image pixels per scene unit
    dark = [
        (x, y)
        for x in range(int(BOX.left() * k), int(BOX.right() * k))
        for y in range(int(BOX.top() * k), int(BOX.bottom() * k))
        if QColor(img.pixel(x, y)).lightness() < 128
    ]
    assert len(dark) > 200  # its lines and text are printed

    opened = []

    class FakeDialog:
        def __init__(self, parent, block, title):
            opened.append(block)

        def exec(self):
            return 0  # cancelled

    monkeypatch.setattr(main_window, "TitleBlockDialog", FakeDialog)
    win.view.set_tool("select")
    c = BOX.center()
    QTest.mouseDClick(win.view.viewport(), Qt.LeftButton, Qt.NoModifier, win.view.mapFromScene(c))
    assert opened and opened[0].company == "ACME"


def test_title_block_button_opens_the_editor(win, monkeypatch):
    from ohmplan.gui import main_window

    # the Title block button in the menu bar opens the editor
    opened = []

    class FakeDialog:
        def __init__(self, parent, block, title):
            opened.append(block)

        def exec(self):
            return 0

    monkeypatch.setattr(main_window, "TitleBlockDialog", FakeDialog)
    win.title_block_action.trigger()
    assert opened


def test_coordinates_run_only_along_the_top_and_left(win):
    from ohmplan.gui.title_block import BAND, COLUMNS, FRAME, OUTER, ROWS

    assert COLUMNS == "ABCDEFGH" and ROWS == 8
    assert FRAME.left() == OUTER.left() + BAND and FRAME.top() == OUTER.top() + BAND
    assert FRAME.right() == OUTER.right() and FRAME.bottom() == OUTER.bottom()  # no band there


# --- your own title block fields, and switching fields off ---
def test_title_block_own_fields_and_hidden_fields_change_the_box(win, tmp_path):
    from ohmplan.gui.title_block import ROW1, ROW3, TitleBlock, _layout, box_rect

    plain = TitleBlock(company="ACME")
    assert box_rect(plain).height() == ROW1 + ROW3  # company+project, then 3 small cells
    keys = [k for _c, k, _r, _s, _b in _layout(plain)]
    assert keys == ["company", "project", "drawn_by", "date", "page"]

    more = TitleBlock(
        company="ACME",
        fields=(("Checked by", "M. M.", True), ("Revision", "B", True), ("Note", "x", False)),
    )
    keys = [k for _c, k, _r, _s, _b in _layout(more)]
    assert keys == ["company", "project", "drawn_by", "date", "field0", "field1", "page"]
    assert box_rect(more).height() == ROW1 + 2 * ROW3  # 5 small cells: grew a row upward
    assert box_rect(more).bottom() == box_rect(plain).bottom()  # still on the corner

    win.project.set_title_block(more)
    v = title_values(win)
    assert v["field0"] == "M. M." and v["field1"] == "B"

    off = TitleBlock(company="ACME", hidden=("project", "date"))
    keys = [k for _c, k, _r, _s, _b in _layout(off)]
    assert keys == ["company", "drawn_by", "page"]
    everything_off = TitleBlock(hidden=("company", "project", "drawn_by", "date", "page"))
    assert box_rect(everything_off).isEmpty()  # only the frame and coordinates remain

    # saved and loaded
    both = TitleBlock(company="ACME", hidden=("date",), fields=(("Revision", "C", True),))
    win.project.set_title_block(both)
    path = tmp_path / "f.cep"
    win.project.save(path)
    win.project.reset()
    win.project.load(path)
    assert win.project.title_block == both


def test_title_block_dialog_adds_removes_and_switches_fields(win):
    from ohmplan.gui.title_block import TitleBlock, TitleBlockDialog

    block = TitleBlock(company="ACME", fields=(("Revision", "A", True),))
    d = TitleBlockDialog(win, block, "Untitled")
    assert len(d.extra) == 1
    d.checks["date"].setChecked(False)  # switch the date off
    d.add_button.click()
    _check, name, value, _remove = d.extra[-1]
    name.setText("Checked by")
    value.setText("M. M.")
    d.add_button.click()  # an empty row is dropped
    d.remove_field(d.extra[0])  # Revision removed
    out = d.value()
    assert out.hidden == ("date",)
    assert out.fields == (("Checked by", "M. M.", True),)
    assert out.company == "ACME" and out.show
    d.show_box.setChecked(False)  # the whole block off
    assert not d.value().show and not d.add_button.isEnabled()


# --- renaming a saved symbol ---
def test_renaming_a_symbol_keeps_its_folder_and_drawing(win, monkeypatch):
    from ohmplan.gui import symbol_panel
    from ohmplan.gui.serialize import item_from_record
    from ohmplan.io.symbol_library import SymbolError

    panel = win.symbol_panel
    panel.move_symbol(win.library.find(LIB, "Resistor"), "Passive")
    old = win.library.find(LIB, "Resistor")
    old_path = old.path
    # one is already placed on the page: it keeps its own copy
    placed = item_from_record({
        "type": "symbol", "name": "Resistor", "library": LIB, "x": 100, "y": 100,
        "angle": 0, "scale": 1, "items": old.items,
    })  # fmt: skip
    win.view.scene().addItem(placed)
    renamed = panel.rename_symbol(old, "Resistor 1/4 W")
    assert renamed.folder == "Passive" and renamed.items == old.items
    assert win.library.find(LIB, "Resistor") is None
    assert win.library.find(LIB, "Resistor 1/4 W").path == renamed.path
    assert not old_path.exists() and renamed.path.exists()
    assert "Resistor 1/4 W" in visible_symbols(panel)
    assert placed.definition.items == old.items  # the page is untouched
    assert panel.tree.currentItem() is not None  # the renamed symbol stays selected
    # changing only the case is fine; another symbol's name is not
    assert panel.rename_symbol(renamed, "RESISTOR 1/4 W").name == "RESISTOR 1/4 W"
    with pytest.raises(SymbolError):
        panel.rename_symbol(win.library.find(LIB, "Diode"), "capacitor")
    with pytest.raises(SymbolError):
        panel.rename_symbol(win.library.find(LIB, "Diode"), "   ")
    assert win.library.find(LIB, "Diode") is not None

    # the dialog, through F2 on the selected row of the open Symbols panel
    win.symbol_dock.show()
    panel.reload(select=win.library.find(LIB, "Diode"))
    monkeypatch.setattr(
        symbol_panel.QInputDialog, "getText", staticmethod(lambda *a, **k: ("LED", True))
    )
    panel.tree.setFocus()
    QTest.keyClick(panel.tree, Qt.Key_F2)
    assert win.library.find(LIB, "LED") is not None and win.library.find(LIB, "Diode") is None


# --- nothing is drawn, moved or placed outside the paper ---
def test_drawing_stops_at_the_edge_of_the_paper(win):
    from ohmplan.gui.constants import PAGE, into_paper, on_paper

    assert on_paper(QPointF(-50, 2000)) == QPointF(0, PAGE.bottom())
    assert into_paper(QRectF(-7, 100, 40, 40), 20) == QPointF(20, 0)
    assert into_paper(QRectF(PAGE.right() - 10, 0, 40, 40), 20) == QPointF(-40, 0)
    assert into_paper(QRectF(10, 10, 40, 40), 20) == QPointF(0, 0)

    # a line drawn off the paper ends at its edge
    win.view.fit_page()
    win.view.set_tool("pen")
    click(win.view, 200, 200)
    click(win.view, -200, 200)
    QTest.mouseClick(win.view.viewport(), Qt.RightButton, pos=win.view.mapFromScene(0, 0))
    (wire,) = wires(win.scene)
    line = wire.line()
    xs = (wire.mapToScene(line.p1()).x(), wire.mapToScene(line.p2()).x())
    assert min(xs) >= PAGE.left() and max(xs) == 200

    # a circle cannot grow over the edge
    win.view.set_tool("circle")
    click(win.view, 100, 300)
    click(win.view, 100, 600)  # 300 away, only 100 to the left edge
    (c,) = circles(win)
    assert c.radius() == 100
    assert c.scene_bounds().left() == PAGE.left()  # it touches the edge, no further


def test_moving_and_pasting_keep_elements_on_the_paper(win):
    from ohmplan.gui.constants import PAGE

    win.view.fit_page()
    item = add_wire(win, 100, 100, 200, 100)
    win.view.set_tool("select")
    drag(win.view, 150, 100, -400, 100)  # dragged far off the left edge
    assert item.scene_bounds().left() == PAGE.left()  # it went as far as it could

    # pasting next to the edge: the copy is moved onto the paper
    win.scene.clearSelection()
    item.setSelected(True)
    win.copy()
    win.paste(at=QPointF(400, 400))
    (p,) = win.view.tools["paste"].place(win.view, QPointF(PAGE.right(), 400))
    assert PAGE.right() - 20 < p.scene_bounds().right() <= PAGE.right()  # moved onto the paper
    QTest.keyClick(win.view, Qt.Key_Escape)


def test_a_symbol_placed_at_the_edge_lands_on_the_paper(win):
    from ohmplan.gui.constants import PAGE
    from ohmplan.gui.items import SymbolItem

    win.view.fit_page()
    win.view.tools["symbol"].set_symbol(win.library.find(LIB, "Resistor"))
    win.view.set_tool("symbol")
    click(win.view, -100, 400)  # beside the paper
    (sym,) = [i for i in win.scene.items() if isinstance(i, SymbolItem) and i.zValue() < 1000]
    assert sym.sceneBoundingRect().left() >= PAGE.left()


def test_the_app_opens_maximized_and_the_paper_follows_the_window(win):
    import inspect

    from ohmplan import app

    assert "showMaximized()" in inspect.getsource(app.main)
    view = win.view
    view.fit_page()
    win.resize(1600, 1000)  # e.g. the window manager maximizing it just after the start
    settle()
    assert view.transform().m11() == pytest.approx(view.min_zoom())
    # after zooming in, resizing keeps your zoom
    view.scale(2, 2)
    view._whole_page = False
    zoom = view.transform().m11()
    win.resize(1300, 900)
    settle()
    assert view.transform().m11() == pytest.approx(zoom)


def test_panning_only_moves_within_the_paper(win):
    from ohmplan.gui.constants import PAGE

    view = win.view
    vp = view.viewport()
    mid = vp.rect().center()

    def pan(dx, dy):
        QTest.mousePress(vp, Qt.MiddleButton, Qt.NoModifier, mid)
        QTest.mouseMove(vp, mid + QPoint(dx // 2, dy // 2))
        QTest.mouseMove(vp, mid + QPoint(dx, dy))
        QTest.mouseRelease(vp, Qt.MiddleButton, Qt.NoModifier, mid + QPoint(dx, dy))
        settle()

    def shown():
        return view.mapToScene(vp.rect()).boundingRect()

    view.fit_page()
    before = shown()
    pan(300, 200)  # the whole paper is in view: nothing moves
    assert shown() == before
    # zoomed in, it pans, but never past the paper's edges (plus the thin margin)
    view.scale(3, 3)
    for _ in range(5):
        pan(400, 400)
    assert shown().left() >= view.sceneRect().left() - 1
    assert shown().top() >= view.sceneRect().top() - 1
    assert view.sceneRect().contains(PAGE)


# --- subfolders in a library ---
def test_library_subfolders_hold_symbols_and_can_be_renamed_and_deleted(tmp_path):
    from ohmplan.io.symbol_library import SymbolError, SymbolLibrary

    lib = SymbolLibrary(tmp_path)
    lib.create_library("Stromlaufpläne")
    assert lib.create_folder("Stromlaufpläne", "Aufgelöst") == "Aufgelöst"
    assert lib.create_folder("Stromlaufpläne", "Schaltgeräte", "aufgelöst") == (
        "Aufgelöst/Schaltgeräte"
    )
    item = {"type": "line", "p1": [0, 0], "p2": [20, 0]}
    sym = lib.save("Stromlaufpläne", "Öffner", [item], folder="Aufgelöst/Schaltgeräte")
    assert sym.folder == "Aufgelöst/Schaltgeräte"
    # a path that does not exist yet is made on the way
    other = lib.save("Stromlaufpläne", "Spule", [item], folder="Zusammenhängend/Spulen")
    assert lib.folders("Stromlaufpläne") == [
        "Aufgelöst",
        "Aufgelöst/Schaltgeräte",
        "Zusammenhängend",
        "Zusammenhängend/Spulen",
    ]
    assert {s.name: s.folder for s in lib.load("Stromlaufpläne")} == {
        "Öffner": "Aufgelöst/Schaltgeräte",
        "Spule": "Zusammenhängend/Spulen",
    }
    lib.move(other, "Aufgelöst/Schaltgeräte")
    assert lib.find("Stromlaufpläne", "Spule").folder == "Aufgelöst/Schaltgeräte"
    # renaming keeps a folder where it is
    assert lib.rename_folder("Stromlaufpläne", "Aufgelöst/Schaltgeräte", "Kontakte") == (
        "Aufgelöst/Kontakte"
    )
    assert lib.find("Stromlaufpläne", "Öffner").folder == "Aufgelöst/Kontakte"
    with pytest.raises(SymbolError):
        lib.create_folder("Stromlaufpläne", "kontakte", "Aufgelöst")  # already there
    with pytest.raises(SymbolError):
        lib.create_folder("Stromlaufpläne", "Tief", "Aufgelöst/Kontakte/Zu")  # no such parent
    lib.create_folder("Stromlaufpläne", "Schütze", "Aufgelöst/Kontakte")  # 3 levels: fine
    with pytest.raises(SymbolError):
        lib.create_folder("Stromlaufpläne", "Zu tief", "Aufgelöst/Kontakte/Schütze")
    lib.delete_folder("Stromlaufpläne", "Aufgelöst")  # with everything inside
    assert lib.load("Stromlaufpläne") == []
    assert lib.folders("Stromlaufpläne") == ["Zusammenhängend", "Zusammenhängend/Spulen"]


def test_panel_shows_subfolders_inside_folders(win, monkeypatch):
    from ohmplan.gui import symbol_panel

    panel = win.symbol_panel
    panel.create_folder("Aufgelöst")
    path = panel.create_folder("Schaltgeräte", "Aufgelöst")
    assert path == "Aufgelöst/Schaltgeräte"
    panel.move_symbol(win.library.find(LIB, "Resistor"), path)
    top = panel.folder_row("Aufgelöst")
    sub = panel.folder_row("aufgelöst/schaltgeräte")
    assert sub.parent() is top
    assert top.text(0) == "Aufgelöst  (1)" and sub.text(0) == "Schaltgeräte  (1)"
    assert "Resistor" in visible_symbols(panel)  # moved: its folders opened
    panel._set_open(top, False)
    assert "Resistor" not in visible_symbols(panel)
    # searching finds it inside closed folders
    panel.search.setText("resis")
    assert "Resistor" in visible_symbols(panel) and not top.isHidden()
    panel.search.setText("")
    # renaming the outer folder keeps what was open open
    panel._set_open(top, True)
    panel.rename_folder("Aufgelöst", "Aufgelöste Darstellung")
    assert panel.folder_row("Aufgelöste Darstellung/Schaltgeräte").isExpanded()
    # the right-click menu offers a subfolder
    monkeypatch.setattr(
        symbol_panel.QInputDialog, "getText", staticmethod(lambda *a, **k: ("Schütze", True))
    )
    panel.new_folder_dialog("Aufgelöste Darstellung/Schaltgeräte")
    assert panel.folder_row("Aufgelöste Darstellung/Schaltgeräte/Schütze") is not None
    panel.delete_folder("Aufgelöste Darstellung", confirm=False)
    assert win.library.find(LIB, "Resistor") is None


# --- mirroring (M, Shift+M) ---
def test_mirror_selection_horizontally_and_vertically_with_undo(win):
    from ohmplan.gui.items import SemicircleItem

    a = add_wire(win, 100, 100, 200, 140, selected=True)
    arc = SemicircleItem(QPointF(100, 200), QPointF(140, 200))  # arc above (left of p1 -> p2)
    win.scene.addItem(arc)
    arc.setSelected(True)
    assert win.mirror(True)  # around x = 150 (the middle of 100..200)
    assert a.line() == QLineF(200, 100, 100, 140)
    top = arc.mapRectToScene(arc.shape().boundingRect())
    assert top.center().x() == pytest.approx(180, abs=1) and top.top() < 200  # still above
    assert win.mirror(False)  # around y = 150, the middle of 100..200
    assert {a.line().p1().y(), a.line().p2().y()} == {200.0, 160.0}
    win.scene.undo_stack.undo()
    win.scene.undo_stack.undo()
    assert a.line() == QLineF(100, 100, 200, 140)
    assert win.scene.undo_stack.undoText() == ""
    win.scene.clearSelection()
    assert not win.mirror(True)  # nothing selected: a hint, no undo step


def test_mirror_symbol_in_place_keeps_text_readable_and_is_saved(win, tmp_path):
    from ohmplan.gui.items import SymbolGeom, TextItem
    from ohmplan.gui.serialize import scene_primitives

    items = [{"type": "line", "p1": [0, 0], "p2": [40, 0]}, {"type": "text", "text": "A1",
             "x": 30, "y": -10}]  # fmt: skip
    win.library.save("K", "Arm", items)
    win.symbol_panel.reload_libraries()
    s = place_symbol(win, "Arm", 200, 200, library="K")
    QTest.keyClick(win.view, Qt.Key_Escape)  # done placing: M now mirrors the selection
    s.setSelected(True)
    assert win.mirror(True)
    assert s.geometry() == SymbolGeom(200, 200, 0, 1, True)  # in place, around its point
    parts = scene_primitives(s)
    (line,) = [d for d in parts if d["type"] == "line"]
    assert sorted([line["p1"][0], line["p2"][0]]) == [160.0, 200.0]  # now to the left
    (text,) = [d for d in parts if d["type"] == "text"]
    assert (text["x"], text["y"], text["angle"]) == (170.0, 190.0, 0.0)  # moved, not backwards
    (label,) = [c for c in s.childItems() if isinstance(c, TextItem)]
    assert label.sceneTransform().m11() > 0  # drawn left to right
    assert win.mirror(False)  # top and bottom: the same as mirrored left-right, turned 180°
    assert s.geometry() == SymbolGeom(200, 200, 180, 1, False)
    win.mirror(True)  # mirrored and turned 180°: the text is still upright, not upside down
    assert label.sceneTransform().m11() > 0 and label.sceneTransform().m22() > 0
    win.mirror(True)
    win.mirror(True)
    path = tmp_path / "m.cep"
    assert win.save_to(path)
    win.project.load(path)
    (again,) = symbols_on_canvas(win)
    assert again.geometry() == SymbolGeom(200, 200, 180, 1, True)


def test_mirror_while_placing_a_symbol_and_pasting(win):
    from ohmplan.gui.items import SymbolGeom

    panel, view = win.symbol_panel, win.view
    panel.activate(panel._rows[panel._id(win.library.find(LIB, "Resistor"))])
    QTest.mouseMove(view.viewport(), view.mapFromScene(QPointF(203, 197)))
    win.mirror(True)
    QTest.keyClick(view, Qt.Key_R)  # still turns: flipped first, then turned
    assert view.tools["symbol"]._ghost.geometry() == SymbolGeom(200, 200, 90, 1, True)
    click(view, 200, 200)
    assert symbols_on_canvas(win)[-1].geometry() == SymbolGeom(200, 200, 90, 1, True)
    QTest.keyClick(view, Qt.Key_Escape)
    win.scene.clearSelection()
    add_wire(win, 100, 400, 200, 440, selected=True)
    win.copy()
    win.paste(at=QPointF(500, 500))
    win.mirror(True)
    (w,) = win.view.tools["paste"].place(view, QPointF(500, 500))
    QTest.keyClick(view, Qt.Key_Escape)
    # the copy's middle (on the grid: 160, 420) went to the mouse, mirrored left-right
    assert w.line() == QLineF(560, 480, 460, 520)


def test_mirror_menu_entries_and_keys(win):
    actions = {a.text(): a for m in win.findChildren(QMenu) for a in m.actions()}
    assert actions["&Mirror horizontally"].shortcut() == QKeySequence("M")
    assert actions["Mirror &vertically"].shortcut() == QKeySequence("Shift+M")


# --- arc (center, start, end) and curve through points ---
def test_arc_tool_quarter_door_swing_undo_turn_save(win, tmp_path):
    from PySide6.QtGui import QTransform

    from ohmplan.gui.items import ArcItem, fillable
    from ohmplan.gui.serialize import page_records, scene_primitives

    view = win.view
    QTest.keyClick(view, Qt.Key_A)
    assert view.tool is view.tools["arc"]
    click(view, 300, 300)  # the center (the door's hinge)
    click(view, 400, 300)  # the start: 100 to the right
    for x, y in ((395, 270), (370, 230), (330, 205), (302, 199)):  # around, counterclockwise
        hover(view, x, y)
    click(view, 302, 199)  # the end: 90° (snapped), straight up
    (arc,) = [i for i in win.scene.items() if isinstance(i, ArcItem)]
    g = arc.geometry()
    assert (g.start, g.span) == (0, 90)
    path = arc._path
    assert path.pointAtPercent(0) == QPointF(400, 300)
    end = path.pointAtPercent(1)
    assert (end.x(), end.y()) == pytest.approx((300, 200), abs=1e-6)
    mid = path.pointAtPercent(0.5)  # on the circle
    assert QLineF(QPointF(300, 300), mid).length() == pytest.approx(100, abs=0.1)
    assert not fillable(arc)
    win.scene.undo_stack.undo()
    assert arc.scene() is None
    win.scene.undo_stack.redo()
    # the other way around (clockwise), a half circle
    click(view, 600, 300)
    click(view, 700, 300)
    for x, y in ((690, 340), (640, 395), (600, 400), (560, 395), (510, 340), (500, 301)):
        hover(view, x, y)
    click(view, 500, 301)
    arcs = [i for i in win.scene.items() if isinstance(i, ArcItem) and i is not arc]
    assert [(a.geometry().start, a.geometry().span) for a in arcs] == [(0, -180)]
    # stretched: part of an oval; mirrored and saved as it is
    flat = ArcItem.mapped_geometry(g, QTransform.fromScale(2, 1))
    assert ArcItem(flat)._path.pointAtPercent(0) == QPointF(800, 300)
    records = page_records(win.scene)
    assert {d["type"] for d in records} == {"arc"}
    assert win.save_to(tmp_path / "arc.cep")
    win.project.load(tmp_path / "arc.cep")
    assert page_records(win.scene) == records
    arc2 = next(i for i in win.scene.items() if isinstance(i, ArcItem))
    arc2.setSelected(True)
    sym = win.symbol_panel.save_selection("Door", "Shapes")
    placed = place_symbol(win, "Door", 200, 600, library="Shapes")
    assert sym.items[0]["type"] == "arc"
    assert [d["type"] for d in scene_primitives(placed)] == ["arc"]


def test_arc_tool_steps_back_with_right_click(win):
    from ohmplan.gui.items import ArcItem

    view = win.view
    view.set_tool("arc")
    tool = view.tools["arc"]
    click(view, 300, 300)
    click(view, 400, 300)
    assert tool.radius_point is not None
    QTest.keyClick(view, Qt.Key_Escape)  # back to choosing the start
    assert tool.radius_point is None and tool.start == QPointF(300, 300)
    QTest.keyClick(view, Qt.Key_Escape)  # nothing started
    assert tool.start is None
    QTest.keyClick(view, Qt.Key_Escape)  # back to Select
    assert view.tool is view.tools["select"]
    assert not [i for i in win.scene.items() if isinstance(i, ArcItem)]


# --- half ellipse ---
def test_half_ellipse_draw_stretch_mirror_save_explode(win, tmp_path):
    from PySide6.QtGui import QTransform

    from ohmplan.gui.items import HalfEllipseItem, fillable
    from ohmplan.gui.serialize import page_records, scene_primitives

    view = win.view
    view.set_tool("halfellipse")
    click(view, 200, 200)
    click(view, 400, 280)  # a box 200 wide, 80 high
    (h,) = [i for i in win.scene.items() if isinstance(i, HalfEllipseItem)]
    b = h.scene_bounds()
    assert (b.left(), b.top(), b.width(), b.height()) == pytest.approx((200, 200, 200, 80), abs=0.5)
    path = h.path()  # an arc: its ends at the bottom corners, high in the middle, open below
    assert path.pointAtPercent(0) == QPointF(200, 280) and path.pointAtPercent(1) == QPointF(
        400, 280
    )
    assert path.pointAtPercent(0.5).y() == pytest.approx(200, abs=0.5)
    assert not fillable(h) and h.fill_color is None
    tall = HalfEllipseItem.mapped_geometry(h.geometry(), QTransform.fromScale(0.5, 2))
    tb = HalfEllipseItem(tall.pts).scene_bounds()  # any proportions, not a half circle
    assert (tb.width(), tb.height()) == pytest.approx((100, 160), abs=0.5)
    view.set_tool("select")
    h.setSelected(True)
    win.mirror(False)  # the open side is now at the top
    assert h.path().pointAtPercent(0.5).y() == pytest.approx(280, abs=0.5)
    records = page_records(win.scene)
    assert records[0]["type"] == "halfellipse" and "fill" not in records[0]
    assert win.save_to(tmp_path / "h.cep")
    win.project.load(tmp_path / "h.cep")
    assert page_records(win.scene) == records
    win.scene.items()[0].setSelected(True)
    sym = win.symbol_panel.save_selection("Arch", "Shapes")
    assert sym.items[0]["type"] == "halfellipse"
    placed = place_symbol(win, "Arch", 600, 400, library="Shapes")
    assert [d["type"] for d in scene_primitives(placed)] == ["halfellipse"]


# --- arrows scale with their head ---
def test_arrow_resizes_like_a_shape_head_included(win, tmp_path):
    from ohmplan.gui.items import ArrowItem, arrow_head_size
    from ohmplan.gui.serialize import page_records

    view = win.view
    view.set_tool("arrow")
    click(view, 200, 300)
    click(view, 400, 300)
    QTest.keyClick(view, Qt.Key_Escape)
    (a,) = [i for i in win.scene.items() if isinstance(i, ArrowItem)]
    usual = arrow_head_size(a.style.width)
    assert a.head_scale == 1
    assert page_records(win.scene)[0].get("head") is None  # the usual head is not stored
    view.set_tool("select")
    a.setSelected(True)
    sel = win.scene.selection
    sel.rebuild_now()
    assert sel._box is not None and len(sel._handles) == 8  # a box, like the shapes
    b = a.scene_bounds()
    assert b.height() == pytest.approx(usual * 0.8, abs=0.01)  # the box takes in the head
    # dragging a corner to twice the size: the line and the head both double
    handle = next(h for h in sel._handles if h.kind == "corner" and h.index == 2)
    start = handle.pos()
    corner = sel._corners(sel._tight())[2]
    anchor = sel._corners(sel._tight())[0]
    sel.begin_drag(handle, start)
    sel.drag(start + (corner - anchor), False)
    sel.end_drag()
    assert a.line().length() == pytest.approx(400, abs=1)
    assert a.head_scale == pytest.approx(2, abs=0.01)
    assert win.scene.undo_stack.undoText() == "Resize"
    win.scene.undo_stack.undo()
    assert a.head_scale == 1 and a.line().length() == 200
    win.scene.undo_stack.redo()
    win.mirror(True)  # turning and mirroring keep the head's size
    assert a.head_scale == pytest.approx(2, abs=0.01)
    records = page_records(win.scene)
    assert records[0]["head"] == pytest.approx(2, abs=0.01)
    assert win.save_to(tmp_path / "arrow.cep")
    win.project.load(tmp_path / "arrow.cep")
    assert page_records(win.scene) == records


# --- toolbar order, and the Pen tool's big crosshair ---
def test_symbol_libraries_button_comes_before_text(win):
    texts = toolbar_texts(win)
    symbols = win.symbol_dock.toggleViewAction().text()
    assert texts.index(symbols) + 1 == texts.index("Text")
    assert texts.index("Fill") < texts.index(symbols) or "Fill" not in texts


def test_pen_shows_a_big_crosshair_on_the_grid(win):
    from PySide6.QtCore import QEvent

    view = win.view
    view.set_tool("select")
    hover(view, 203, 298)
    assert view.crosshair() is None  # only the Pen tool has it
    view.set_tool("pen")
    assert view.viewport().cursor().shape() == Qt.BlankCursor
    hover(view, 203, 298)
    assert view.crosshair() == QPointF(200, 300)  # through the grid point the line snaps to
    # its lines go across the whole drawing area
    image = view.viewport().grab().toImage()
    p = view.mapFromScene(QPointF(200, 300))
    for x in (2, image.width() // dpr(view) - 3):
        assert image.pixelColor(x * dpr(view), p.y() * dpr(view)).blue() > 150
    # a line drawn along the crosshair stays visible: the crosshair lies under it. Zoomed in,
    # so the line is several pixels wide: its color then does not depend on the window's size
    view.resetTransform()
    view.scale(3, 3)
    view._zoom_changed()
    view.centerOn(280, 300)
    click(view, 200, 300)
    hover(view, 363, 298)
    settle()
    image = view.viewport().grab().toImage()
    ratio = view.viewport().devicePixelRatioF()  # (1.25 or 1.5 on some screens)
    mid = view.mapFromScene(QPointF(300, 300)) * ratio
    color = image.pixelColor(mid)
    # dark: the line (a little see-through while drawing), not the bright blue crosshair
    assert color.blue() < 120, color.name()
    click(view, 360, 300)
    QTest.keyClick(view, Qt.Key_Escape)
    from ohmplan.gui.serialize import page_records

    assert page_records(win.scene)  # the line was drawn; the crosshair is not part of the page
    assert all(r["type"] == "line" for r in page_records(win.scene))
    QApplication.sendEvent(view, QEvent(QEvent.Leave))
    assert view.crosshair() is None  # the mouse left the window: gone
    hover(view, 203, 298)
    view.set_tool("select")
    assert view.crosshair() is None


def dpr(view):
    return round(view.viewport().devicePixelRatioF())


def test_bucket_fills_rings_with_very_narrow_gaps(win):
    """Three nested boxes of thin lines, 0.625 mm apart at the top and bottom (only 0.375 mm
    free between the lines): each ring is filled all around, the strips included."""
    from PySide6.QtGui import QPainterPath, QPolygonF

    from ohmplan.gui.fill import region_at

    _keep = [
        add_box(win, 300, 180, 440, 300),
        add_box(win, 305, 182.5, 435, 297.5),
        add_box(win, 310, 185, 430, 295),
    ]
    rings = (
        ((302.5, 240), [(370, 181.25), (370, 298.75), (302.5, 240), (437.5, 240)]),
        ((307.5, 240), [(370, 183.75), (370, 296.25), (307.5, 240), (432.5, 240)]),
    )
    for click_at, sides in rings:
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        for poly in region_at(win.scene, QPointF(*click_at)):
            path.addPolygon(QPolygonF([QPointF(*p) for p in poly]))
            path.closeSubpath()
        assert all(path.contains(QPointF(*p)) for p in sides)
        assert not path.contains(QPointF(370, 240))  # the inside stays empty


# --- names of placed symbols (E1, E2...) ---
def place_new(win, name, x, y, rotations=0):
    """Places a symbol and returns exactly the one that was added."""
    before = set(symbols_on_canvas(win))
    place_symbol(win, name, x, y, rotations)
    (new,) = set(symbols_on_canvas(win)) - before
    return new


def name_symbol(win, item, text):
    """Types a symbol's name in the panel on the right."""
    win.view.set_tool("select")
    win.scene.clearSelection()
    item.setSelected(True)
    settle()
    name = win.side_panel.symbol.name
    name.setText(text)
    name.editingFinished.emit()


def test_symbols_are_named_by_hand_and_the_name_is_shown(win, tmp_path):
    a = place_new(win, "Resistor", 200, 200)
    b = place_new(win, "Resistor", 300, 200)
    assert (a.ref(), b.ref()) == ("", "")  # placed without a name: the user types it
    assert a.ref_bounds() is None
    name_symbol(win, a, "-R1")
    # the name is shown upright to the right of the symbol, also when it is turned
    ra, box = a.ref_bounds(), a.scene_bounds()
    from ohmplan.gui.items import REF_GAP

    assert abs(ra.left() - box.right() - REF_GAP) < 1  # right next to it
    assert abs(ra.center().y() - box.center().y()) < 1
    turned = place_new(win, "Resistor", 200, 400, rotations=1)
    name_symbol(win, turned, "-R3")
    r = turned.ref_bounds()
    st = turned._label("ref").sceneTransform()
    assert abs(st.m12()) < 1e-6 and st.m11() > 0  # still upright, left to right
    assert abs(r.left() - turned.scene_bounds().right() - REF_GAP) < 1
    # saved and opened again with the names
    assert win.save_to(tmp_path / "refs.cep")
    win.project.load(tmp_path / "refs.cep")
    assert sorted(i.ref() for i in symbols_on_canvas(win)) == ["", "-R1", "-R3"]


def test_pasted_symbols_keep_their_names_and_names_can_be_changed(win):
    a = place_new(win, "Resistor", 200, 200)
    name_symbol(win, a, "-R1")
    win.view.set_tool("select")
    win.scene.clearSelection()
    a.setSelected(True)
    win.copy()
    (copy,) = paste_at(win, QPointF(400, 300))
    assert copy.ref() == "-R1"  # never renumbered: the user names each symbol
    name_symbol(win, copy, "  -R 7 ")  # spaces tidied
    assert copy.ref() == "-R 7"
    name_symbol(win, copy, "R7")
    win.scene.undo_stack.undo()
    assert copy.ref() == "-R 7"
    name_symbol(win, copy, "")  # no name at all
    assert copy.ref() == "" and copy.ref_bounds() is None


def test_double_click_on_a_symbol_asks_for_nothing(win, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    asked = []
    monkeypatch.setattr(
        QInputDialog, "getText", staticmethod(lambda *a, **k: asked.append(a) or ("R9", True))
    )
    a = place_new(win, "Resistor", 200, 200)
    name_symbol(win, a, "R1")
    win.view.set_tool("select")
    count, place = win.scene.undo_stack.count(), a.geometry()
    for spot in (a.scene_bounds().center(), a.ref_bounds().center()):  # the symbol, its name
        point = win.view.mapFromScene(spot)
        QTest.mouseClick(win.view.viewport(), Qt.LeftButton, Qt.NoModifier, point)
        QTest.mouseDClick(win.view.viewport(), Qt.LeftButton, Qt.NoModifier, point)
        assert not asked and a.ref() == "R1" and a.isSelected()
    assert win.scene.undo_stack.count() == count and a.geometry() == place  # nothing changed
    assert win.side_panel.symbol.name.isVisible()  # the name is typed here


def test_symbol_names_are_checked():
    from ohmplan.io.project_file import validate_record

    line = {"type": "line", "p1": [0, 0], "p2": [20, 0]}
    record = {"type": "symbol", "name": "Lamp", "library": "L", "x": 0, "y": 0, "items": [line]}
    assert validate_record({**record, "ref": " E1 "})["ref"] == "E1"
    assert validate_record(record)["ref"] == ""  # older files have no names
    assert validate_record({**record, "letter": "e"})["letter"] == "E"
    assert validate_record({**record, "letter": "E1?"})["letter"] == ""  # still opens
    with pytest.raises(SymbolError):
        validate_record({**record, "ref": "x" * 41})


def test_library_symbol_fields_are_given_to_new_copies(win, tmp_path):
    from ohmplan.io.symbol_library import SymbolError, check_field_labels

    resistor = win.library.find(LIB, "Resistor")
    fields = ["Wert", " Leistung ", "wert", ""]
    win.library.save(LIB, "Resistor", resistor.items, fields=fields)
    assert win.library.find(LIB, "Resistor").fields == ["Wert", "Leistung"]  # no doubles
    win.library.rename(win.library.find(LIB, "Resistor"), "Widerstand")
    win.symbol_panel.reload()
    assert win.library.find(LIB, "Widerstand").fields == ["Wert", "Leistung"]  # kept
    with pytest.raises(SymbolError):
        check_field_labels(["x" * 61])
    a = place_new(win, "Widerstand", 200, 200)
    a.set_ref("R1")  # named by hand
    assert [(f.label, f.value) for f in a.fields()] == [("Wert", ""), ("Leistung", "")]
    # empty fields are not drawn: only the name shows
    assert a.text_bounds(0) is None and a.ref_bounds() is not None


def test_symbol_panel_changes_name_and_fields_with_undo(win):
    a = place_new(win, "Resistor", 200, 200)
    a.set_ref("F1")  # named by hand
    win.view.set_tool("select")
    win.scene.clearSelection()
    a.setSelected(True)
    settle()
    props = win.side_panel.symbol
    assert win.side_panel.isVisible() and props.isVisible() and props.item is a
    assert props.name.text() == "F1"
    props.add_field("Nennstrom", "16 A")
    props.add_field("Bemessungsfehlerstrom", "30 mA")
    assert [f.value for f in a.fields()] == ["16 A", "30 mA"]
    # the values are drawn under the name, one under the other, right of the symbol
    name, first, second = a.ref_bounds(), a.text_bounds(0), a.text_bounds(1)
    assert abs(name.left() - first.left()) < 0.5 and name.bottom() <= first.top() + 0.5
    assert first.bottom() <= second.top() + 0.5
    assert abs((name.top() + second.bottom()) / 2 - a.scene_bounds().center().y()) < 1
    # typed in the panel
    _label, value, show, _rm = props.rows[0]
    value.setText(" 10   A ")
    value.editingFinished.emit()
    assert a.fields()[0].value == "10 A"
    show.setChecked(False)  # kept, but not drawn
    assert a.fields()[0].show is False and a.text_bounds(0) is None
    props.name.setText("-F3")
    props.name.editingFinished.emit()
    assert a.ref() == "-F3"
    props.remove_field(1)
    assert len(a.fields()) == 1 and len(props.rows) == 1
    for _ in range(4):
        win.scene.undo_stack.undo()
    assert [(f.value, f.show) for f in a.fields()] == [("16 A", True), ("30 mA", True)]
    assert a.ref() == "F1"
    # nothing or two things selected: the symbol part closes
    win.scene.clearSelection()
    settle()
    assert props.item is None and not win.side_panel.isVisible()


def test_symbol_texts_are_dragged_on_the_drawing_and_saved(win, tmp_path):
    a = place_new(win, "Resistor", 200, 200)
    a.set_ref("Q1")  # named by hand
    win.view.set_tool("select")
    a.setSelected(True)
    win.side_panel.symbol.add_field("Nennstrom", "16 A")
    geom = a.geometry()
    r = a.ref_bounds()
    start = r.center()
    drag(win.view, start.x(), start.y(), start.x() + 31, start.y() - 42)
    moved = a.ref_bounds()
    # only the name moved, on the fine grid; the symbol and its value stayed
    assert a.geometry() == geom
    dx, dy = moved.left() - r.left(), moved.top() - r.top()
    step = win.scene.step(True)
    assert abs(dx / step - round(dx / step)) < 1e-3 and abs(dy / step - round(dy / step)) < 1e-3
    assert dx > 20 and dy < -30
    assert a.texts().ref_at is not None and a.fields()[0].at is None
    # the moved name goes along when the symbol moves, and stays upright when it turns
    c = a.scene_bounds().center()
    drag(win.view, c.x() - 3, c.y(), c.x() + 37, c.y())
    assert abs(a.ref_bounds().left() - moved.left() - 40) < 0.5
    # undo puts it back
    win.scene.undo_stack.undo()
    win.scene.undo_stack.undo()
    assert abs(a.ref_bounds().left() - r.left()) < 0.5
    win.scene.undo_stack.redo()
    # saved and opened again
    assert win.save_to(tmp_path / "texts.cep")
    win.project.load(tmp_path / "texts.cep")
    (b,) = symbols_on_canvas(win)
    assert b.ref() == "Q1" and b.texts().ref_at == a.texts().ref_at
    assert [(f.label, f.value) for f in b.fields()] == [("Nennstrom", "16 A")]
    # reset puts every text back next to the symbol
    b.setSelected(True)
    settle()
    win.side_panel.symbol.reset_positions()
    assert b.texts().ref_at is None
    assert abs(b.ref_bounds().left() - b.scene_bounds().right() - 6.0) < 1


def test_project_file_checks_symbol_fields():
    from ohmplan.io.project_file import validate_record
    from ohmplan.io.symbol_library import SymbolError

    base = {
        "type": "symbol", "name": "S", "library": "L", "x": 0, "y": 0, "angle": 0, "scale": 1,
        "items": [{"type": "line", "p1": [0, 0], "p2": [10, 0]}],
    }  # fmt: skip
    ok = validate_record({
        **base, "ref": "F1", "ref_at": [12, -4],
        "fields": [{"label": "In", "value": "16 A", "show": False, "at": [3, 4]}],
    })  # fmt: skip
    assert ok["ref_at"] == [12, -4] and ok["fields"][0]["show"] is False
    for bad in (
        {"ref_at": [1]},
        {"fields": "x"},
        {"fields": [{"label": "a\nb"}]},
        {"fields": [{"label": "x", "value": "y" * 61}]},
    ):
        with pytest.raises(SymbolError):
            validate_record({**base, **bad})


def test_a_value_under_a_handle_is_dragged_not_the_handle(win):
    a = place_new(win, "Resistor", 200, 200)
    a.set_ref("Q1")  # named by hand
    win.view.set_tool("select")
    win.scene.clearSelection()
    a.setSelected(True)
    win.side_panel.symbol.add_field("Nennstrom", "40 A")  # the first field (index 0)
    settle()
    geom, value = a.geometry(), a.text_bounds(0)
    p = QPointF(value.left() + 2, value.center().y())
    drag(win.view, p.x(), p.y(), p.x() + 40, p.y() + 40)
    assert a.geometry() == geom  # not resized
    assert a.fields()[0].at is not None
    assert abs(a.text_bounds(0).left() - value.left() - 40) < 0.5


def test_the_add_field_button_adds_an_empty_field(win):
    a = place_new(win, "Resistor", 200, 200)
    a.set_ref("Q1")  # named by hand
    win.view.set_tool("select")
    win.scene.clearSelection()
    a.setSelected(True)
    settle()
    props = win.side_panel.symbol
    QTest.mouseClick(props.add_btn, Qt.LeftButton)
    QTest.mouseClick(props.add_btn, Qt.LeftButton)
    settle()
    assert [(f.label, f.value) for f in a.fields()] == [("", ""), ("", "")]
    assert len(props.rows) == 2


def test_contacts_get_movable_contact_numbers(win, tmp_path):
    from ohmplan.io.symbol_library import SymbolError, check_contact

    assert check_contact("NC") == "NC"
    with pytest.raises(SymbolError):
        check_contact("XY")
    resistor = win.library.find(LIB, "Resistor")  # stands in for a drawn Schließer
    win.library.save(LIB, "Resistor", resistor.items, contact="NO")
    win.library.rename(win.library.find(LIB, "Resistor"), "Schließer")
    win.symbol_panel.reload()
    assert win.library.find(LIB, "Schließer").contact == "NO"  # kept
    a = place_new(win, "Schließer", 200, 200, rotations=1)  # standing
    a.set_ref("Q1")  # named by hand
    assert a.texts().terminals == ("13", "14")
    # the numbers sit left of its leads, at its top and its bottom, upright
    box, t1, t2 = a.scene_bounds(), a.text_bounds("t1"), a.text_bounds("t2")
    assert 0 < 200 - t1.right() < 5 and 0 < 200 - t2.right() < 5
    assert abs(t1.top() - box.top()) < 1 and abs(t2.bottom() - box.bottom()) < 1
    st = a._label("t1").sceneTransform()
    assert abs(st.m12()) < 1e-6 and st.m11() > 0
    win.view.set_tool("select")
    win.scene.clearSelection()
    a.setSelected(True)
    settle()
    # not in the panel for now; a change there leaves the numbers alone
    props = win.side_panel.symbol
    assert not hasattr(props, "contact")
    props.name.setText("K1")
    props.name.editingFinished.emit()
    assert a.ref() == "K1" and a.texts().terminals == ("13", "14")
    # dragged like the name; saved and opened again
    c = a.text_bounds("t2").center()
    drag(win.view, c.x(), c.y(), c.x() - 20, c.y() + 20)
    assert a.texts().terminals_at[1] is not None and a.texts().terminals_at[0] is None
    assert win.save_to(tmp_path / "contact.cep")
    win.project.load(tmp_path / "contact.cep")
    (b,) = symbols_on_canvas(win)
    assert b.definition.contact == "NO"
    assert b.texts().terminals == ("13", "14")
    assert b.texts().terminals_at == a.texts().terminals_at


def test_library_menu_has_no_fields_or_contact(win, monkeypatch):
    from ohmplan.gui import symbol_panel

    texts = []

    class ClosedMenu(QMenu):  # a real menu would wait for a click
        def exec(self, *_args):
            texts.extend(a.text() for a in self.actions())

    monkeypatch.setattr(symbol_panel, "QMenu", ClosedMenu)
    panel = win.symbol_panel
    panel.reload(select=win.library.find(LIB, "Resistor"))
    row = panel.tree.currentItem()
    panel.tree.scrollToItem(row)
    panel._context_menu(panel.tree.visualItemRect(row).center())
    assert "Rename…" in texts and "Delete" in texts
    assert not any(t.startswith(("Fields", "Contact")) for t in texts)


def test_an_oeffner_gets_11_12_and_lying_numbers_go_above_its_ends(win):
    resistor = win.library.find(LIB, "Resistor")
    win.library.save(LIB, "Resistor", resistor.items, contact="NC")
    win.symbol_panel.reload()
    a = place_new(win, "Resistor", 200, 200)  # lying (wider than high)
    assert a.texts().terminals == ("11", "12")
    box, t1, t2 = a.scene_bounds(), a.text_bounds("t1"), a.text_bounds("t2")
    assert 0 < 200 - t1.bottom() < 5 and 0 < 200 - t2.bottom() < 5
    assert abs(t1.left() - box.left()) < 1 and abs(t2.right() - box.right()) < 1


def _builtin_setup(tmp_path):
    """A built-in library "Elektrotechnik" with the test symbols, and a user library."""
    builtin = tmp_path / "builtin"
    shutil.copytree(TEST_LIBRARY, builtin / "Elektrotechnik")
    shutil.copytree(TEST_LIBRARY, tmp_path / "user" / LIB)
    (tmp_path / "user" / "elektrotechnik").mkdir()  # same name: hidden by the built-in one
    return builtin, tmp_path / "user"


def test_builtin_libraries_are_locked_in_an_installed_program(tmp_path):
    from ohmplan.io.symbol_library import SymbolLibrary, builtin_is_editable

    builtin, user = _builtin_setup(tmp_path)
    lib = SymbolLibrary(user, builtin, builtin_editable=False)
    assert lib.libraries() == ["Elektrotechnik", LIB]  # built-in first, no double
    assert lib.is_builtin("elektrotechnik") and not lib.is_editable("Elektrotechnik")
    assert lib.is_editable(LIB) and not lib.is_builtin(LIB)
    resistor = lib.find("Elektrotechnik", "Resistor")
    assert resistor is not None and resistor.path.parent == builtin / "Elektrotechnik"
    before = sorted(p.name for p in (builtin / "Elektrotechnik").rglob("*"))
    attempts = [
        lambda: lib.save("Elektrotechnik", "Neu", resistor.items),
        lambda: lib.rename(resistor, "Anders"),
        lambda: lib.save("Elektrotechnik", "Resistor", resistor.items, fields=["Wert"]),
        lambda: lib.delete(resistor),
        lambda: lib.move(resistor, "Ordner"),
        lambda: lib.create_folder("Elektrotechnik", "Ordner"),
        lambda: lib.import_file("Elektrotechnik", resistor.path),
        lambda: lib.rename_library("Elektrotechnik", "Anders"),
        lambda: lib.delete_library("Elektrotechnik"),
    ]
    for attempt in attempts:
        with pytest.raises(SymbolError):
            attempt()
    assert sorted(p.name for p in (builtin / "Elektrotechnik").rglob("*")) == before
    # the program is not in a project folder here
    assert not builtin_is_editable(builtin / "x" / "y" / "z")


def test_builtin_libraries_are_edited_in_the_project_folder(tmp_path):
    from ohmplan.io.symbol_library import SymbolLibrary

    builtin, user = _builtin_setup(tmp_path)
    lib = SymbolLibrary(user, builtin, builtin_editable=True)
    resistor = lib.find("Elektrotechnik", "Resistor")
    saved = lib.save("Elektrotechnik", "Schließer", resistor.items, folder="Schaltgeräte")
    assert saved.path.parent == builtin / "Elektrotechnik" / "Schaltgeräte"
    lib.save("Elektrotechnik", "Schließer", saved.items, contact="NO")
    assert lib.find("Elektrotechnik", "Schließer").contact == "NO"
    with pytest.raises(SymbolError):  # never renamed or deleted from the app
        lib.delete_library("Elektrotechnik")
    assert not (user / "elektrotechnik" / "schliesser.json").exists()


def test_symbol_panel_shows_a_locked_builtin_library(app, tmp_path):
    builtin, user = _builtin_setup(tmp_path)
    w = MainWindow(library_dir=user, builtin_dir=builtin, builtin_editable=False)
    w.ask_to_save = False
    w.show()
    app.processEvents()
    try:
        panel = w.symbol_panel
        panel.library_box.setCurrentText("Elektrotechnik")
        app.processEvents()
        assert not panel.editable() and not panel.builtin_note.isHidden()
        assert "not changed" in panel.builtin_note.text()
        assert not panel.rename_btn.isEnabled() and not panel.delete_btn.isEnabled()
        assert not panel.folder_btn.isEnabled() and not panel.tree.dragEnabled()
        # its symbols are placed as usual
        place_symbol(w, "Resistor", 200, 200, library="Elektrotechnik")
        assert len(symbols_on_canvas(w)) == 1
        # an own library: everything as before
        panel.library_box.setCurrentText(LIB)
        app.processEvents()
        assert panel.editable() and panel.builtin_note.isHidden()
        assert panel.rename_btn.isEnabled() and panel.folder_btn.isEnabled()
        # editable in the project folder: changes allowed, but no renaming or deleting
        w2 = MainWindow(library_dir=user, builtin_dir=builtin, builtin_editable=True)
        w2.symbol_panel.library_box.setCurrentText("Elektrotechnik")
        p2 = w2.symbol_panel
        assert p2.editable() and p2.folder_btn.isEnabled() and not p2.delete_btn.isEnabled()
        assert "project folder" in p2.builtin_note.text()
        w2.close()
    finally:
        w.close()


def test_symbol_texts_grow_with_the_symbol_and_their_own_size(win, tmp_path):
    from dataclasses import replace

    from ohmplan.gui.items import REF_GAP
    from ohmplan.io.project_file import validate_record

    a = place_new(win, "Resistor", 200, 200)
    a.set_ref("R1")  # named by hand
    a.set_texts(replace(a.texts(), fields=(replace_field("Wert", "10k"),)))
    h1, w1 = a.ref_bounds().height(), a.text_bounds(0).width()
    # scaled to double size: the texts, their gap and their places double too
    g = a.geometry()
    a.set_geometry(replace(g, scale=2.0))
    assert abs(a.ref_bounds().height() - 2 * h1) < 0.5
    assert abs(a.text_bounds(0).width() - 2 * w1) < 0.5
    assert abs(a.ref_bounds().left() - a.scene_bounds().right() - 2 * REF_GAP) < 1
    st = a._label("ref").sceneTransform()
    assert abs(st.m12()) < 1e-6 and st.m11() > 0  # still upright
    # a dragged name keeps its place relative to the symbol when it is scaled
    win.view.set_tool("select")
    win.scene.clearSelection()
    a.setSelected(True)
    c = a.ref_bounds().center()
    drag(win.view, c.x(), c.y(), c.x() + 40, c.y() - 40)
    left2 = a.ref_bounds().left() - a.scenePos().x()
    a.set_geometry(replace(a.geometry(), scale=1.0))
    assert abs((a.ref_bounds().left() - a.scenePos().x()) - left2 / 2) < 0.5
    # their own size, set in the panel: 200 % = twice as big, with undo
    settle()
    props = win.side_panel.symbol
    assert props.text_size.value() == 100
    props.text_size.setValue(200)
    assert a.texts().size == 2.0 and abs(a.ref_bounds().height() - 2 * h1) < 0.5
    win.scene.undo_stack.undo()
    assert a.texts().size == 1.0 and abs(a.ref_bounds().height() - h1) < 0.5
    win.scene.undo_stack.redo()
    assert props.text_size.value() == 200
    # saved and opened again
    assert win.save_to(tmp_path / "size.cep")
    win.project.load(tmp_path / "size.cep")
    (b,) = symbols_on_canvas(win)
    assert b.texts().size == 2.0 and b.texts().ref_at == a.texts().ref_at
    base = {
        "type": "symbol", "name": "S", "library": "L", "x": 0, "y": 0, "angle": 0, "scale": 1,
        "items": [{"type": "line", "p1": [0, 0], "p2": [10, 0]}],
    }  # fmt: skip
    assert validate_record({**base, "text_size": 1.5})["text_size"] == 1.5
    with pytest.raises(SymbolError):
        validate_record({**base, "text_size": 50})


def replace_field(label, value):
    from ohmplan.gui.items import SymbolField

    return SymbolField(label, value)


def test_selection_box_fits_the_object_at_every_zoom(win):
    a = place_new(win, "Resistor", 200, 200)
    win.view.set_tool("select")
    win.scene.clearSelection()
    a.setSelected(True)
    sel = win.scene.selection
    sizes = []
    for zoom in (0.5, 1.0, 4.0):
        win.view.resetTransform()
        win.view.scale(zoom, zoom)
        win.view._zoom_changed()
        settle()
        gap_px = (a.scene_bounds().left() - sel._box.rect().left()) * zoom
        assert sel._size / 2 < gap_px < 8  # clear of the object, but close to it
        sizes.append(sel._size)
    assert sizes[0] < sizes[-1]  # small on screen: small handles


def test_a_neighbour_under_a_handle_is_selected_with_a_click(win):
    a = add_wire(win, 200, 200, 300, 200)
    b = add_wire(win, 200, 260, 300, 260)
    win.view.set_tool("select")
    a.setSelected(True)
    b.setSelected(True)
    settle()
    corner = next(h for h in win.scene.selection._handles if h.kind == "corner" and h.index == 2)
    p = corner.pos()
    near = add_wire(win, p.x(), p.y() - 40, p.x(), p.y() + 60)  # runs under the handle
    states = (a.line(), b.line(), near.line())
    count = win.scene.undo_stack.count()
    click(win.view, p.x(), p.y())
    settle()
    assert win.scene.selectedItems() == [near]
    assert (a.line(), b.line(), near.line()) == states  # nothing was resized
    assert win.scene.undo_stack.count() == count
    # dragging a handle still resizes, also with something under it
    win.scene.clearSelection()
    a.setSelected(True)
    b.setSelected(True)
    settle()
    drag(win.view, p.x(), p.y(), p.x() + 60, p.y() + 40)
    assert a.line().length() > 110 and near.line() == states[2]


def test_click_picks_what_is_drawn_there_not_an_empty_symbol_corner(win):
    a = place_new(win, "Diode", 200, 200)
    box = a.scene_bounds()
    # a symbol added later whose rectangle covers the first one, but draws nothing there
    from ohmplan.gui.items import SymbolGeom, SymbolItem
    from ohmplan.io.symbol_library import SymbolDef, validate_items

    frame = [
        {"type": "line", "p1": [-100, -100], "p2": [100, -100]},
        {"type": "line", "p1": [-100, 100], "p2": [100, 100]},
    ]
    c = box.center()
    big = SymbolItem(SymbolDef("Frame", LIB, validate_items(frame)), SymbolGeom(c.x(), c.y()))
    win.scene.undo_stack.push(AddItemsCommand(win.scene, [big], "Add"))
    win.view.set_tool("select")
    win.scene.clearSelection()
    click(win.view, c.x(), c.y())
    assert win.scene.selectedItems() == [a]
    win.scene.clearSelection()
    settle()
    click(win.view, c.x(), c.y() - 100)  # on the big one's line
    assert win.scene.selectedItems() == [big]
    win.scene.clearSelection()
    settle()
    click(win.view, c.x() + 80, c.y() + 70)  # empty inside: still picks the big one
    assert win.scene.selectedItems() == [big]


# --- lines are selected like symbols: a thin dashed frame, no wide blue area ---
def zoom_to(win, zoom, x, y):
    win.view.resetTransform()
    win.view.scale(zoom, zoom)
    win.view._zoom_changed()
    win.view.centerOn(QPointF(x, y))
    settle()


def test_a_selected_line_has_a_close_frame_and_no_blue_area(win):
    w = add_wire(win, 200, 200, 300, 260)
    win.view.set_tool("select")
    for zoom in (1.0, 7.0):
        zoom_to(win, zoom, 250, 230)
        win.scene.clearSelection()
        settle()
        win.view.viewport().repaint()
        plain = win.view.viewport().grab().toImage()
        w.setSelected(True)
        settle()
        frames = win.scene.selection._frames
        assert frames is not None and win.scene.selection._box is None
        # the frame runs along the slanted line, 3 pixels beside it
        corners = [QPointF(frames.path().elementAt(i)) for i in range(4)]
        side = QLineF(corners[1], corners[2]).length()
        assert abs(side - (w.style.width + 6 / zoom)) < 0.01
        # right outside the frame the paper looks the same as before
        n = QLineF(w.line()).normalVector().unitVector()
        off = w.style.width / 2 + 7 / zoom
        spot = QPointF(250, 230) + QPointF(n.dx(), n.dy()) * off
        pix = win.view.mapFromScene(spot)
        shown = win.view.viewport().grab().toImage()
        assert shown.pixelColor(pix) == plain.pixelColor(pix)
        # and the frame itself is really drawn
        mid = win.view.mapFromScene((corners[0] + corners[1]) / 2)
        blue = [
            (x, y)
            for x in range(mid.x() - 12, mid.x() + 13)
            for y in range(mid.y() - 12, mid.y() + 13)
            if shown.pixelColor(x, y).blue() > shown.pixelColor(x, y).red() + 40
        ]
        assert len(blue) > 5, zoom


def test_lines_close_together_are_picked_one_by_one_when_zoomed_in(win):
    # as in a small symbol: a short level line, a line up from it and a ring under it
    from ohmplan.gui.items import CircleItem

    flat = add_wire(win, 292, 200, 308, 200)
    up = add_wire(win, 300, 180, 300, 200)
    ring = CircleItem(QPointF(300, 205), 4)
    win.scene.addItem(ring)
    win.view.set_tool("select")
    zoom_to(win, 7.0, 300, 200)
    for x, y, want in ((300, 197, up), (296, 200, flat), (300, 209, ring), (304, 205, ring)):
        win.scene.clearSelection()
        flat.setSelected(True)  # the line before was selected: it must not be in the way
        settle()
        click(win.view, x, y)
        settle()
        assert win.scene.selectedItems() == [want], (x, y)
    win.scene.clearSelection()
    settle()
    click(win.view, 294, 196.5)  # 17 pixels above the line: empty paper
    assert win.scene.selectedItems() == []


def test_thin_lines_stay_easy_to_click_at_every_zoom(win):
    w = add_wire(win, 200, 200, 400, 200)
    win.view.set_tool("select")
    for zoom in (1.0, 3.0, 8.0):
        zoom_to(win, zoom, 300, 200)
        win.scene.clearSelection()
        settle()
        click(win.view, 300, 200 - w.style.width / 2 - 2.5 / zoom)  # just beside it
        assert w.isSelected(), zoom


def test_each_selected_element_has_its_frame_and_it_follows_a_rotation(win):
    a = add_wire(win, 200, 200, 300, 200, selected=True)
    add_wire(win, 200, 240, 300, 240)  # lies between them, not selected
    add_wire(win, 200, 280, 300, 280, selected=True)
    settle()
    sel = win.scene.selection
    assert sel._box is not None and len(sel._frames.path().toSubpathPolygons()) == 2
    win.scene.clearSelection()
    a.setSelected(True)
    settle()
    sel.toggle_mode()
    h = sel._handles[1]
    sel.begin_drag(h, h.pos())
    sel.drag(QPointF(250, 100), False)  # a quarter turn
    r = sel._frames.path().boundingRect()
    assert r.height() > 100 > r.width()
    sel.end_drag()
    settle()
    win.scene.clearSelection()
    settle()
    assert sel._frames is None


# --- exploding shapes made of straight lines ---
def shape_of(kind, style=None, fill=None):
    from ohmplan.gui.items import BOX_SHAPES, rect_corners

    return BOX_SHAPES[kind](rect_corners(QPointF(200, 200), QPointF(400, 320)), style, fill)


def test_explode_a_room_and_change_one_wall(win):
    from ohmplan.gui.style import LineStyle

    room = shape_of("rect", LineStyle("#d93025", 3.0))
    win.scene.addItem(room)
    win.view.set_tool("select")
    click(win.view, 300, 200)
    assert room.isSelected() and not win.side_panel.explode_btn.isHidden()
    win.side_panel.explode_btn.click()
    settle()
    walls = wires(win.scene)
    assert rects(win) == [] and len(walls) == 4
    assert all(w.style == room.style for w in walls)
    corners = {(200, 200), (400, 200), (400, 320), (200, 320)}
    assert {(p.x(), p.y()) for w in walls for p in (w.line().p1(), w.line().p2())} == corners
    assert win.scene.selectedItems() == [] and win.side_panel.explode_btn.isHidden()
    click(win.view, 300, 200)  # one click picks just the top wall, ready to resize
    settle()
    (top,) = win.scene.selectedItems()
    assert win.scene.selection.mode == SCALE
    right = max(win.scene.selection._handles, key=lambda h: h.pos().x())
    drag(win.view, right.pos().x(), right.pos().y(), 300, 200)
    assert top.line().length() == 100
    assert sum(w.line().length() for w in walls) == 100 + 120 + 200 + 120  # the others stay
    win.scene.undo_stack.undo()
    win.scene.undo_stack.undo()
    assert wires(win.scene) == [] and rects(win) == [room] and room.isSelected()
    win.scene.undo_stack.redo()
    assert len(wires(win.scene)) == 4 and rects(win) == []


@pytest.mark.parametrize(
    "kind, sides", [("rect", 4), ("triangle", 3), ("diamond", 4), ("hexagon", 6), ("cross", 2)]
)
def test_x_key_explodes_every_straight_shape_also_rotated(win, kind, sides):
    from PySide6.QtGui import QTransform

    item = shape_of(kind)
    t = QTransform().translate(300, 260).rotate(30).translate(-300, -260)
    item.set_geometry(item.mapped_geometry(item.geometry(), t))
    win.scene.addItem(item)
    item.setSelected(True)
    before = item.scene_bounds()
    QTest.keyClick(win.view, Qt.Key_X)
    parts = wires(win.scene)
    assert len(parts) == sides and item.scene() is None
    after = parts[0].scene_bounds()
    for w in parts[1:]:
        after = after.united(w.scene_bounds())
    for a, b in zip(before.getRect(), after.getRect()):
        assert a == pytest.approx(b, abs=0.01)


def test_round_shapes_are_not_exploded(win):
    from ohmplan.gui.items import (
        ArcGeom,
        ArcItem,
        ArrowItem,
        CircleItem,
        CurveItem,
        SemicircleItem,
        rect_corners,
        s_curve,
    )

    a, b = QPointF(200, 200), QPointF(300, 200)
    items = [
        shape_of("ellipse"),
        shape_of("halfellipse"),
        CircleItem(a, 40),
        SemicircleItem(a, b),
        CurveItem(s_curve(a, b)),
        ArcItem(ArcGeom(rect_corners(a, QPointF(300, 300)), 0, 90)),
        ArrowItem(a, b),
        WireItem(a, b),
    ]
    for i in items:
        win.scene.addItem(i)
        i.setSelected(True)
    settle()
    count = win.scene.undo_stack.count()
    assert win.side_panel.explode_btn.isHidden()
    assert win.symbol_panel.explode_selected() == 0
    assert "rectangle" in win.statusBar().currentMessage()
    assert all(i.scene() is win.scene for i in items) and win.scene.undo_stack.count() == count
    room = shape_of("rect")  # selected together with them: only the rectangle is exploded
    win.scene.addItem(room)
    room.setSelected(True)
    assert win.symbol_panel.explode_selected() == 1
    assert all(i.scene() is win.scene for i in items) and room.scene() is None


def test_an_exploded_filled_shape_keeps_its_color_under_the_lines(win, tmp_path):
    from ohmplan.gui.items import FillItem
    from ohmplan.gui.serialize import page_records

    room = shape_of("rect", fill="#1a73e8")
    win.scene.addItem(room)
    room.setSelected(True)
    assert win.symbol_panel.explode_selected() == 1
    (fill,) = [i for i in win.scene.items() if isinstance(i, FillItem)]
    assert fill.color == "#1a73e8" and fill.scene_bounds() == QRectF(200, 200, 200, 120)
    assert all(fill.zValue() < w.zValue() for w in wires(win.scene))
    records = page_records(win.scene)
    assert win.save_to(tmp_path / "x.cep")
    win.project.load(tmp_path / "x.cep")
    assert page_records(win.scene) == records and len(records) == 5


# --- guides: distances to the neighbours while placing and moving ---
def guide_symbol(x1=0.0, name="Contact", w=16):
    """An upright symbol with its wire at `x1` and a box beside it (so its middle is not
    on the wire)."""
    from ohmplan.io.symbol_library import SymbolDef, validate_items

    items = [
        {"type": "line", "p1": [x1, -40], "p2": [x1, 40]},
        {"type": "line", "p1": [x1 - w, 0], "p2": [x1, 0]},
    ]
    return SymbolDef(name, LIB, validate_items(items))


def put_symbol(win, x, y, definition=None):
    from ohmplan.gui.items import SymbolGeom, SymbolItem

    s = SymbolItem(definition or guide_symbol(), SymbolGeom(x, y))
    win.scene.addItem(s)
    return s


def equal_gaps(win):
    shown = win.scene.guides._shown
    return sorted(g.text() for g in shown.gaps if g.equal) if shown else []


def hover_symbol(win, x, y, definition=None, mods=Qt.NoModifier):
    win.symbol_panel.view.tools["symbol"].set_symbol(definition or guide_symbol())
    win.view.set_tool("symbol")
    hover(win.view, x, y, mods)
    return win.view.tools["symbol"]._at


def test_a_symbol_snaps_to_the_same_distance_as_its_neighbours(win):
    zoom_to(win, 1.0, 400, 300)
    put_symbol(win, 200, 500)
    put_symbol(win, 275, 500)  # 75 apart: the next one belongs at 350
    at = hover_symbol(win, 347, 497)
    assert (at.x(), at.y()) == (350, 500)
    assert equal_gaps(win) == ["18.75 mm", "18.75 mm"]
    click(win.view, 347, 497)  # placed exactly where it was shown
    assert max(s.geometry().x for s in symbols_on_canvas(win)) == 350
    assert win.scene.guides._shown is None
    at = hover_symbol(win, 127, 503)  # also on the other side of the row
    assert (at.x(), at.y()) == (125, 500)
    at = hover_symbol(win, 344, 497, mods=Qt.ShiftModifier)  # Shift: only the grid
    assert at.x() == 340 and win.scene.guides._shown is None


def test_a_symbol_snaps_to_the_middle_between_two(win):
    zoom_to(win, 1.0, 300, 300)
    put_symbol(win, 200, 300)
    put_symbol(win, 350, 300)
    at = hover_symbol(win, 278, 302)
    assert at.x() == 275 and equal_gaps(win) == ["18.75 mm", "18.75 mm"]
    at = hover_symbol(win, 241, 302)  # nowhere special: the grid, and both distances in grey
    assert at.x() == 240 and equal_gaps(win) == []
    assert [g.text() for g in win.scene.guides._shown.gaps] == ["10 mm", "27.5 mm"]


def test_different_symbols_line_up_by_their_wires(win):
    zoom_to(win, 1.0, 300, 300)
    put_symbol(win, 200, 300)  # wire at x = 200
    fuse = guide_symbol(7.5, "Fuse")  # wire 7.5 beside its reference point
    at = hover_symbol(win, 194, 420, fuse)
    assert at.x() + 7.5 == 200  # the wires are in line, not the middles
    (line,) = win.scene.guides._shown.lines
    assert line.x1() == line.x2() == 200


def test_a_lying_symbol_is_measured_from_its_level_wire(win):
    from ohmplan.gui.guides import symbol_positions

    s = put_symbol(win, 200, 300, guide_symbol(5.0))
    assert symbol_positions(s) == ((205,), (300,))
    from dataclasses import replace as changed

    s.set_geometry(changed(s.geometry(), angle=90.0))
    (x,), (y,) = symbol_positions(s)
    assert (round(x, 3), round(y, 3)) == (200, 305)  # its wire now lies at y = 305


def test_moving_a_symbol_shows_guides_until_released(win):
    zoom_to(win, 1.0, 400, 300)
    put_symbol(win, 200, 300)
    put_symbol(win, 275, 300)
    s = put_symbol(win, 440, 400)
    win.view.set_tool("select")
    vp = win.view.viewport()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, win.view.mapFromScene(QPointF(440, 380)))
    QTest.mouseMove(vp, win.view.mapFromScene(QPointF(400, 330)))
    QTest.mouseMove(vp, win.view.mapFromScene(QPointF(352, 283)))
    assert (s.geometry().x, s.geometry().y) == (350, 300)
    assert equal_gaps(win) == ["18.75 mm", "18.75 mm"]
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, win.view.mapFromScene(QPointF(352, 283)))
    assert win.scene.guides._shown is None
    win.scene.undo_stack.undo()
    assert (s.geometry().x, s.geometry().y) == (440, 400)


def test_a_pasted_group_and_parallel_lines_are_spaced_evenly(win):
    zoom_to(win, 1.0, 300, 300)
    for x in (200, 235):
        add_wire(win, x, 200, x, 400)
    add_wire(win, 100, 500, 400, 500)  # a level line is no neighbour of an upright one
    w = add_wire(win, 340, 220, 340, 380)
    win.view.set_tool("select")
    drag(win.view, 340, 300, 272, 300)
    assert w.line().x1() == 270
    # a symbol with a wire, copied beside two others
    win.scene.clearSelection()
    put_symbol(win, 500, 300)
    s = put_symbol(win, 575, 300)
    extra = add_wire(win, 575, 340, 575, 380)
    s.setSelected(True)
    extra.setSelected(True)
    win.copy()
    at = QPointF(637, 318)  # (the middle of the copy is 15 left of the symbol's wire)
    win.paste(at=at)
    tool = win.view.tools["paste"]
    new = tool.place(win.view, at)
    xs = {i.geometry().x for i in new if hasattr(i, "definition")}
    assert xs == {650}


def test_guides_are_never_saved_printed_or_left_behind(win):
    from ohmplan.gui.guides import GuideLines
    from ohmplan.gui.printing import OVERLAY_Z
    from ohmplan.gui.serialize import page_records

    zoom_to(win, 1.0, 300, 300)
    put_symbol(win, 200, 300)
    before = page_records(win.scene)
    hover_symbol(win, 300, 300)
    shown = win.scene.guides._shown
    assert shown is not None and shown.zValue() >= OVERLAY_Z
    assert page_records(win.scene) == before
    QTest.keyClick(win.view, Qt.Key_R)  # turned: the old distances no longer hold
    assert win.scene.guides._shown is None
    hover(win.view, 320, 300)
    win.view.set_tool("select")
    assert not [i for i in win.scene.items() if isinstance(i, GuideLines)]


def test_an_undone_symbol_is_no_longer_a_neighbour(win):
    zoom_to(win, 1.0, 300, 300)
    put_symbol(win, 200, 300)
    hover_symbol(win, 275, 300)
    click(win.view, 280, 300)
    hover(win.view, 360, 300)
    assert len(equal_gaps(win)) == 2
    win.scene.undo_stack.undo()
    hover(win.view, 361, 300)
    assert equal_gaps(win) == []


# --- dashes, dots and stripes are fitted to the line ---
def runs_along(draw, length, scale=20):
    """What is drawn along a level line from (0, 0): [(dark?, length)...], in scene units."""
    from PySide6.QtGui import QColor, QImage, QPainter

    margin = 5
    image = QImage(int((length + 2 * margin) * scale), 10 * scale, QImage.Format_RGB32)
    image.fill(QColor("#ffffff"))
    p = QPainter(image)
    p.scale(scale, scale)
    p.translate(margin, 5)
    draw(p)
    p.end()
    row = [image.pixelColor(x, 5 * scale).red() < 128 for x in range(image.width())]
    out = []
    for dark in row:
        if out and out[-1][0] == dark:
            out[-1][1] += 1 / scale
        else:
            out.append([dark, 1 / scale])
    return out[1:-1]  # without the empty margins


@pytest.mark.parametrize("length", [3, 7, 16, 21, 24, 33, 50, 87, 400])
@pytest.mark.parametrize("width", [1.0, 2.0, 4.0])
def test_a_dashed_line_starts_and_ends_with_a_whole_dash(app, length, width):
    from ohmplan.gui.items import draw_line
    from ohmplan.gui.style import DASHED, LineStyle

    style = LineStyle(width=width, dash=DASHED)
    runs = runs_along(lambda p: draw_line(p, QLineF(0, 0, length, 0), style), length)
    dashes = [n for dark, n in runs if dark]
    gaps = [n for dark, n in runs if not dark]
    assert runs[0][0] and runs[-1][0] and len(dashes) >= 2  # a dash at both ends
    assert max(dashes) - min(dashes) < 0.16 and max(gaps) - min(gaps) < 0.16  # all the same
    assert sum(n for _dark, n in runs) == pytest.approx(length + width, abs=0.16)
    if length >= 50:  # long lines keep the usual size
        on = max(12.0, 4 * width)
        assert 0.75 * on < dashes[0] < 1.3 * on


@pytest.mark.parametrize("length", [3, 16, 33, 87])
def test_a_dotted_line_has_a_dot_at_both_ends(app, length):
    from ohmplan.gui.items import draw_line
    from ohmplan.gui.style import DOTTED, LineStyle

    style = LineStyle(width=1.0, dash=DOTTED)
    runs = runs_along(lambda p: draw_line(p, QLineF(0, 0, length, 0), style), length)
    assert runs[0][0] and runs[-1][0]
    assert sum(n for _dark, n in runs) == pytest.approx(length + 1, abs=0.2)


def test_continuing_a_dashed_line_spaces_it_anew(win):
    from ohmplan.gui.items import draw_line
    from ohmplan.gui.style import DASHED

    win.style_controls.apply(dash=DASHED)
    win.view.set_tool("pen")
    for x1, x2 in ((100, 140), (140, 180), (160, 240)):  # drawn on, and partly over itself
        click(win.view, x1, 100)
        click(win.view, x2, 100)
        QTest.mouseClick(
            win.view.viewport(),
            Qt.RightButton,
            Qt.NoModifier,
            win.view.mapFromScene(QPointF(x2, 100)),
        )
    (w,) = wires(win.scene)
    assert w.line().length() == 140
    runs = runs_along(lambda p: draw_line(p, QLineF(0, 0, 140, 0), w.style), 140)
    gaps = [n for dark, n in runs if not dark]
    assert max(gaps) - min(gaps) < 0.16 and runs[-1][0]


def test_the_corners_of_dashed_shapes_are_closed(app):
    from PySide6.QtGui import QColor, QImage, QPainter

    from ohmplan.gui.items import CircleItem, SemicircleItem
    from ohmplan.gui.style import DASHED, DOTTED, LineStyle

    def dark_at(items, points):
        image = QImage(5000, 4000, QImage.Format_RGB32)
        image.fill(QColor("#ffffff"))
        p = QPainter(image)
        p.scale(10, 10)
        for item in items:
            item.paint(p, None)
        p.end()
        return [image.pixelColor(int(x * 10), int(y * 10)).red() < 128 for x, y in points]

    for dash in (DASHED, DOTTED):
        style = LineStyle(width=3.0, dash=dash)
        for kind in ("rect", "triangle", "diamond", "hexagon"):
            shape = shape_of(kind, style)
            (ring,) = shape.path().toSubpathPolygons()
            corners = [(p.x(), p.y()) for p in ring]
            assert all(dark_at([shape], corners)), (kind, dash)
    # two dashed lines meeting: also the outer tip of the corner is filled
    style = LineStyle(width=4.0, dash=DASHED)
    a = WireItem(QPointF(100, 100), QPointF(170, 100), style)
    b = WireItem(QPointF(170, 100), QPointF(170, 190), style)
    assert dark_at([a, b], [(171.5, 98.5), (170, 188), (101, 100)]) == [True] * 3
    # a dotted half circle keeps the dot at its far end
    arc = SemicircleItem(QPointF(100, 200), QPointF(160, 200), LineStyle(width=3.0, dash=DOTTED))
    assert dark_at([arc], [(100, 200), (160, 200)]) == [True, True]
    ring = CircleItem(QPointF(200, 200), 20, LineStyle(width=2.0, dash=DASHED))
    ((pen, path),) = ring.style.path_strokes(ring.outline_path())
    count = path.length() / (sum(pen.dashPattern()) * 2.0)
    assert count == pytest.approx(round(count), abs=0.001)  # no broken dash where it closes


# --- the spacing of dashes, dots and stripes can be set ---
def test_spacing_buttons_change_new_lines_and_show_only_when_needed(win):
    from ohmplan.gui.style import DASHED, DOTTED, SOLID, STRIPED

    sc = win.style_controls
    win.view.set_tool("pen")
    on, off = sc.spacing_rows["dash_on"], sc.spacing_rows["dash_off"]
    assert sc.spacing_box.isHidden()  # a solid line has no spacing
    sc._dash_buttons[DASHED].click()
    assert not sc.spacing_box.isHidden() and not on.widget.isHidden()
    assert (on.value.text(), off.value.text()) == ("3 mm", "2 mm")
    assert not sc.usual_spacing_btn.isEnabled()
    on.less.click()
    off.less.click()
    off.less.click()
    assert (on.value.text(), off.value.text()) == ("2.75 mm", "1.5 mm")
    click(win.view, 100, 100)
    click(win.view, 300, 100)
    (w,) = wires(win.scene)
    assert (w.style.dash_on, w.style.dash_off) == (11.0, 6.0)
    sc._dash_buttons[DOTTED].click()  # every line shape has its own spacing
    assert on.widget.isHidden() and off.name.text() == "Dot to dot"
    assert off.value.text() == "2 mm"
    sc._dash_buttons[STRIPED].click()
    assert on.name.text() == "Stripe" and on.value.text() == "2 mm"
    sc._dash_buttons[SOLID].click()
    assert sc.spacing_box.isHidden() and win.scene.pen_style.dash_on is None
    sc._dash_buttons[DASHED].click()  # the last chosen one comes back
    assert (on.value.text(), off.value.text()) == ("2.75 mm", "1.5 mm")
    sc.usual_spacing_btn.click()
    assert (on.value.text(), off.value.text()) == ("3 mm", "2 mm")
    for _ in range(30):
        off.less.click()
    assert off.value.text() == "0.25 mm" and not off.less.isEnabled()


def test_spacing_of_selected_lines_is_one_undo_step(win):
    from ohmplan.gui.style import DASHED, LineStyle

    a = add_wire(win, 100, 100, 300, 100)
    room = shape_of("rect", LineStyle(dash=DASHED))
    win.scene.addItem(room)
    a.set_style(LineStyle(dash=DASHED))
    solid = add_wire(win, 100, 500, 300, 500)
    win.view.set_tool("select")
    for i in (a, room, solid):
        i.setSelected(True)
    row = win.style_controls.spacing_rows["dash_off"]
    if win.style_controls.current().dash != DASHED:
        solid.setSelected(False)
    for _ in range(4):
        row.more.click()
    assert a.style.dash_off == room.style.dash_off == 12.0
    assert solid.style == LineStyle()
    win.scene.undo_stack.undo()  # all four clicks at once
    assert a.style.dash_off is None and room.style.dash_off is None
    win.scene.undo_stack.redo()
    assert a.style.dash_off == 12.0
    win.style_controls._dash_buttons[DASHED].click()  # already dashed: keeps its spacing
    assert a.style.dash_off == 12.0


def test_the_chosen_spacing_is_drawn_saved_and_copied(win, tmp_path):
    from ohmplan.gui.items import draw_line
    from ohmplan.gui.serialize import page_records
    from ohmplan.gui.style import DASHED, LineStyle

    style = LineStyle(width=2.0, dash=DASHED, dash_on=5.0, dash_off=3.0)
    runs = runs_along(lambda p: draw_line(p, QLineF(0, 0, 211, 0), style), 211)
    dashes, gaps = [n for d, n in runs if d], [n for d, n in runs if not d]
    assert dashes[2] == pytest.approx(5, abs=0.2) and gaps[2] == pytest.approx(3, abs=0.2)
    w = add_wire(win, 100, 100, 300, 100)
    plain = add_wire(win, 100, 200, 300, 200)
    w.set_style(style)
    win.scene.addItem(shape_of("ellipse", style))
    records = page_records(win.scene)
    assert sum(1 for d in records if d.get("dash_on") == 5.0 and d["dash_off"] == 3.0) == 2
    assert sum(1 for d in records if "dash_on" in d or "dash_off" in d) == 2  # not the plain one
    assert plain.style.dash_on is None
    assert win.save_to(tmp_path / "s.cep")
    win.project.load(tmp_path / "s.cep")
    assert page_records(win.scene) == records
    assert {i.style for i in wires(win.scene)} == {style, LineStyle()}


@pytest.mark.parametrize("value", [0, -1, 5000, "wide"])
def test_a_bad_spacing_in_a_file_is_refused(value):
    from ohmplan.io.symbol_library import validate_item

    with pytest.raises(SymbolError):
        validate_item({"type": "line", "p1": [0, 0], "p2": [10, 0], "dash_on": value})


# --- copying a symbol on the right half of the page, and symbols with several poles ---
def three_pole(y0=-40):
    """Three upright wires 40 apart, and a linkage sticking out on the left only."""
    from ohmplan.io.symbol_library import SymbolDef, validate_items

    items = [{"type": "line", "p1": [x, y0], "p2": [x, 40]} for x in (-40, 0, 40)]
    items.append({"type": "line", "p1": [-60, 5], "p2": [40, 5]})
    return SymbolDef("Three poles", LIB, validate_items(items))


@pytest.mark.parametrize("x, y", [(200, 200), (700, 220), (1000, 600), (1120, 780)])
def test_a_copied_symbol_goes_to_the_mouse_anywhere_on_the_page(win, x, y):
    s = put_symbol(win, 560, 220, three_pole())  # (on the grid: copied with (0, 0) as middle)
    win.view.set_tool("select")
    s.setSelected(True)
    win.copy()
    win.paste(at=QPointF(x, y))
    tool = win.view.tools["paste"]
    (new,) = tool.place(win.view, QPointF(x, y), guided=False)
    want = snap(QPointF(x, y), win.scene.step())
    assert (new.geometry().x, new.geometry().y) == (want.x(), want.y())
    (far,) = tool.place(win.view, QPointF(5000, 5000), guided=False)  # still kept on the paper
    assert PAGE.contains(far.scene_bounds())
    assert PAGE.right() - far.scene_bounds().right() < 20


def test_a_symbol_with_three_poles_is_measured_from_its_outer_wires(win):
    from ohmplan.gui.guides import symbol_positions

    zoom_to(win, 1.0, 400, 300)
    a = put_symbol(win, 200, 300, three_pole())
    assert symbol_positions(a)[0] == (160, 200, 240)
    put_symbol(win, 375, 300, three_pole())  # 240 -> 335: a gap of 95
    at = hover_symbol(win, 552, 302, three_pole())
    assert at.x() == 550  # 415 -> 510: again 95
    assert equal_gaps(win) == ["23.75 mm", "23.75 mm"]
    # a single contact lines up under any of the poles
    at = hover_symbol(win, 163, 420)
    assert at.x() == 160
    at = hover_symbol(win, 237, 420)
    assert at.x() == 240


def test_things_lying_on_top_of_each_other_are_not_measured(win):
    zoom_to(win, 1.0, 300, 300)
    put_symbol(win, 200, 300)
    put_symbol(win, 240, 300)
    hover_symbol(win, 219, 300, three_pole())  # right over both of them
    shown = win.scene.guides._shown
    assert shown is None or [g for g in shown.gaps] == []


def test_the_sides_of_a_box_are_not_wires(win):
    from ohmplan.gui.guides import symbol_positions
    from ohmplan.io.symbol_library import SymbolDef, validate_items

    c = [[-20, -20], [20, -20], [20, 20], [-20, 20]]
    box = [{"type": "line", "p1": c[i], "p2": c[(i + 1) % 4]} for i in range(4)]
    s = put_symbol(win, 300, 300, SymbolDef("Box", LIB, validate_items(box)))
    assert symbol_positions(s) == ((300,), (300,))


# --- the wheel zooms at the mouse, whatever the mouse and system report ---
def turn_wheel(win, x, y, delta):
    from PySide6.QtGui import QWheelEvent

    pos = QPointF(x, y)
    vp = win.view.viewport()
    event = QWheelEvent(
        pos,
        QPointF(vp.mapToGlobal(pos.toPoint())),
        QPoint(0, 0),
        QPoint(0, delta),
        Qt.NoButton,
        Qt.NoModifier,
        Qt.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(vp, event)


def under(win, x, y):
    return win.view.viewportTransform().inverted()[0].map(QPointF(x, y))


def slipped(win, point, x, y):
    now = win.view.viewportTransform().map(point)
    return max(abs(now.x() - x), abs(now.y() - y))


def test_wheel_zoom_stays_at_the_mouse_after_panning(win):
    win.view.fit_page()
    for _ in range(10):
        turn_wheel(win, 500, 300, 120)
    vp = win.view.viewport()
    QTest.mousePress(vp, Qt.MiddleButton, Qt.NoModifier, QPoint(500, 300))
    QTest.mouseMove(vp, QPoint(450, 330))
    QTest.mouseMove(vp, QPoint(420, 350))
    QTest.mouseRelease(vp, Qt.MiddleButton, Qt.NoModifier, QPoint(420, 350))
    point = under(win, 420, 350)
    turn_wheel(win, 420, 350, 120)
    assert slipped(win, point, 420, 350) <= 1
    turn_wheel(win, 420, 350, -120)
    assert slipped(win, point, 420, 350) <= 1
    point = under(win, 300, 250)  # the mouse is elsewhere now, without having been seen moving
    turn_wheel(win, 300, 250, 120)
    assert slipped(win, point, 300, 250) <= 1


def test_a_fine_wheel_zooms_as_far_as_a_normal_one_without_drifting(win):
    win.view.fit_page()
    for _ in range(8):
        # at another place: at the paper's edge the zoom cannot follow the mouse fully, and it
        # catches up later, which would look like drifting here
        turn_wheel(win, 400, 250, 120)
    start = win.view.transform().m11()
    point = under(win, 500, 300)
    for _ in range(60):  # 4 clicks in 60 parts
        turn_wheel(win, 500, 300, 8)
    assert win.view.transform().m11() == pytest.approx(start * 1.15**4, rel=1e-6)
    assert slipped(win, point, 500, 300) <= 1


def test_strange_wheel_signals_do_no_harm(win):
    win.view.fit_page()
    fit = win.view.transform().m11()
    turn_wheel(win, 500, 300, 0)
    assert win.view.transform().m11() == fit and win.view._whole_page
    turn_wheel(win, 500, 300, 12000)  # a wild jump: at most 4 clicks
    assert win.view.transform().m11() == pytest.approx(fit * 1.15**4, rel=1e-6)
    turn_wheel(win, 500, 300, -12000)
    assert win.view.transform().m11() == pytest.approx(fit, rel=1e-6)


# --- no thin old lines stay on the screen ---
def test_moving_the_page_leaves_no_wrong_row_of_dots(win):
    import random

    view, rnd = win.view, random.Random(2)
    for _ in range(25):
        view.fit_page()
        zoom = rnd.uniform(1.05, 5)
        view.scale(zoom, zoom)
        view.grab()
        for _ in range(4):
            for bar in (view.horizontalScrollBar(), view.verticalScrollBar()):
                bar.setValue(bar.value() + rnd.randint(-40, 40))
            seen = view.grab().toImage()
        view.resetCachedContent()  # what zooming does: everything drawn anew
        assert seen == view.grab().toImage()


def test_the_whole_drawing_area_is_redrawn_each_time(win):
    # redrawing parts leaves thin old lines at their edges on a screen scaled by 125 %
    from PySide6.QtWidgets import QGraphicsView

    assert win.view.viewportUpdateMode() == QGraphicsView.FullViewportUpdate


# --- the version number ---
def test_about_shows_the_version_and_the_last_change(win, tmp_path):
    import re

    import ohmplan
    from ohmplan.gui import about

    assert re.fullmatch(r"\d+\.\d+\.\d+", ohmplan.__version__)
    menus = [a.text().replace("&", "") for a in win.menuBar().actions()]
    assert menus[-1] == "Help"
    text = about.AboutDialog(win).label.text()
    assert f"Version {ohmplan.__version__}" in text
    assert about.HOMEPAGE in text
    assert "Made by" in text and about.AUTHOR in text
    assert about.commit(tmp_path) == ""  # not fetched with git: no error, just nothing
    (tmp_path / ".git").mkdir()  # broken
    assert about.commit(tmp_path) == ""


def test_whats_new_covers_this_version():
    from pathlib import Path

    import ohmplan

    text = (Path(__file__).parents[1] / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## {ohmplan.__version__}\n" in text


def test_the_check_of_a_packaged_program(win):
    from ohmplan.app import check

    assert check(win)


def test_the_program_has_its_icon(app):
    from PySide6.QtGui import QPixmap

    from ohmplan.app import ICON

    assert QPixmap(str(ICON)).width() == 256
