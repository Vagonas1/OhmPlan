"""Wires that follow a symbol being moved.

A wire that ends at an end of a moved symbol stays connected. Level and upright wires stay so:

- the wire just gets longer or shorter when the symbol moves along it;
- moved sideways, it is shifted as a whole if its other end allows it: that end is free, is a
  corner (the wire around the corner gets longer or shorter), or lies on a wire it can slide
  along (with its connection dot; past a corner or branch at its end that wire gets longer).
  A corner moved back past a branch lies on the wire then, with a new dot;
- else its other end stays and the wire gets a step in the middle. The steps of several wires
  beside each other (three poles) lie so that they never cross.

No wire may come to lie on a wire it is not connected to, or end at it: that would look like a
connection. Then the steps go somewhere else, also those that were there before the move.
"""

from bisect import bisect_left
from dataclasses import dataclass, field
from itertools import pairwise

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt

from ohmplan.gui.commands import AddItemsCommand, RemoveItemsCommand, TransformItemsCommand
from ohmplan.gui.connect import ends_of
from ohmplan.gui.items import (
    ArrowItem,
    DotGeom,
    DotItem,
    FillItem,
    LinePreview,
    SymbolItem,
    TextItem,
    WireItem,
)
from ohmplan.gui.serialize import drawing_items

TOUCH = 0.3  # scene units: ends this close are connected
EPS = 0.01
SHIFTS = (0, 1, -1, 2, -2, 3, -3)  # where else steps are tried, if they lie on other wires
STEPS = (20.0, 10.0, 5.0, 2.5, 1.25)  # how far apart the steps of wires are, if there is room


def _same(p: QPointF, q: QPointF) -> bool:
    return abs(p.x() - q.x()) < TOUCH and abs(p.y() - q.y()) < TOUCH


def _is_wire(item) -> bool:
    return isinstance(item, WireItem) and not isinstance(item, ArrowItem)


def _axis(line: QLineF) -> int | None:
    """0: a level line, 1: an upright one, None: slanted."""
    if abs(line.dy()) < EPS:
        return 0
    return 1 if abs(line.dx()) < EPS else None


def _get(p: QPointF, axis: int) -> float:
    return p.x() if axis == 0 else p.y()


def _point(axis: int, along: float, across: float) -> QPointF:
    return QPointF(along, across) if axis == 0 else QPointF(across, along)


def _inside(p: QPointF, line: QLineF) -> bool:
    """Whether `p` lies on a level or upright line, away from its ends."""
    axis = _axis(line)
    if axis is None or abs(_get(p, 1 - axis) - _get(line.p1(), 1 - axis)) >= TOUCH:
        return False
    lo, hi = sorted((_get(line.p1(), axis), _get(line.p2(), axis)))
    return lo + TOUCH <= _get(p, axis) <= hi - TOUCH


def _span(line: QLineF, axis: int) -> tuple[float, float, float]:
    """A level or upright line: (where across, from, to)."""
    lo, hi = sorted((_get(line.p1(), axis), _get(line.p2(), axis)))
    return _get(line.p1(), 1 - axis), lo, hi


class _Nets:
    """Which wires are connected with each other when the move starts, and where wires would
    seem to be connected although they are not."""

    def __init__(self, items, wires):
        self._up = {w: w for w in wires}
        self._lines = ([], [])  # level and upright wires: (across, from, to, number, wire)
        for n, w in enumerate(wires):
            axis = _axis(w.line())
            if axis is not None:
                self._lines[axis].append((*_span(w.line(), axis), n, w))
        for found in self._lines:
            found.sort(key=lambda f: f[0])
        spots = _Spots()
        for w in wires:
            for p in (w.line().p1(), w.line().p2()):
                spots.add(p, w)
        for w in wires:
            for p in (w.line().p1(), w.line().p2()):
                for other in [*spots.at(p), *self._through(p)]:
                    self._up[self.of(other)] = self.of(w)
        self._ends = []  # everything that ends somewhere: (where, what, net)
        for item in items:
            for p in ends_of(item):
                on = item if item in self._up else next(iter([*spots.at(p), *self._through(p)]), 0)
                self._ends.append((p, item, self.of(on) if on else item))
        self._still = None

    def of(self, wire):
        while self._up[wire] is not wire:
            wire = self._up[wire]
        return wire

    @staticmethod
    def _near(found: list, across: float):
        n = bisect_left(found, across - TOUCH, key=lambda f: f[0])
        while n < len(found) and found[n][0] < across + TOUCH:
            yield found[n]
            n += 1

    def _through(self, p: QPointF):
        for axis in (0, 1):
            at = _get(p, axis)
            for _across, lo, hi, _n, wire in self._near(self._lines[axis], _get(p, 1 - axis)):
                if lo - TOUCH < at < hi + TOUCH:
                    yield wire

    def start(self, changing):
        """`changing`: what may change during the move."""
        gone = set(changing)
        lines = tuple([f for f in found if f[4] not in gone] for found in self._lines)
        ends = [(p, net) for p, item, net in self._ends if item not in gone]
        self._still = (
            lines,
            tuple(
                sorted(
                    ((_get(p, 1 - axis), _get(p, axis), net) for p, net in ends), key=lambda f: f[0]
                )
                for axis in (0, 1)
            ),
        )

    def wrong(self, new: list) -> tuple[int, int]:
        """How many false connections the lines `new` (line, net) have, and how often they
        cross each other."""
        lines, ends = self._still
        new = self._in_one(new)
        count = crossings = 0
        for n, (line, net) in enumerate(new):
            axis = _axis(line)
            if axis is not None:
                across, lo, hi = _span(line, axis)
                for _at, low, high, _n, wire in self._near(lines[axis], across):
                    count += low < hi - EPS and high > lo + EPS and self.of(wire) is not net
                for _at, at, other in self._near(ends[axis], across):
                    count += lo - TOUCH < at < hi + TOUCH and other is not net
            for p in (line.p1(), line.p2()):
                for axis2 in (0, 1):
                    at = _get(p, axis2)
                    for _a, low, high, _n, wire in self._near(lines[axis2], _get(p, 1 - axis2)):
                        count += low - TOUCH < at < high + TOUCH and self.of(wire) is not net
            for other, net2 in new[:n]:
                if net2 is net:
                    continue
                if any(self._touch(p, other) for p in (line.p1(), line.p2())) or any(
                    self._touch(p, line) for p in (other.p1(), other.p2())
                ):
                    count += 1
                elif axis is not None and _axis(other) == 1 - axis:
                    across, lo, hi = _span(line, axis)
                    across2, low, high = _span(other, 1 - axis)
                    crossings += lo < across2 < hi and low < across < high
        return count, crossings

    @staticmethod
    def _touch(p: QPointF, line: QLineF) -> bool:
        return _inside(p, line) or _same(p, line.p1()) or _same(p, line.p2())

    @staticmethod
    def _in_one(new: list) -> list:
        """Without lines that have no length; the two they were between are one."""
        lines = [(line, net) for line, net in new if line.length() > EPS]
        for lost, net in new:
            if lost.length() > EPS:
                continue
            p = lost.p1()
            here = [
                f for f in lines if f[1] is net and (_same(f[0].p1(), p) or _same(f[0].p2(), p))
            ]
            if len(here) != 2 or _axis(here[0][0]) is None:
                continue
            a, b = (f[0].p2() if _same(f[0].p1(), p) else f[0].p1() for f in here)
            if _axis(here[0][0]) == _axis(here[1][0]) and _inside(p, QLineF(a, b)):
                lines = [f for f in lines if f is not here[0] and f is not here[1]]
                lines.append((QLineF(a, b), net))
        return lines


class _Spots:
    """Finds what is at a point without going through everything."""

    def __init__(self):
        self._cells: dict = {}

    def add(self, p: QPointF, what):
        self._cells.setdefault((round(p.x()), round(p.y())), []).append((p, what))

    def at(self, p: QPointF) -> list:
        x, y = round(p.x()), round(p.y())
        return [
            what
            for i in (x - 1, x, x + 1)
            for j in (y - 1, y, y + 1)
            for q, what in self._cells.get((i, j), ())
            if _same(p, q)
        ]


@dataclass
class _Arm:
    """A wire with one end at something that moves."""

    wire: WireItem
    end: int  # which of its ends moves (0 or 1)
    axis: int | None
    far: str = "fixed"  # its other end: "free", "corner", "slide" or "fixed"
    stay: QPointF | None = None  # up to here the wire stays (its far end, or a branch on it)
    around: tuple | None = None  # corner: (the other wire, which of its ends is here)
    held: list = field(default_factory=list)  # corner: where something is on the other wire
    # corner: the wire after the next corner and which of its ends is there. Between the two
    # corners the wire is a step, which can lie anywhere up to `limit`. Fixed: a wire that goes
    # straight on, so the step can lie there, too.
    beyond: tuple | None = None
    limit: QPointF | None = None
    rail: WireItem | None = None  # slide: the wire it slides along
    grows: tuple = (False, False)  # slide: which ends of that wire can go on
    dots: list = field(default_factory=list)  # at its far end, moving with it


class Follower:
    """Made when a move starts; `update` puts the wires where they belong for a movement,
    `leave` puts them back, `push` makes the undo step."""

    def __init__(self, scene, moved):
        self.scene = scene
        self.ends: dict = {}  # (wire, 0 or 1) that move just like the symbol
        self.arms: list[_Arm] = []
        self.dots: list[DotItem] = []  # on the moved ends
        self.changed: list = []  # wires and dots that may change
        self.previews: list[LinePreview] = []
        self.ghosts: list[DotItem] = []  # shown for `new_dots`
        self.new_dots: list = []  # new connection dots: (where, color)
        self.pieces: list = []  # new lines: (line, style, the wire they belong to)
        if scene.options.follow and any(isinstance(i, SymbolItem) for i in moved):
            self._plan(moved)
        self.old = [item.geometry() for item in self.changed]
        self.crossed = 0
        if self.changed:
            wires = [w for w in self.changed if _is_wire(w)]
            self.crossed = self.nets.wrong([(w.line(), self.nets.of(w)) for w in wires])[1]

    # --- the plan ---
    def _plan(self, moved):
        moving = _Spots()
        for item in moved:
            for p in ends_of(item):
                moving.add(p, item)
        still = [i for i in drawing_items(self.scene) if not i.isSelected()]
        self.wires = [i for i in still if _is_wire(i)]
        spots = _Spots()  # what ends where, of all that is not moved by hand
        for item in still:
            for k, p in enumerate(ends_of(item)):
                spots.add(p, (item, k))
        self.spots = spots
        for wire in self.wires:
            line = wire.line()
            for k, p in enumerate((line.p1(), line.p2())):
                if moving.at(p):
                    self.ends[wire, k] = True
        if not self.ends:
            return
        self.dots = [i for i in still if isinstance(i, DotItem) and moving.at(i.center())]
        singles = [w for w in dict.fromkeys(w for w, _k in self.ends) if not self._both(w)]
        self.arms = [self._arm(w, 0 if (w, 0) in self.ends else 1) for w in singles]
        # a corner between two wires that both follow moves like the symbol
        by_wire = {arm.wire: arm for arm in self.arms}
        for arm in self.arms:
            other = by_wire.get(arm.around[0]) if arm.far == "corner" else None
            if other is not None and other.far == "corner" and other.around[0] is arm.wire:
                self.ends[arm.wire, 1 - arm.end] = True
                self.dots += [d for d in arm.dots if d not in self.dots]
        self.arms = [a for a in self.arms if not self._both(a.wire)]
        following = {w for w, _k in self.ends}
        for arm in self.arms:
            if arm.far == "corner" and arm.around[0] in following:
                arm.far = "fixed"
        wires = dict.fromkeys(following)
        wires.update(dict.fromkeys(a.around[0] for a in self.arms if a.far == "corner"))
        for arm in self.arms:
            if arm.far == "corner" or arm.far == "fixed" and arm.axis is not None:
                self._look_beyond(arm, wires)
        wires.update(dict.fromkeys(a.beyond[0] for a in self.arms if a.beyond))
        wires.update(dict.fromkeys(a.rail for a in self.arms if a.far == "slide"))
        dots = dict.fromkeys(self.dots + [d for a in self.arms for d in a.dots])
        self.changed = [*wires, *dots]
        self.nets = _Nets(still, self.wires)
        self.nets.start(self.changed)

    @staticmethod
    def _far(arm) -> QPointF:
        return arm.wire.line().p2() if arm.end == 0 else arm.wire.line().p1()

    def _look_beyond(self, arm, taken):
        """Finds out whether the wire around the corner is a step that can be shifted."""
        if arm.far == "corner":
            other, k = arm.around
        elif arm.around is None and _same(arm.stay, self._far(arm)):
            other, k = arm.wire, arm.end
        else:
            return
        q = other.line().p2() if k == 0 else other.line().p1()
        here = [i for i in self.spots.at(q) if i[0] is not other]
        if arm.held or arm.dots or len(here) != 1 or not _is_wire(here[0][0]):
            return
        last, end = here[0]
        line = last.line()
        rails = any(_inside(q, w.line()) for w in self.wires)
        slides = any(a.rail is last for a in self.arms)
        if last in taken or _axis(line) != arm.axis or rails or slides or self._shape_at(q):
            return
        if any(a.beyond and a.beyond[0] is last for a in self.arms):
            return
        far = line.p2() if end == 0 else line.p1()
        branches = self._on(line, (last,))
        at = _get(q, arm.axis)
        arm.limit = min([far, *branches], key=lambda p: abs(_get(p, arm.axis) - at))
        arm.beyond = here[0]

    def _both(self, wire) -> bool:
        return (wire, 0) in self.ends and (wire, 1) in self.ends

    def _on(self, line: QLineF, but=()) -> list[QPointF]:
        """The ends of other elements that lie on a wire, between its ends."""
        return [
            p
            for cell in self.spots._cells.values()
            for p, (item, _k) in cell
            if item not in but and _inside(p, line)
        ]

    def _arm(self, wire, end: int) -> _Arm:
        line = wire.line()
        near, far = (line.p1(), line.p2()) if end == 0 else (line.p2(), line.p1())
        axis = _axis(line)
        arm = _Arm(wire, end, axis, stay=far)
        if axis is None:
            return arm
        branches = self._on(line, (wire,))
        if branches:  # the part up to the last branch stays where it is
            arm.stay = min(branches, key=lambda p: abs(_get(p, axis) - _get(near, axis)))
            return arm
        here = [(i, k) for i, k in self.spots.at(far) if i is not wire]
        dots = [i for i, _k in here if isinstance(i, DotItem)]
        here = [(i, k) for i, k in here if not isinstance(i, DotItem)]
        rails = [w for w in self.wires if w is not wire and _inside(far, w.line())]
        slanted = [
            w
            for w in self.wires
            if w is not wire and _axis(w.line()) is None and self._near(w, far)
        ]
        if slanted or self._shape_at(far):
            return arm
        if not here and not rails:
            arm.far, arm.dots = "free", dots
        elif len(here) == 1 and not rails and _is_wire(here[0][0]):
            if _axis(here[0][0].line()) == 1 - axis:
                arm.far, arm.around, arm.dots = "corner", here[0], dots
                arm.held = self._on(here[0][0].line(), (here[0][0],))
        elif not here and len(rails) == 1 and _axis(rails[0].line()) == 1 - axis:
            arm.far, arm.rail, arm.dots = "slide", rails[0], dots
            arm.grows = (self._may_grow(rails[0], 0), self._may_grow(rails[0], 1))
        return arm

    @staticmethod
    def _near(wire, p: QPointF) -> bool:
        return wire.area(TOUCH).contains(p)

    def _shape_at(self, p: QPointF) -> bool:
        """Whether the wire ends at a drawn shape or a symbol there."""
        box = QRectF(p.x() - TOUCH, p.y() - TOUCH, 2 * TOUCH, 2 * TOUCH)
        for item in self.scene.items(box, Qt.IntersectsItemShape):
            if item.parentItem() is not None or item.isSelected() or not hasattr(item, "geometry"):
                continue
            if _is_wire(item) or isinstance(item, (DotItem, TextItem, FillItem)):
                continue
            if isinstance(item, SymbolItem) or item.area(1.0).intersects(box):
                return True
        return False

    # --- while moving ---
    def _solve(self, delta: QPointF):
        """The first way to lay the wires that has no false connections, else the one with the
        fewest: (new points of the wires' ends, movements of dots, new lines,
        new dots)."""
        if delta.isNull():
            return {}, {}, [], []
        corners = [a for a in self.arms if a.far == "corner"]
        steps = {id(a) for a in corners if a.beyond}
        best = None
        every = {id(a) for a in self.arms if a.far in ("corner", "slide")}
        for bent in dict.fromkeys((frozenset(), frozenset(steps), frozenset(every))):
            for shift in SHIFTS:
                *found, stepped = self._lay(delta, bent, shift)
                wrong = self._wrong(found, corners, bent, delta)
                if best is None or wrong < best[0]:
                    best = (wrong, found)
                if wrong == (0, 0):
                    return found
                if not stepped:
                    break  # nothing there that could be shifted
        return best[1]

    def _wrong(self, found, corners, bent, delta) -> tuple[int, int]:
        """How bad a way to lay the wires is: false connections, then new crossings."""
        ends, _dots, pieces, _new_dots = found
        new = [
            (
                QLineF(ends.get((w, 0), state.p1()), ends.get((w, 1), state.p2())),
                self.nets.of(w),
            )
            for w, state in zip(self.changed, self.old)
            if _is_wire(w)
        ]
        new += [(line, self.nets.of(wire)) for line, _style, wire in pieces]
        count, crossings = self.nets.wrong(new)
        old = self._old_ends()
        for arm in corners:  # a symbol moved past a step that could be somewhere else
            if arm.beyond and id(arm) not in bent:
                level = _get(old[arm.wire, 1 - arm.end], arm.axis)
                before = _get(old[arm.wire, arm.end], arm.axis)
                now = before + _get(delta, arm.axis)
                count += (now - level) * (before - level) <= 0
        # (what crossed before the move was drawn that way)
        return count, max(0, crossings - self.crossed)

    def _lay(self, delta: QPointF, bent, shift: int):
        """One way to lay the wires: like `_solve`, and whether there are steps that can be
        shifted. `bent`: the corners (ids of arms) that do not just move along."""
        ends, dots, pieces = {}, dict.fromkeys(self.dots, delta), []
        new_dots = []

        def put(wire, k, p):
            ends[wire, k] = QPointF(round(p.x(), 3), round(p.y(), 3))

        old = self._old_ends()
        for wire, k in self.ends:
            put(wire, k, old[wire, k] + delta)
        steps = []
        # what slides comes last: the wire it slides along may change, too
        for arm in sorted(self.arms, key=lambda arm: arm.far == "slide"):
            if arm.axis is None:
                continue
            across = _get(delta, 1 - arm.axis)
            along = _point(arm.axis, 0.0, across)
            rail = None
            if arm.far == "slide":
                rail = self._now(arm, ends, old)
                if _axis(rail) == 1 - arm.axis:  # it may have moved along with the symbol
                    at = _get(old[arm.wire, 1 - arm.end], arm.axis)
                    along += _point(arm.axis, _get(rail.p1(), arm.axis) - at, 0.0)
            if abs(along.x()) + abs(along.y()) < EPS and not (id(arm) in bent and arm.beyond):
                continue
            far = old[arm.wire, 1 - arm.end] + along
            if id(arm) in bent:
                steps.append(arm)
                continue
            if arm.far == "corner":
                other, k = arm.around
                start = ends.get((other, 1 - k), old[other, 1 - k])
                line = QLineF(start, far)
                if all(_inside(p, line) or _same(p, far) for p in arm.held):
                    put(other, k, far)
                else:  # past a branch on the other wire, which ends there now
                    last = max(arm.held, key=lambda p: QLineF(start, p).length())
                    if not _inside(far, QLineF(start, last)):
                        steps.append(arm)
                        continue
                    put(other, k, last)
                    if not arm.dots:
                        new_dots.append((far, arm.wire.style.color))
            elif arm.far == "fixed":
                steps.append(arm)
                continue
            elif arm.far == "slide" and not _inside(
                far, rail
            ):  # beyond the end of the wire it slides along
                k = 0 if QLineF(far, rail.p1()).length() < QLineF(far, rail.p2()).length() else 1
                if not arm.grows[k] or _axis(rail) != 1 - arm.axis:
                    steps.append(arm)
                    continue
                if not _same(far, rail.p1() if k == 0 else rail.p2()):
                    put(arm.rail, k, far)
            put(arm.wire, 1 - arm.end, far)
            dots.update(dict.fromkeys(arm.dots, along))
        for arm, level in self._levels(steps, old, ends, shift):
            a, b = old[arm.wire, 1 - arm.end], ends[arm.wire, arm.end]
            axis = arm.axis
            if arm.beyond:
                last, end = arm.beyond
                near = _point(axis, level, _get(b, 1 - axis))
                there = _point(axis, level, _get(old[last, end], 1 - axis))
                put(arm.wire, 1 - arm.end, near)
                put(last, end, there)
                if arm.far == "corner":
                    other, k = arm.around
                    put(other, k, near)
                    put(other, 1 - k, there)
                else:
                    pieces.append((QLineF(near, there), arm.wire.style, arm.wire))
                continue
            points = [
                a,
                _point(axis, level, _get(a, 1 - axis)),
                _point(axis, level, _get(b, 1 - axis)),
                b,
            ]
            path = points[:1]
            for p in points[1:]:
                if QLineF(path[-1], p).length() > EPS:
                    path.append(p)
            put(arm.wire, arm.end, path[1] if len(path) > 1 else a)
            pieces += [(QLineF(p, q), arm.wire.style, arm.wire) for p, q in pairwise(path[1:])]
        return ends, dots, pieces, new_dots, bool(steps)

    def _may_grow(self, rail, k: int) -> bool:
        """Whether an end of a wire can go on: if another wire joins it there, and no symbol or
        shape does. (A wire with a free end was drawn that long.)"""
        p = rail.line().p1() if k == 0 else rail.line().p2()
        here = [i for i, _k in self.spots.at(p) if i is not rail and not isinstance(i, DotItem)]
        return bool(here) and all(_is_wire(i) for i in here) and not self._shape_at(p)

    @staticmethod
    def _now(arm, ends, old) -> QLineF:
        """Where the wire that `arm` slides along is after this movement."""
        a, b = ((arm.rail, k) for k in (0, 1))
        return QLineF(ends.get(a, old[a]), ends.get(b, old[b]))

    def _old_ends(self) -> dict:
        found = {}
        for item, state in zip(self.changed, self.old):
            if _is_wire(item):
                found[item, 0], found[item, 1] = state.p1(), state.p2()
        return found

    @staticmethod
    def _levels(arms, old, ends, shift: int):
        """Where each wire gets its step: (arm, position along the wire)."""
        groups: dict = {}
        for arm in arms:
            stay = arm.limit if arm.beyond else arm.stay
            start = old[arm.beyond] if arm.beyond else old[arm.wire, 1 - arm.end]
            f, b = _get(stay, arm.axis), _get(ends[arm.wire, arm.end], arm.axis)
            before = _get(old[arm.wire, arm.end], arm.axis)
            if (b - f) * (before - f) < 0 and not _same(stay, start) and not arm.beyond:
                yield arm, f  # moved past the branch: it steps right at the branch
                continue
            # the step goes from one of these to the other
            one, two = _get(start, 1 - arm.axis), _get(ends[arm.wire, arm.end], 1 - arm.axis)
            usual = _get(start, arm.axis) if arm.beyond and arm.far == "corner" else None
            if abs(one - two) < EPS:  # no step is needed now
                yield arm, (usual if usual and min(f, b) < usual < max(f, b) else (f + b) / 2)
                continue
            side = 1 if two > one else -1
            groups.setdefault((arm.axis, b >= f, side), []).append((arm, f, b, one, two, usual))
        for (_axis_, forward, side), group in groups.items():
            # the first in the direction of the step comes first, so none cross
            group.sort(key=lambda g: -side * g[3])
            spans = sorted(sorted(g[3:5]) for g in group)
            apart = all(p[1] + TOUCH < q[0] for p, q in pairwise(spans))
            count = 1 if apart else len(group)
            lo = max(min(g[1], g[2]) for g in group)
            hi = min(max(g[1], g[2]) for g in group)
            usual = [g[5] for g in group if g[5] is not None]
            for n, (arm, f, b, _one, _two, _usual) in enumerate(group):
                low, high = (lo, hi) if hi - lo > EPS else (min(f, b), max(f, b))
                n, way = (n if count > 1 else 0), (1 if forward else -1)
                room, middle = high - low, (low + high) / 2
                step = next((s for s in STEPS if s * (count + 1) <= room), None)
                if step is None:
                    yield arm, middle + way * (n - (count - 1) / 2) * room / (count + 1)
                    continue
                if usual:  # steps that are already there stay near their place
                    edge = (count + 1) / 2 * step
                    middle = min(high - edge, max(low + edge, sum(usual) / len(usual)))
                middle += shift * step
                first = round((middle - way * (count - 1) / 2 * step) / step) * step
                level = first + way * n * step
                yield arm, level if low < level < high else min(high, max(low, level))

    def update(self, delta: QPointF):
        if not self.changed:
            return
        ends, dots, self.pieces, self.new_dots = self._solve(delta)
        for item, state in zip(self.changed, self.old):
            if isinstance(item, DotItem):
                by = dots.get(item, QPointF(0, 0))
                item.set_geometry(
                    DotGeom(round(state.x + by.x(), 3), round(state.y + by.y(), 3), state.r)
                )
                continue
            line = QLineF(ends.get((item, 0), state.p1()), ends.get((item, 1), state.p2()))
            item.set_geometry(line)
            item.setVisible(line.length() > EPS)
        while len(self.previews) > len(self.pieces):
            self.scene.removeItem(self.previews.pop())
        while len(self.previews) < len(self.pieces):
            preview = LinePreview()
            preview.setOpacity(1.0)
            preview.setZValue(0)
            self.scene.addItem(preview)
            self.previews.append(preview)
        for preview, (line, style, _wire) in zip(self.previews, self.pieces):
            preview.set(line, style)
        self._show_dots()

    def _show_dots(self):
        for ghost in self.ghosts:
            self.scene.removeItem(ghost)
        self.ghosts = [DotItem(p, color) for p, color in self.new_dots]
        for ghost in self.ghosts:
            ghost.setFlag(DotItem.ItemIsSelectable, False)
            ghost.setAcceptedMouseButtons(Qt.NoButton)
            self.scene.addItem(ghost)

    def _clear(self):
        for ghost in self.ghosts:
            self.scene.removeItem(ghost)
        self.ghosts = []
        for preview in self.previews:
            self.scene.removeItem(preview)
        self.previews = []
        for item in self.changed:
            item.setVisible(True)

    def leave(self):
        """The wires go back to where they were."""
        self._clear()
        self.pieces, self.new_dots = [], []
        for item, state in zip(self.changed, self.old):
            item.set_geometry(state)

    # --- the end of the move ---
    def push(self, items, old, new, text: str):
        """One undo step for the moved `items` and the wires that followed."""
        self._clear()
        stack = self.scene.undo_stack
        after = [item.geometry() for item in self.changed]
        added = [WireItem(line.p1(), line.p2(), style) for line, style, _wire in self.pieces]
        added += [DotItem(p, color) for p, color in self.new_dots]
        gone = [i for i, state in zip(self.changed, after) if _is_wire(i) and state.length() <= EPS]
        lines = dict(zip(self.changed, after))
        self._join(lines, gone, added)
        follow = [
            (item, state, lines[item])
            for item, state in zip(self.changed, self.old)
            if lines[item] != state
        ]
        if not follow and not added and not gone:
            stack.push(TransformItemsCommand(items, old, new, text))
            return
        stack.beginMacro(text)
        stack.push(
            TransformItemsCommand(
                [*items, *(f[0] for f in follow)],
                [*old, *(f[1] for f in follow)],
                [*new, *(f[2] for f in follow)],
                text,
            )
        )
        if added:
            stack.push(AddItemsCommand(self.scene, added, text))
        if gone:
            stack.push(RemoveItemsCommand(self.scene, gone))
        stack.endMacro()

    def _join(self, lines: dict, gone: list, added: list):
        """Where a wire between two others is gone (a step moved back), the two become one."""
        for lost in list(gone):
            p = lines[lost].p1()
            here = [
                (w, line)
                for w in self.wires
                if w not in gone
                and (_same((line := lines.get(w, w.line())).p1(), p) or _same(line.p2(), p))
            ]
            others = [i for i in self.spots.at(p) if not _is_wire(i[0])]
            through = any(
                _inside(p, w.line()) and self.nets.of(w) is self.nets.of(lost) for w in self.wires
            )
            if len(here) != 2 or others or through:
                continue
            (one, a), (two, b) = here
            axis = _axis(a)
            if axis is None or _axis(b) != axis or one.style != two.style:
                continue
            start = a.p2() if _same(a.p1(), p) else a.p1()
            stop = b.p2() if _same(b.p1(), p) else b.p1()
            if (_get(start, axis) - _get(p, axis)) * (_get(stop, axis) - _get(p, axis)) >= 0:
                continue  # both on the same side
            if one not in lines:
                one, two = two, one
            if one not in lines:
                continue
            lines[one] = QLineF(start, stop)
            gone.append(two)
