"""Wires that follow a moved symbol (gui/follow.py)."""

import math
import random

import pytest
from PySide6.QtCore import QLineF, QPointF, Qt
from PySide6.QtGui import QTransform
from test_connect import bottom, drag, library, near, put, top  # noqa: F401 (fixtures)
from test_smoke import add_wire, app, settle, win  # noqa: F401 (fixtures)

from ohmplan.gui.connect import ends_of
from ohmplan.gui.follow import Follower
from ohmplan.gui.items import DotItem, SymbolItem, WireItem
from ohmplan.io.options import Options

R = "Widerstand, allgemein"


def lines(win):  # noqa: F811
    """All wires, each written the same way round."""
    found = []
    for i in win.scene.items():
        if isinstance(i, WireItem) and i.parentItem() is None:
            assert i.isVisible()
            ends = [(i.line().x1(), i.line().y1()), (i.line().x2(), i.line().y2())]
            found.append(tuple(sorted((round(x, 2), round(y, 2)) for x, y in ends)))
    return sorted(found)


def move(win, item, dx, dy):  # noqa: F811
    """Moves symbols the way the Select tool does, without the snapping."""
    items = item if isinstance(item, list) else [item]
    win.scene.clearSelection()
    for i in items:
        i.setSelected(True)
    follower = Follower(win.scene, items)
    old = [i.geometry() for i in items]
    for part in (0.3, 1.7, 1.0):  # on the way there it is somewhere else
        t = QTransform.fromTranslate(dx * part, dy * part)
        for i, g in zip(items, old):
            i.set_geometry(i.mapped_geometry(g, t))
        follower.update(QPointF(dx * part, dy * part))
    follower.push(items, old, [i.geometry() for i in items], "Move")
    assert not follower.previews
    win.scene.clearSelection()


@pytest.fixture
def resistor(win, library):  # noqa: F811
    """A resistor in the middle of the page: (item, x, y of its top, y of its bottom)."""
    item = put(win, library[R], 500, 400)
    return item, top(item).x(), top(item).y(), bottom(item).y()


def test_a_wire_gets_longer_and_shorter(win, resistor):  # noqa: F811
    item, x, y1, y2 = resistor
    add_wire(win, x, 200, x, y1)
    add_wire(win, x, y2, x, 700)
    before = lines(win)
    move(win, item, 0, 40)
    assert lines(win) == sorted([((x, 200), (x, y1 + 40)), ((x, y2 + 40), (x, 700))])
    win.scene.undo_stack.undo()
    assert lines(win) == before and item.geometry().y == 400
    win.scene.undo_stack.redo()
    assert item.geometry().y == 440 and lines(win) != before


def test_a_corner_moves_along(win, resistor):  # noqa: F811
    item, x, y1, _ = resistor
    add_wire(win, x, 200, x, y1)
    add_wire(win, 100, 200, x, 200)
    move(win, item, 60, 20)
    assert lines(win) == sorted([((x + 60, 200), (x + 60, y1 + 20)), ((100, 200), (x + 60, 200))])


def test_a_wire_slides_along_a_rail_with_its_dot(win, resistor):  # noqa: F811
    item, x, y1, _ = resistor
    add_wire(win, x, 200, x, y1)
    add_wire(win, 100, 200, 800, 200)
    dot = DotItem(QPointF(x, 200))
    win.scene.addItem(dot)
    move(win, item, 60, 0)
    assert lines(win) == sorted([((x + 60, 200), (x + 60, y1)), ((100, 200), (800, 200))])
    assert near(dot.center(), x + 60, 200)
    win.scene.undo_stack.undo()
    assert near(dot.center(), x, 200)
    move(win, item, 400, 0)  # past the end of the rail: the wire stays there, with a step
    assert near(dot.center(), x, 200)
    assert ((100, 200), (800, 200)) in lines(win) and len(lines(win)) == 4


def test_a_free_end_moves_along(win, resistor):  # noqa: F811
    item, x, y1, _ = resistor
    add_wire(win, x, 200, x, y1)
    move(win, item, 60, 20)
    assert lines(win) == [((x + 60, 200), (x + 60, y1 + 20))]


def test_between_two_symbols_the_wire_gets_a_step_and_loses_it_again(win, library):  # noqa: F811
    a, b = put(win, library[R], 500, 200), put(win, library[R], 500, 500)
    x, y1, y2 = bottom(a).x(), bottom(a).y(), top(b).y()
    add_wire(win, x, y1, x, y2)
    move(win, b, 60, 0)
    found = lines(win)
    assert len(found) == 3 and ((x, y1), (x, found[0][1][1])) in found
    (step,) = [line for line in found if line[0][1] == line[1][1]]
    assert (step[0][0], step[1][0]) == (x, x + 60) and y1 < step[0][1] < y2
    assert step[0][1] % 20 == 0  # on the grid
    move(win, b, 40, 0)
    assert len(lines(win)) == 3  # the step gets longer, there is no second one
    move(win, b, -100, 0)
    assert lines(win) == [((x, y1), (x, y2))]  # straight: one wire again
    for _ in range(3):
        win.scene.undo_stack.undo()
    assert lines(win) == [((x, y1), (x, y2))]


@pytest.mark.parametrize("dx", [-60, -20, 20, 60])
@pytest.mark.parametrize("below", [True, False])
def test_the_steps_of_three_poles_never_cross(win, library, dx, below):  # noqa: F811
    switch = put(win, library["Leistungsschalter, dreipolig"], 500, 400)
    ends = sorted(ends_of(switch), key=lambda p: (p.y(), p.x()))
    own = top(SymbolItem(library[R])) if below else bottom(SymbolItem(library[R]))
    for p in ends[3:] if below else ends[:3]:
        far = p.y() + 120 if below else p.y() - 120
        put(win, library[R], p.x() - own.x(), far - own.y())  # holds the other end
        add_wire(win, p.x(), p.y(), p.x(), far)
    move(win, switch, dx, 0)
    wires = [QLineF(QPointF(*a), QPointF(*b)) for a, b in lines(win)]
    assert len(wires) == 9
    for i, a in enumerate(wires):
        for b in wires[i + 1 :]:
            if {(a.x1(), a.y1()), (a.x2(), a.y2())} & {(b.x1(), b.y1()), (b.x2(), b.y2())}:
                continue  # two pieces of the same wire
            assert a.intersects(b)[0] != QLineF.IntersectionType.BoundedIntersection
            level = a.y1() == a.y2() == b.y1() == b.y2()
            assert not level or a.x2() < b.x1() or b.x2() < a.x1()


def circle(win, item, radius):  # noqa: F811
    """Moves a symbol in a circle, back to where it was; gives the wires (with the new pieces)
    at every place."""
    win.scene.clearSelection()
    item.setSelected(True)
    follower, old = Follower(win.scene, [item]), item.geometry()
    for k in range(48):
        a = k * math.pi / 24
        by = QPointF(round(math.cos(a) * radius / 5) * 5, round(math.sin(a) * radius / 5) * 5)
        item.set_geometry(item.mapped_geometry(old, QTransform.fromTranslate(by.x(), by.y())))
        follower.update(by)
        wires = [w.line() for w in follower.wires if w.line().length() > 0.01]
        yield follower, wires + [piece[0] for piece in follower.pieces]
    item.set_geometry(old)
    follower.update(QPointF(0, 0))
    follower.push([item], [old], [old], "Move")


def groups(wires):
    """How many separate groups of touching wires there are."""

    def touch(p, line):
        d = QLineF(p, line.p1()).length() + QLineF(p, line.p2()).length()
        return d - line.length() < 0.01

    left, count = list(wires), 0
    while left:
        todo, count = [left.pop()], count + 1
        while todo:
            a = todo.pop()
            near = [
                b
                for b in left
                if any(touch(p, b) for p in (a.p1(), a.p2()))
                or any(touch(p, a) for p in (b.p1(), b.p2()))
            ]
            left = [b for b in left if not any(b is n for n in near)]
            todo += near
    return count


@pytest.mark.parametrize("radius", [40, 70, 100])
def test_three_poles_moved_in_a_circle_never_touch(win, library, radius):  # noqa: F811
    switch = put(win, library["Schütz, dreipolig"], 500, 400)
    motor = put(win, library["Drehstrommotor"], 500, 680)
    ends = sorted(ends_of(switch), key=lambda p: (p.y(), p.x()))
    leads = sorted(ends_of(motor), key=lambda p: p.x())
    for n, (up, down, lead) in enumerate(zip(ends[:3], ends[3:], leads)):
        rail = 150 + 20 * n
        add_wire(win, 200, rail, 900, rail)
        add_wire(win, up.x(), rail, up.x(), up.y())
        add_wire(win, down.x(), down.y(), down.x(), 540)  # all three corners at one height
        if abs(down.x() - lead.x()) > 0.01:
            add_wire(win, down.x(), 540, lead.x(), 540)
        add_wire(win, lead.x(), 540, lead.x(), lead.y())
    before = lines(win)
    for follower, wires in circle(win, switch, radius):
        assert groups(wires) == 6  # three above and three below the switch
        assert not follower.new_dots
    assert lines(win) == before


def test_a_corner_moved_past_a_branch_slides_along_with_a_new_dot(win, resistor):  # noqa: F811
    item, x, _y1, y2 = resistor
    add_wire(win, 200, 600, x, 600)
    add_wire(win, x, y2, x, 600)
    add_wire(win, x - 60, 600, x - 60, 700)  # the branch
    before = lines(win)
    move(win, item, -100, 0)
    assert lines(win) == sorted(
        [
            ((200, 600), (x - 60, 600)),
            ((x - 100, y2), (x - 100, 600)),
            ((x - 60, 600), (x - 60, 700)),
        ]
    )
    (dot,) = [i for i in win.scene.items() if isinstance(i, DotItem)]
    assert near(dot.center(), x - 100, 600)
    move(win, item, 100, 0)  # past the end of the wire: it gets longer again
    assert lines(win) == before
    win.scene.undo_stack.undo()
    win.scene.undo_stack.undo()
    assert lines(win) == before
    assert not [i for i in win.scene.items() if isinstance(i, DotItem)]


def test_a_wire_pushed_to_nothing_is_removed_and_comes_back_with_undo(win, resistor):  # noqa: F811
    item, x, y1, _ = resistor
    add_wire(win, x, 200, x, y1)
    add_wire(win, 100, 200, 800, 200)
    before = lines(win)
    move(win, item, 0, 200 - y1)
    assert lines(win) == [((100, 200), (800, 200))]
    win.scene.undo_stack.undo()
    assert lines(win) == before


def test_a_branch_stays_where_it_is(win, resistor, library):  # noqa: F811
    item, x, y1, _ = resistor
    add_wire(win, x, 200, x, y1)
    add_wire(win, x, 280, 700, 280)  # a branch in the middle of the wire
    move(win, item, 60, 0)
    found = lines(win)
    assert ((x, 280), (700, 280)) in found
    upper = next(line for line in found if line[0] == (x, 200))
    assert upper[1][0] == x and upper[1][1] > 280  # still reaches the branch


def test_two_symbols_moved_together_keep_the_wires_between_them(win, library):  # noqa: F811
    a, b = put(win, library[R], 300, 400), put(win, library[R], 500, 400)
    p, q = top(a), top(b)
    add_wire(win, p.x(), p.y(), p.x(), 300)  # a bridge over both
    add_wire(win, p.x(), 300, q.x(), 300)
    add_wire(win, q.x(), 300, q.x(), q.y())
    before = lines(win)
    move(win, [a, b], 40, 60)
    after = [((x1, y1), (x2, y2)) for (x1, y1), (x2, y2) in before]
    assert all(len(line) == 2 for line in after)
    assert near(top(a), p.x() + 40, p.y() + 60)
    ends = [e for line in lines(win) for e in line]
    assert (p.x() + 40, p.y() + 60) in ends and (q.x() + 40, q.y() + 60) in ends
    assert len(lines(win)) == 3


def test_a_wire_slides_along_a_rail_that_changes_in_the_same_move(win, library):  # noqa: F811
    a, b = put(win, library[R], 500, 200), put(win, library[R], 440, 560)
    p, q = bottom(a), top(b)
    add_wire(win, p.x(), p.y(), p.x(), 400)
    add_wire(win, 200, 400, p.x(), 400)
    add_wire(win, q.x(), 400, q.x(), q.y())
    move(win, [a, b], 80, 0)  # past the old end of the rail, but the rail got longer
    assert ((200, 400), (p.x() + 80, 400)) in lines(win)
    assert ((q.x() + 80, 400), (q.x() + 80, q.y())) in lines(win) and len(lines(win)) == 3


def test_slanted_wires_only_follow_with_their_end(win, resistor):  # noqa: F811
    item, x, y1, _ = resistor
    add_wire(win, 300, 200, x, y1)
    move(win, item, 60, 0)
    assert lines(win) == [((300, 200), (x + 60, y1))]


def test_dragging_with_the_mouse_and_ctrl_and_the_option(win, resistor):  # noqa: F811
    item, x, y1, _ = resistor
    add_wire(win, x, 200, x, y1)
    add_wire(win, 100, 200, x, 200)
    before = lines(win)
    settle()
    grab = item.scene_bounds().center()
    drag(win, grab, grab + QPointF(60, 40))
    at = top(item)
    assert near(at, x + 60, y1 + 40)
    assert ((at.x(), 200), (at.x(), at.y())) in lines(win)
    assert not win.scene.guides.following
    win.scene.undo_stack.undo()
    assert lines(win) == before and not win.scene.undo_stack.canUndo()

    win.set_options(Options(follow=False))
    drag(win, grab, grab + QPointF(60, 40))
    assert lines(win) == before and near(top(item), x + 60, y1 + 40)
    win.scene.undo_stack.undo()
    win.set_options(Options())

    view = win.view
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    def mouse_to(p, mods):
        spot = QPointF(view.mapFromScene(p))
        glob = QPointF(view.viewport().mapToGlobal(spot.toPoint()))
        event = QMouseEvent(QEvent.MouseMove, spot, glob, Qt.NoButton, Qt.LeftButton, mods)
        QApplication.sendEvent(view.viewport(), event)

    start = view.mapFromScene(grab)
    QTest.mousePress(view.viewport(), Qt.LeftButton, Qt.NoModifier, start)
    mouse_to(grab + QPointF(40, 40), Qt.NoModifier)
    assert lines(win) != before
    mouse_to(grab + QPointF(60, 40), Qt.ControlModifier)  # Ctrl: they stay behind
    assert lines(win) == before
    end = view.mapFromScene(grab + QPointF(60, 40))
    QTest.mouseRelease(view.viewport(), Qt.LeftButton, Qt.ControlModifier, end)
    assert lines(win) == before and near(top(item), x + 60, y1 + 40)


def test_moving_a_wire_alone_leaves_the_others(win, resistor):  # noqa: F811
    _item, x, y1, _ = resistor
    add_wire(win, x, 200, x, y1)
    wire = add_wire(win, 100, 200, x, 200)
    move(win, wire, 0, -40)
    assert ((x, 200), (x, y1)) in lines(win)


def test_many_random_moves_keep_everything_connected(win, library):  # noqa: F811
    rng = random.Random(4)
    a, b, c = (put(win, library[R], x, y) for x, y in ((300, 250), (500, 250), (400, 560)))
    pa, pb, pc = bottom(a), bottom(b), top(c)
    add_wire(win, 100, 100, 900, 100)
    for s in (a, b):
        add_wire(win, top(s).x(), 100, top(s).x(), top(s).y())
        win.scene.addItem(DotItem(QPointF(top(s).x(), 100)))
    add_wire(win, pa.x(), pa.y(), pa.x(), 400)
    add_wire(win, pb.x(), pb.y(), pb.x(), 400)
    add_wire(win, pa.x(), 400, pb.x(), 400)
    add_wire(win, pc.x(), 400, pc.x(), pc.y())
    before = lines(win)

    def connected():
        """Every end of the three symbols can be reached from the rail, but the bottom of c."""
        wires = [i for i in win.scene.items() if isinstance(i, WireItem) and not i.parentItem()]
        reached, todo = set(), [next(w for w in wires if w.line().y1() == w.line().y2() == 100)]
        while todo:
            wire = todo.pop()
            reached.add(wire)
            for w in wires:
                if w not in reached and any(
                    touches(p, u) for u, v in ((w, wire), (wire, w)) for p in ends_of(v)
                ):
                    todo.append(w)
        return [any(touches(p, w) for w in reached) for p in (top(a), top(b))]

    def touches(p, wire):
        line = wire.line()
        r = line.length()
        d1, d2 = QLineF(p, line.p1()).length(), QLineF(p, line.p2()).length()
        return d1 + d2 - r < 0.01

    count, columns = 0, ((a, 120, 340), (c, 350, 450), (b, 460, 880))
    for _ in range(300):
        symbols = rng.sample([a, b, c], rng.choice((1, 1, 2)))
        dx, dy = rng.randrange(-6, 7) * 10, rng.randrange(-3, 4) * 10
        shift = QPointF(dx, dy)
        high = [top(i) + shift for i in symbols if i is not c]
        low = [bottom(i) + shift for i in symbols if i is not c]
        third = [top(i) + shift for i in symbols if i is c]
        if (
            (dx, dy) == (0, 0)
            or any(not lo < (top(i) + shift).x() < hi for i, lo, hi in columns if i in symbols)
            or any(p.y() < 120 for p in high)
            or any(p.y() > 380 for p in low)
            or any(p.y() < 420 for p in third)
        ):
            continue  # (each stays in its own part of the page; a wire pushed to nothing is gone: see the next test)
        move(win, symbols, dx, dy)
        count += 1
        for (x1, y1), (x2, y2) in lines(win):
            assert (x1 == x2) != (y1 == y2)  # level or upright, and not a point
        assert connected() == [True, True]
        ends = [e for i in win.scene.items() if isinstance(i, WireItem) for e in ends_of(i)]
        for p in (top(a), top(b), bottom(a), bottom(b), top(c)):
            assert any(near(p, e.x(), e.y()) for e in ends if e != p) or p in ends
    for _ in range(count):
        win.scene.undo_stack.undo()
    assert lines(win) == before
