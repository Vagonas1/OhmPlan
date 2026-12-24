"""Snapping of ends: where symbols and wires can be connected, and what is close enough to join.

After symbols are scaled, their ends are seldom on the grid. So an end that comes near an end of
another symbol or wire, a connection dot, or any place on a wire goes exactly there. Shift turns
it off, as it does for the guides.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QGraphicsItem

from ohmplan.gui.items import (
    ArrowItem,
    CircleItem,
    DotItem,
    HalfEllipseItem,
    RectItem,
    SymbolItem,
    WireItem,
)

JOIN_PX = 9.0  # this close (on screen) to something it can be joined to, an end goes there
JOINED = 0.02  # scene units: ends this close are joined
NEAR = 0.5  # scene units, inside a symbol: parts this close touch each other
SAME_LINE = 0.05  # scene units: lines this near to one line lie on each other
AT_EDGE = 0.8  # scene units: a lead ends this close to the edge of its symbol
TINY_LINE = 4.0  # scene units: a line this long is never too short to be a lead
# Shares of a symbol's longer side:
TINY_SHARE = 0.1  # a shorter line belongs to an arrow or a sign (see TINY_LINE)
SHORT_LEAD = 0.2  # a shorter line crossed by another is not a lead
STICKS_OUT = 0.1  # a wire through the symbol goes at least this far beyond what is beside it
NEAR_EDGE = 1.5  # scene units: the same if no lead ends at the edge itself
BESIDE = 0.1  # parts this near to a wire are beside it
LINK = 8.0  # two lines this many times longer than the gap between them are a mechanical link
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


def _in_one(lines, rects):
    """The same drawing without lines that lie on each other: they become one. (`rects`: what
    each line covers.)"""
    lines, rects = list(lines), list(rects)
    k = 0
    while k < len(lines):
        a, b = lines[k]
        d = (b - a) / _apart(a, b)
        for n in range(k + 1, len(lines)):
            other = lines[n]
            if any(abs(_side(a, b, p)) / _apart(a, b) >= SAME_LINE for p in other):
                continue  # not in line with it
            at = sorted(QPointF.dotProduct(p - a, d) for p in other)
            if at[1] < SAME_LINE or at[0] > _apart(a, b) - SAME_LINE:
                continue  # in line with it, but not over it
            both = sorted((a, b, *other), key=lambda p: QPointF.dotProduct(p - a, d))
            lines[k], rects[k] = (both[0], both[-1]), rects[k].united(rects[n])
            del lines[n], rects[n]
            break  # the longer line may reach others now
        else:
            k += 1
    return lines, rects


def _leads_ends(lines, rects, r: QRectF, dots=(), boxes=(), reach=AT_EDGE) -> list[QPointF]:
    """The free ends of the lines that are a symbol's leads (see `_own_ends`). `rects`: what
    each line and every other part covers, the lines first; `r`: all of it; `dots`: connection
    dots; `boxes`: what the boxes cover."""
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
            return 0 if at - lo < reach else 1 if hi - at < reach else None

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
        elif any(
            _middle(line, p) and not any(_apart(p, dot) < NEAR for dot in dots)
            for other in others
            for p in other
        ) or any(_plate(line, other) for other in others):
            continue  # a plate that another line ends at (with a dot it is a branch)
        elif _apart(a, b) < SHORT_LEAD * longer and any(
            _cross(line, o) and _slanted(o) and _apart(*o) > _apart(a, b) for o in others
        ):
            continue  # the short fixed contact of an Öffner (not a lead with a small stroke)
        elif any(_sign(line, other) for other in others) or _tail(line, others, boxes, longer):
            continue
        found += [
            p for p in line if edge(p) is not None and not any(_on(p, other) for other in others)
        ]
    return found


def _sign(line, other) -> bool:
    """Whether two lines are a plus sign, or the double line of a mechanical link."""
    d, e = line[1] - line[0], other[1] - other[0]
    one, two = _apart(*line), _apart(*other)
    if abs(QPointF.dotProduct(d, e)) < 0.02 * one * two:
        return _apart(line[0] + line[1], other[0] + other[1]) < 2 * NEAR
    if abs(d.x() * e.y() - d.y() * e.x()) > 0.02 * one * two:
        return False
    gap = min(_apart(p, q) for p in line for q in other)
    return NEAR < gap < min(one, two) / LINK


def _tail(line, others, boxes, longer: float) -> bool:
    """Whether a short line is the bent end of a stroke through a box (NTC, varistor)."""
    return _apart(*line) < TINY_SHARE * longer and any(
        _slanted(o)
        and any(_apart(p, q) < NEAR for p in line for q in o)
        and any(box.contains((o[0] + o[1]) / 2) for box in boxes)
        for o in others
    )


def _gate(line, others, tiny: float) -> bool:
    """Whether a very short line goes on from the end of a slanted one (a thyristor's gate)."""
    return _apart(*line) > 0.75 * tiny and any(
        _slanted(o) and any(_apart(p, q) < NEAR for p in line for q in o) for o in others
    )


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
    if any(_cross(line, other) for other in others):
        return []  # a stroke through a wire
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


def terminal_ends(item: SymbolItem) -> list[QPointF]:
    """The ends of a symbol's leads (in its own coordinates), row by row from the top left: the
    order of its numbers. Empty for a symbol without leads (a lamp in an installation plan)."""
    ends = _ends_in(item)
    if not item._has_leads:
        return []
    return sorted(ends, key=lambda p: (round(p.y()), p.x()))


def _ends_in(item: SymbolItem) -> list[QPointF]:
    own = getattr(item, "_own_ends", None)
    if own is None:  # (what a symbol is made of never changes)
        item._has_leads = False  # (_own_ends finds out)
        own = item._own_ends = _own_ends(item)
    return own


def _own_ends(item: SymbolItem) -> list[QPointF]:
    """Where wires are connected to a symbol (in its own coordinates): the free ends of its
    leads, which run straight out to its edge. A symbol without leads (a lamp, a box) is
    connected at the middle of each side of its biggest circle or box, a switch of an
    installation plan at its circle."""
    lines, line_rects, rects = [], [], []
    dots = [part.mapToParent(part.center()) for part in item.parts() if isinstance(part, DotItem)]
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
    big = [
        k
        for k, line in enumerate(lines)
        if _apart(*line) >= tiny or _gate(line, lines[:k] + lines[k + 1 :], tiny)
    ]
    lines, line_rects = [lines[k] for k in big], [line_rects[k] for k in big]
    lines, line_rects = _in_one(lines, line_rects)
    boxes = [
        part.mapRectToParent(part.tight_rect())
        for part in item.parts()
        if isinstance(part, (CircleItem, RectItem)) and not isinstance(part, HalfEllipseItem)
    ]
    circles = [
        part.mapRectToParent(part.tight_rect())
        for part in item.parts()
        if isinstance(part, CircleItem)
    ]
    levers = [
        box
        for box in circles
        if any(_lever(line, box) for line in lines)
        and not any(b is not box and b != box and b.contains(box) for b in boxes)
    ]
    if levers:
        boxes = levers
    else:
        inner = QRectF()  # without arrows drawn across the symbol, they go beyond its leads
        for part in item.parts():
            if not isinstance(part, ArrowItem):
                inner = inner.united(
                    part.mapRectToParent(part.tight_rect()).adjusted(-0.001, -0.001, 0.001, 0.001)
                )
        for reach in (AT_EDGE, NEAR_EDGE):
            found = _leads_ends(lines, line_rects + rects, inner, dots, boxes, reach)
            if found:
                item._has_leads = True
                return found
    box = max(boxes, key=lambda b: b.width() * b.height(), default=whole)
    # (a box drawn with single lines: only where there really is one)
    drawn = [p for p in _sides(whole) if any(_on(p, line) for line in lines)]
    small = box.width() * box.height() < whole.width() * whole.height() / 2
    if not boxes or (len(drawn) > 2 and small):
        return drawn or dots
    return _sides(box)


def _sides(box: QRectF) -> list[QPointF]:
    c = box.center()
    return [
        QPointF(c.x(), box.top()),
        QPointF(box.right(), c.y()),
        QPointF(c.x(), box.bottom()),
        QPointF(box.left(), c.y()),
    ]


def _lever(line, circle: QRectF) -> bool:
    """Whether a slanted line starts on the circle and goes outwards (a switch in an
    installation plan)."""
    c, r = circle.center(), circle.width() / 2
    near, far = sorted(_apart(p, c) for p in line)
    return _slanted(line) and abs(near - r) < NEAR and far > 1.5 * r


def ends_of(item) -> list[QPointF]:
    """The points of an element where something can be connected (scene coordinates)."""
    if isinstance(item, SymbolItem):
        return [item.mapToScene(p) for p in _ends_in(item)]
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
