"""Snapping of ends: where symbols and wires can be connected, and what is close enough to join.

After symbols are scaled, their ends are seldom on the grid. So an end that comes near an end of
another symbol or wire, a connection dot, or any place on a wire goes exactly there. Shift turns
it off, as it does for the guides.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QGraphicsItem

from ohmplan.gui.items import ArrowItem, CircleItem, DotItem, RectItem, SymbolItem, WireItem

JOIN_PX = 9.0  # this close (on screen) to something it can be joined to, an end goes there
JOINED = 0.02  # scene units: ends this close are joined
NEAR = 0.5  # scene units, inside a symbol: parts this close touch each other
AT_EDGE = 0.8  # scene units: a lead ends this close to the edge of its symbol
TINY_LINE = 4.0  # scene units: a line this long is never too short to be a lead
# Shares of a symbol's longer side:
TINY_SHARE = 0.1  # a shorter line belongs to an arrow or a sign (see TINY_LINE)
SHORT_LEAD = 0.25  # a shorter line crossed by another is not a lead
STICKS_OUT = 0.1  # a wire through the symbol goes at least this far beyond what is beside it
BESIDE = 0.1  # parts this near to a wire are beside it
MAX_ENDS = 60  # of a big selection being moved, only this many ends look for something to join
JOIN_COLOR = QColor("#188038")
JOIN_Z = 1998


def _nearest_on(p: QPointF, a: QPointF, b: QPointF) -> tuple[QPointF, float]:
    """The point of the line a-b nearest to `p`, and where it is (0 = at a, 1 = at b)."""
    d = b - a
    square = d.x() * d.x() + d.y() * d.y()
    if square == 0:
        return QPointF(a), 0.0
    t = QPointF.dotProduct(p - a, d) / square
    t = min(1.0, max(0.0, t))
    return a + d * t, t


def _apart(p: QPointF, q: QPointF) -> float:
    return math.hypot(p.x() - q.x(), p.y() - q.y())


def _on(p: QPointF, line) -> bool:
    return _apart(p, _nearest_on(p, *line)[0]) < NEAR


def _side(a: QPointF, b: QPointF, p: QPointF) -> float:
    return (b.x() - a.x()) * (p.y() - a.y()) - (b.y() - a.y()) * (p.x() - a.x())


def _cross(one, two) -> bool:
    (a, b), (c, d) = one, two
    if any(_on(p, two) for p in one) or any(_on(p, one) for p in two):
        return False  # one only ends at the other
    return _side(a, b, c) * _side(a, b, d) < 0 and _side(c, d, a) * _side(c, d, b) < 0


def _slanted(line) -> bool:
    d = line[1] - line[0]
    return abs(d.x()) >= NEAR and abs(d.y()) >= NEAR


def _middle(line, p: QPointF) -> bool:
    """Whether `p` lies on the line, away from its ends."""
    return _on(p, line) and min(_apart(p, line[0]), _apart(p, line[1])) >= NEAR


def _leads_ends(lines, rects, r: QRectF) -> list[QPointF]:
    """The free ends of the lines that are a symbol's leads (see `_own_ends`). `rects`: what
    each line and every other part covers, the lines first; `r`: all of it."""
    longer = max(r.width(), r.height())
    found = []
    for k, line in enumerate(lines):
        a, b = line
        others = lines[:k] + lines[k + 1 :]
        upright, level = abs(a.x() - b.x()) < NEAR, abs(a.y() - b.y()) < NEAR
        if upright == level:
            found += _branch_end(line, others, r)
            continue

        def edge(p, upright=upright):  # 0: at the top or left edge, 1: bottom or right
            at, lo, hi = (p.y(), r.top(), r.bottom()) if upright else (p.x(), r.left(), r.right())
            return 0 if at - lo < AT_EDGE else 1 if hi - at < AT_EDGE else None

        if {edge(a), edge(b)} == {0, 1}:
            # right through the symbol: a wire sticks out at both ends, a plate does not
            rest = QRectF()
            m = BESIDE * longer
            beside = rects[k].adjusted(-m, 0, m, 0) if upright else rects[k].adjusted(0, -m, 0, m)
            for other in rects[:k] + rects[k + 1 :]:
                if other.intersects(beside):
                    rest = rest.united(other)
            gaps = (
                (rest.top() - r.top(), r.bottom() - rest.bottom())
                if upright
                else (rest.left() - r.left(), r.right() - rest.right())
            )
            if not rest.isNull() and min(gaps) < STICKS_OUT * longer:
                continue
            if any(_plate(line, other) for other in others):
                continue
        elif any(_middle(line, p) for other in others for p in other):
            continue  # a plate that another line ends at
        elif _apart(a, b) < SHORT_LEAD * longer and any(
            _cross(line, o) and _slanted(o) for o in others
        ):
            continue  # the short fixed contact of an Öffner
        found += [
            p for p in line if edge(p) is not None and not any(_on(p, other) for other in others)
        ]
    return found


def _plate(line, other) -> bool:
    """Whether `other` ends square at the middle of `line`, as a lead does at the bar of an
    earth or the plate of a battery."""
    d, e = line[1] - line[0], other[1] - other[0]
    square = abs(QPointF.dotProduct(d, e)) < 0.02 * _apart(*line) * _apart(*other)
    middle = (line[0] + line[1]) / 2
    return square and any(_apart(p, middle) < 0.1 * _apart(*line) for p in other)


def _branch_end(line, others, r: QRectF) -> list[QPointF]:
    """The outer end of a slanted lead that branches off a bar (a transistor's collector). The
    strokes of a hatching (Masse) are parallel, a switch blade does not start on a bar."""
    a, b = line
    d = b - a
    for other in others:
        e = other[1] - other[0]
        if abs(d.x() * e.y() - d.y() * e.x()) < 0.02 * _apart(*line) * _apart(*other):
            return []
    for inner, outer in ((a, b), (b, a)):
        at_edge = min(outer.y() - r.top(), r.bottom() - outer.y()) < NEAR
        free = not any(_on(outer, other) for other in others)  # (not a triangle's corner)
        if at_edge and free and any(_middle(other, inner) for other in others):
            return [outer]
    return []


def _own_ends(item: SymbolItem) -> list[QPointF]:
    """Where wires are connected to a symbol (in its own coordinates): the free ends of its
    leads, which run straight out to its edge. A symbol without leads (a lamp, a box) is
    connected at the middle of each side of its biggest circle or box."""
    lines, line_rects, rects = [], [], []
    for part in item.parts():
        rect = part.mapRectToParent(part.tight_rect())
        # (a flat rectangle is empty for Qt, and united() would leave it out)
        rect.adjust(-0.001, -0.001, 0.001, 0.001)
        if type(part) is WireItem and part.style.dash == "solid":
            line = part.line()
            lines.append((part.mapToParent(line.p1()), part.mapToParent(line.p2())))
            line_rects.append(rect)
        else:
            rects.append(rect)
    whole = item.own_rect()
    tiny = min(TINY_LINE, TINY_SHARE * max(whole.width(), whole.height()))
    big = [k for k, line in enumerate(lines) if _apart(*line) >= tiny]
    lines, line_rects = [lines[k] for k in big], [line_rects[k] for k in big]
    found = _leads_ends(lines, line_rects + rects, whole)
    if found:
        return found
    boxes = [
        part.mapRectToParent(part.tight_rect())
        for part in item.parts()
        if isinstance(part, (CircleItem, RectItem))
    ]
    box = max(boxes, key=lambda b: b.width() * b.height(), default=whole)
    c = box.center()
    sides = [
        QPointF(c.x(), box.top()),
        QPointF(box.right(), c.y()),
        QPointF(c.x(), box.bottom()),
        QPointF(box.left(), c.y()),
    ]
    # (a box drawn with single lines: only where there really is one)
    return sides if boxes else [p for p in sides if any(_on(p, line) for line in lines)]


def ends_of(item) -> list[QPointF]:
    """The points of an element where something can be connected (scene coordinates)."""
    if isinstance(item, SymbolItem):
        own = getattr(item, "_own_ends", None)
        if own is None:  # (what a symbol is made of never changes)
            own = item._own_ends = _own_ends(item)
        return [item.mapToScene(p) for p in own]
    if isinstance(item, WireItem) and not isinstance(item, ArrowItem):
        return [item.mapToScene(p) for p in (item.line().p1(), item.line().p2())]
    if isinstance(item, DotItem):
        return [QPointF(item.center())]
    return []


def free_ends(items) -> list[QPointF]:
    """The ends of what is being placed or moved, without those joined to each other."""
    ends = [p for item in items for p in ends_of(item)]
    free = (
        [
            p
            for i, p in enumerate(ends)
            if not any(_apart(p, q) < JOINED for q in ends[:i] + ends[i + 1 :])
        ]
        if len(ends) <= 400
        else ends
    )
    return (free or ends)[:MAX_ENDS]


class Targets:
    """Everything on a page an end can be joined to: ends and dots, and whole wires."""

    def __init__(self, items):
        self.following = frozenset()  # wires that follow what is moved now
        self.points = [(p, item) for item in items for p in ends_of(item)]
        self.lines = [
            (*ends_of(item), item)
            for item in items
            if isinstance(item, WireItem) and not isinstance(item, ArrowItem)
        ]

    def _moving(self, item) -> bool:
        return item.isSelected() or item in self.following

    def point(self, p: QPointF, reach: float):
        """The nearest end or dot within `reach` of `p`: (how far, where), or None."""
        best = None
        for q, item in self.points:
            if abs(q.x() - p.x()) > reach or abs(q.y() - p.y()) > reach or self._moving(item):
                continue
            far = _apart(p, q)
            if far <= reach and (best is None or far < best[0]):
                best = (far, q)
        return best

    def line(self, p: QPointF, reach: float):
        """The nearest wire within `reach` of `p`: (how far, where, from, to), or None."""
        best = None
        for a, b, item in self.lines:
            if self._moving(item):
                continue
            q, _t = _nearest_on(p, a, b)
            far = _apart(p, q)
            if far <= reach and (best is None or far < best[0]):
                best = (far, q, a, b)
        return best

    def joined(self, p: QPointF) -> bool:
        return self.point(p, JOINED) is not None or self.line(p, JOINED) is not None

    def draw_to(self, pos: QPointF, grid: QPointF, usual: QPointF, reach: float) -> QPointF:
        """Where a point drawn at `pos` goes. `grid`: the grid point there, `usual`: where it
        goes without anything to join. The grid comes first, so that details can be drawn close
        beside each other: only what is off the grid, and nearer than the grid, pulls."""
        hit = self.point(pos, min(reach, _apart(pos, grid)))
        if hit is not None:
            return _round(hit[1])
        best, at = reach, usual
        for a, b, item in self.lines:
            if self._moving(item):
                continue
            if abs(a.y() - b.y()) < JOINED:  # level
                far, to_grid = abs(pos.y() - a.y()), abs(pos.y() - grid.y())
                along, lo, hi = usual.x(), min(a.x(), b.x()), max(a.x(), b.x())
                spot = QPointF(usual.x(), a.y())
            elif abs(a.x() - b.x()) < JOINED:  # upright
                far, to_grid = abs(pos.x() - a.x()), abs(pos.x() - grid.x())
                along, lo, hi = usual.y(), min(a.y(), b.y()), max(a.y(), b.y())
                spot = QPointF(a.x(), usual.y())
            else:
                continue  # slanted: only its ends
            if lo <= along <= hi and far < to_grid and far <= best:
                best, at = far, _round(spot)
        return at

    def fit(self, ends, free: QPointF, usual: QPointF, reach: float) -> QPointF:
        """How far to move `ends`. `free`: as far as the mouse says; `usual`: where they would
        go without anything to join. An end near another end goes exactly there; one near a wire
        goes onto it, and along the wire it stays where it would usually be."""
        hits = [(hit, e) for e in ends if (hit := self.point(e + free, reach)) is not None]
        if hits:
            (_far, at), end = min(hits, key=lambda h: h[0][0])
            return _round(at - end)
        hits = [(hit, e) for e in ends if (hit := self.line(e + free, reach)) is not None]
        if hits:
            (_far, at, a, b), end = min(hits, key=lambda h: h[0][0])
            return _round(_along(end + usual, at, a, b) - end)
        return usual


def _round(p: QPointF) -> QPointF:
    return QPointF(round(p.x(), 3), round(p.y(), 3))


def _along(usual: QPointF, at: QPointF, a: QPointF, b: QPointF) -> QPointF:
    """The place on the wire a-b level with `usual` if the wire is level or upright and reaches
    that far, else `at` (the nearest place)."""
    if abs(a.y() - b.y()) < JOINED and min(a.x(), b.x()) <= usual.x() <= max(a.x(), b.x()):
        return QPointF(usual.x(), a.y())
    if abs(a.x() - b.x()) < JOINED and min(a.y(), b.y()) <= usual.y() <= max(a.y(), b.y()):
        return QPointF(a.x(), usual.y())
    return at


class JoinMarks(QGraphicsItem):
    """Green rings where ends are joined. Their size is in screen pixels, whatever the zoom."""

    SIZE = 6.0

    def __init__(self, points, zoom: float):
        super().__init__()
        self.points, self._r = points, self.SIZE / zoom
        self.setZValue(JOIN_Z)
        self.setAcceptedMouseButtons(Qt.NoButton)
        xs, ys = [p.x() for p in points], [p.y() for p in points]
        m = 2 * self._r
        self._rect = QRectF(QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys)))
        self._rect.adjust(-m, -m, m, m)

    def boundingRect(self):
        return self._rect

    def paint(self, painter, option, widget=None):
        pen = QPen(JOIN_COLOR, 2)
        pen.setCosmetic(True)
        painter.setPen(pen)
        for p in self.points:
            painter.drawEllipse(p, self._r, self._r)
