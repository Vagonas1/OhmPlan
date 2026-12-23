"""Guides while something is placed or moved: they show how far it is from its neighbours and
snap it to equal distances and into line with them, so nothing has to be counted or judged
by eye. Shift turns them off.

Distances go from wire to wire: from the last wire of one symbol to the first of the next (the
middle of a symbol without wires), so the wires of different symbols, also those with several
poles, end up in line and evenly spaced.
"""

import math
from dataclasses import dataclass

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPen
from PySide6.QtWidgets import QGraphicsItem

from ohmplan.gui.connect import JOIN_PX, JoinMarks, Targets
from ohmplan.gui.constants import FINEST_GRID, MM
from ohmplan.gui.items import (
    SELECTED_COLOR,
    TRANSFORMABLE,
    ArrowItem,
    DotItem,
    FillItem,
    SymbolItem,
    TextItem,
    WireItem,
)
from ohmplan.gui.serialize import drawing_items

SNAP_PX = 6.0  # this close (on screen) to an equal distance or to being in line, it snaps
REACH = 100 * MM  # neighbours farther away than this are ignored
MAX_MARKS = 12  # of a big selection being moved, only this many elements look for neighbours
SAME = 0.05  # scene units: positions this close count as equal
GUIDES_Z = 1998  # over the drawing (never printed: see printing.OVERLAY_Z)
GREY = QColor("#5f6368")
X, Y = 0, 1


@dataclass(frozen=True)
class Mark:
    """Where an element is, for measuring. Pairs are (x, y)."""

    kind: str  # only elements of the same kind are compared
    at: tuple  # the positions distances are measured from, in order: (all x, all y)
    lo: tuple  # its bounds: left, top...
    hi: tuple  # ...and right, bottom
    axes: tuple = (X, Y)  # a level or upright line is only measured across itself
    item: object = None

    def moved(self, dx: float, dy: float) -> "Mark":
        return Mark(
            self.kind,
            (tuple(x + dx for x in self.at[X]), tuple(y + dy for y in self.at[Y])),
            (self.lo[X] + dx, self.lo[Y] + dy),
            (self.hi[X] + dx, self.hi[Y] + dy),
            self.axes,
            self.item,
        )

    def middle(self, axis: int) -> float:
        return (self.at[axis][0] + self.at[axis][-1]) / 2


def _touches(point, line) -> bool:
    """Whether a point lies on a line (ends included)."""
    (x1, y1), (x2, y2) = line
    dx, dy = x2 - x1, y2 - y1
    square = dx * dx + dy * dy
    t = 0.0 if square == 0 else ((point[0] - x1) * dx + (point[1] - y1) * dy) / square
    t = min(1.0, max(0.0, t))
    return math.hypot(x1 + t * dx - point[0], y1 + t * dy - point[1]) < 0.5


def _leads(lines, lo, hi, axis: int) -> tuple[int, tuple]:
    """The wires leaving a symbol straight through the edges that lie across `axis` (axis X:
    upright wires at the top and bottom): (at how many of the two edges, their positions).
    A wire ends free there; the side of a box ends at another line."""
    along = 1 - axis
    edges, found = set(), []
    for line in lines:
        p, q = line
        if abs(p[axis] - q[axis]) > 0.5 or abs(p[along] - q[along]) < 1:
            continue  # not straight towards the edge
        for point in (p, q):
            for edge in (lo[along], hi[along]):
                if abs(point[along] - edge) < 0.5 and not any(
                    _touches(point, other) for other in lines if other is not line
                ):
                    edges.add(edge)
                    found.append(round(point[axis], 3))
    found.sort()
    return len(edges), tuple(v for k, v in enumerate(found) if k == 0 or v - found[k - 1] > 0.5)


def symbol_positions(item: SymbolItem) -> tuple:
    """Where a symbol is measured from, (all x, all y): across its wires at each of them (three
    for a 3-pole switch), along them, or without any wire, in its middle."""
    r = item.scene_bounds()
    lo, hi = (r.left(), r.top()), (r.right(), r.bottom())
    lines = []
    for part in item.parts():
        if type(part) is WireItem:
            line = part.line()
            p, q = part.mapToScene(line.p1()), part.mapToScene(line.p2())
            lines.append(((p.x(), p.y()), (q.x(), q.y())))
    x, y = (r.center().x(),), (r.center().y(),)
    (upright, xs), (level, ys) = _leads(lines, lo, hi, X), _leads(lines, lo, hi, Y)
    # a wire going through the symbol counts more than one ending at one side of it; when both
    # do, the one along the symbol's longer side (the other is a part of its drawing)
    tall = r.height() >= r.width()
    if upright and (upright, tall) >= (level, not tall):
        return xs, y
    if level:
        return x, ys
    return x, y


def mark(item) -> Mark | None:
    """What to measure for an element, or None (fills and slanted lines are not measured)."""
    if isinstance(item, FillItem):
        return None
    r = item.scene_bounds()
    at = ((r.center().x(),), (r.center().y(),))
    kind, axes = "shape", (X, Y)
    if isinstance(item, SymbolItem):
        kind, at = "symbol", symbol_positions(item)
    elif isinstance(item, WireItem) and not isinstance(item, ArrowItem):
        kind = "line"
        if r.width() < SAME:
            axes = (X,)
        elif r.height() < SAME:
            axes = (Y,)
        else:
            return None
    elif isinstance(item, TextItem):
        kind = "text"
    elif isinstance(item, DotItem):
        kind = "dot"
    return Mark(kind, at, (r.left(), r.top()), (r.right(), r.bottom()), axes, item)


def marks_of(items) -> list[Mark]:
    """The marks of what is being placed or moved. Symbols lead: wires moved together with
    them do not look for neighbours of their own."""
    found = [m for m in map(mark, items) if m is not None]
    symbols = [m for m in found if m.kind == "symbol"]
    return (symbols or found)[:MAX_MARKS]


def _beside(a: Mark, b: Mark, axis: int) -> bool:
    """Whether they lie beside each other along `axis` (X: in the same row)."""
    o = 1 - axis
    shared = min(a.hi[o], b.hi[o]) - max(a.lo[o], b.lo[o])
    smaller = min(a.hi[o] - a.lo[o], b.hi[o] - b.lo[o])
    return shared >= smaller / 2 and shared >= 0


def _between(a: Mark, b: Mark, axis: int) -> float:
    """The distance from the last position of `a` to the first of `b` (which comes after)."""
    return b.at[axis][0] - a.at[axis][-1]


def _sides(m: Mark, near: list[Mark], axis: int) -> tuple[list, list]:
    """The neighbours before and after `m` along `axis`, nearest first (at most 2 each). What
    `m` lies on top of is not beside it."""
    row = [
        n
        for n in near
        if axis in n.axes and _beside(m, n, axis) and not (m.kind != "line" and _on_top(m, n))
    ]
    before, after = [], []
    for n in sorted(row, key=lambda n: -n.at[axis][-1]):
        if len(before) < 2 and 0.5 < _between(n, before[-1] if before else m, axis) <= REACH:
            before.append(n)
    for n in sorted(row, key=lambda n: n.at[axis][0]):
        if len(after) < 2 and 0.5 < _between(after[-1] if after else m, n, axis) <= REACH:
            after.append(n)
    return before, after


def _on_top(a: Mark, b: Mark) -> bool:
    return _beside(a, b, X) and _beside(a, b, Y)


def _targets(m: Mark, near: list[Mark], axis: int):
    """How far to move `m` along `axis` to be in line with a neighbour or evenly spaced."""
    o = 1 - axis
    for n in near:
        if axis in n.axes and abs(n.middle(o) - m.middle(o)) <= REACH:
            for theirs in n.at[axis]:
                for ours in m.at[axis]:
                    yield theirs - ours
    before, after = _sides(m, near, axis)
    if len(before) == 2:  # the same distance as between the two
        yield _between(before[1], before[0], axis) - _between(before[0], m, axis)
    if len(after) == 2:
        yield _between(m, after[0], axis) - _between(*after, axis)
    if before and after:
        left, right = _between(before[0], m, axis), _between(m, after[0], axis)
        steps = (left + right) / 2 / FINEST_GRID
        if abs(steps - round(steps)) < 0.01:  # the middle, if a wire can be drawn there
            yield (right - left) / 2


@dataclass(frozen=True)
class Gap:
    """A measured distance, drawn as a dimension line beside the elements."""

    axis: int
    start: float
    end: float
    edge: float  # the outer edge of the elements, where the line is drawn
    equal: bool
    main: bool = True  # next to the moved element (shows the number when there is no room)

    def text(self) -> str:
        return f"{round((self.end - self.start) / MM, 2):g} mm"


def _gaps(m: Mark, near: list[Mark], axis: int) -> list[Gap]:
    """The distances to the neighbours along `axis`; the equal ones only, if there are any."""
    before, after = _sides(m, near, axis)
    o = 1 - axis
    found = []  # (first, second, is it equal, is it next to `m`)

    def same(a, b):
        return abs(a - b) < SAME

    if before and after and same(_between(before[0], m, axis), _between(m, after[0], axis)):
        found += [(before[0], m, True), (m, after[0], True)]
    if len(before) == 2 and same(_between(before[0], m, axis), _between(*before[::-1], axis)):
        found += [(before[1], before[0], False), (before[0], m, True)]
    if len(after) == 2 and same(_between(m, after[0], axis), _between(*after, axis)):
        found += [(m, after[0], True), (after[0], after[1], False)]
    equal = bool(found)
    if not equal:
        found = [(n, m, True) for n in before[:1]] + [(m, n, True) for n in after[:1]]
    if not found:
        return []
    marks = [n for a, b, _main in found for n in (a, b)]
    gaps = {}
    for a, b, main in found:
        around = marks if equal else (a, b)  # equal distances: all on one line
        edge = max(n.hi[o] for n in around) if axis == X else min(n.lo[o] for n in around)
        gap = Gap(axis, a.at[axis][-1], b.at[axis][0], edge, equal, main)
        gaps[gap.start, gap.end] = gap
    return list(gaps.values())


def _line_up(m: Mark, near: list[Mark], axis: int) -> list[QLineF]:
    """Lines through `m` and the nearest neighbour in line with it, one for each wire."""
    o = 1 - axis
    best, lines = None, []
    for n in near:
        away = abs(n.middle(o) - m.middle(o))
        if axis not in n.axes or not SAME < away <= REACH or (best is not None and away >= best):
            continue
        shared = [a for a in m.at[axis] if any(abs(a - b) < SAME for b in n.at[axis])]
        if shared:
            ends = (n.middle(o), m.middle(o))
            best = away
            lines = [
                QLineF(a, ends[0], a, ends[1]) if axis == X else QLineF(ends[0], a, ends[1], a)
                for a in shared
            ]
    return lines


class GuideLines(QGraphicsItem):
    """Draws the guides. Sizes are in screen pixels, whatever the zoom."""

    OFFSET = 28.0  # from the elements to the dimension line, clear of the selection handles
    TICK = 4.0

    def __init__(self, gaps, lines, zoom: float):
        super().__init__()
        self.gaps, self.lines, self._zoom = gaps, lines, zoom
        self.setZValue(GUIDES_Z)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self._font = QFont()
        self._font.setPixelSize(12)
        rect = QRectF()
        for line in [*lines, *(self._dimension(g) for g in gaps)]:
            r = QRectF(line.p1(), line.p2()).normalized()
            rect = r.adjusted(-1, -1, 1, 1) if rect.isNull() else rect.united(r)
        m = 90 / zoom  # room for the numbers
        self._rect = rect.adjusted(-m, -m, m, m)

    def boundingRect(self):
        return self._rect

    def _dimension(self, g: Gap) -> QLineF:
        off = self.OFFSET / self._zoom
        if g.axis == X:
            return QLineF(g.start, g.edge + off, g.end, g.edge + off)
        return QLineF(g.edge - off, g.start, g.edge - off, g.end)

    def paint(self, painter, option, widget=None):
        pen = QPen(SELECTED_COLOR, 1)
        pen.setCosmetic(True)
        painter.setPen(pen)
        for line in self.lines:
            painter.drawLine(line)
        for g in self.gaps:
            self._paint_gap(painter, g)

    def _paint_gap(self, painter, g: Gap):
        color = SELECTED_COLOR if g.equal else GREY
        line = self._dimension(g)
        pen = QPen(color, 1.5 if g.equal else 1)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawLine(line)
        t = self.TICK / self._zoom
        tick = QPointF(0, t) if g.axis == X else QPointF(t, 0)
        for p in (line.p1(), line.p2()):
            painter.drawLine(p - tick, p + tick)

        text = g.text()
        size = QFontMetricsF(self._font).size(0, text)
        w, h = size.width() + 10, size.height() + 2
        room = line.length() * self._zoom >= (w if g.axis == X else h) + 8
        if not room and not g.main:
            return  # (an equal distance: the same number stands next to it)
        at = QPointF(0, 0)
        if not room:  # beside the line instead of on it
            at = QPointF(0, h / 2 + 7) if g.axis == X else QPointF(-w / 2 - 7, 0)
        painter.save()
        painter.translate(line.center())
        painter.scale(1 / self._zoom, 1 / self._zoom)
        box = QRectF(at.x() - w / 2, at.y() - h / 2, w, h)
        painter.setPen(Qt.NoPen if g.equal else QPen(color, 1))
        painter.setBrush(color if g.equal else QColor("#ffffff"))
        painter.drawRoundedRect(box, 3, 3)
        painter.setFont(self._font)
        painter.setPen(QColor("#ffffff") if g.equal else color)
        painter.drawText(box, Qt.AlignCenter, text)
        painter.restore()


class Guides:
    """The guides of one page. A tool asks where to put something (`fit`), puts it there and
    shows the guides (`show`)."""

    def __init__(self, scene):
        self.scene = scene
        self._near: list[Mark] | None = None  # every element's mark, until the drawing changes
        self._shown: GuideLines | None = None
        self._targets: Targets | None = None  # what ends can be joined to, until it changes
        self._rings: JoinMarks | None = None
        self.following = frozenset()  # wires that follow what is moved now: never a target
        scene.undo_stack.indexChanged.connect(self.forget)

    def forget(self, *_):
        """The drawing changed: it is measured again when needed."""
        self._near = self._targets = None

    def item_changed(self, item):
        """An element was added to or removed from the page."""
        if isinstance(item, TRANSFORMABLE):
            self.forget()

    def _neighbours(self, marks: list[Mark]) -> dict[str, list[Mark]]:
        if self._near is None:
            self._near = [m for m in map(mark, drawing_items(self.scene)) if m is not None]
        return {
            kind: [
                m
                for m in self._near
                if m.kind == kind and not m.item.isSelected() and m.item not in self.following
            ]
            for kind in {m.kind for m in marks}
        }

    def targets(self) -> Targets:
        """What ends can be joined to (what is selected is left out when it is asked)."""
        if self._targets is None:
            self._targets = Targets(drawing_items(self.scene))
        self._targets.following = self.following
        return self._targets

    def _reach(self) -> float:
        return JOIN_PX / self.scene.zoom()

    def fit(self, marks: list[Mark], free: QPointF, grid: QPointF, ends=()) -> QPointF:
        """How far to move what `marks` describe. `free`: as far as the mouse says, `grid`: the
        same on the grid. `ends` (see connect.free_ends) come first: one that is near something
        it can be joined to goes there. Otherwise see `_fit_spacing`."""
        usual = self._fit_spacing(marks, free, grid)
        if not ends or not self.scene.options.connect:
            return usual
        return self.targets().fit(ends, free, usual, self._reach())

    def join(self, pos: QPointF, grid: QPointF, usual: QPointF) -> tuple[QPointF, bool]:
        """Where a point drawn at `pos` goes (see connect.Targets.draw_to), and whether it is
        joined to something there."""
        if not self.scene.options.connect:
            return usual, False
        at = self.targets().draw_to(pos, grid, usual, self._reach())
        return at, self.targets().joined(at)

    def _fit_spacing(self, marks: list[Mark], free: QPointF, grid: QPointF) -> QPointF:
        """Each direction takes the nearest position in line with a neighbour or evenly
        spaced, if there is one close by, else the grid."""
        if not self.scene.options.guides:
            return grid
        near = self._neighbours(marks)
        want, out = (free.x(), free.y()), [grid.x(), grid.y()]
        best = [SNAP_PX / self.scene.zoom()] * 2
        for m in marks:
            here = m.moved(*want)
            for axis in m.axes:
                for move in _targets(here, near[m.kind], axis):
                    if abs(move) < best[axis]:
                        best[axis] = abs(move)
                        out[axis] = round(want[axis] + move, 3)
        return QPointF(*out)

    def show(self, marks: list[Mark], delta: QPointF, ends=()):
        """Shows the distances and lines that hold when `marks` are moved by `delta`, and rings
        where `ends` are joined to something then."""
        self.hide()
        if ends and self.scene.options.connect:
            joined = [e + delta for e in ends if self.targets().joined(e + delta)]
            if joined:
                self._rings = JoinMarks(joined, self.scene.zoom())
                self.scene.addItem(self._rings)
        if not self.scene.options.guides:
            return
        near = self._neighbours(marks)
        best, gaps, lines = -1, [], []
        for m in marks:
            here = m.moved(delta.x(), delta.y())
            g = [gap for axis in m.axes for gap in _gaps(here, near[m.kind], axis)]
            up = [line for axis in m.axes for line in _line_up(here, near[m.kind], axis)]
            hits = sum(x.equal for x in g) + len(up)
            if hits > best:
                best, gaps, lines = hits, g, up
        if (gaps or lines) and (best > 0 or len(marks) == 1):
            self._shown = GuideLines(gaps, lines, self.scene.zoom())
            self.scene.addItem(self._shown)

    def hide(self):
        if self._rings is not None:
            self.scene.removeItem(self._rings)
            self._rings = None
        if self._shown is not None:
            self.scene.removeItem(self._shown)
            self._shown = None
