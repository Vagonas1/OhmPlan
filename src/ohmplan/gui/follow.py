"""Wires that follow a symbol being moved.

A wire that ends at an end of a moved symbol stays connected. Level and upright wires stay so:

- the wire just gets longer or shorter when the symbol moves along it;
- moved sideways, it is shifted as a whole if its other end allows it: that end is free, is a
  corner (the wire around the corner gets longer or shorter), or lies on a wire it can slide
  along (with its connection dot);
- else its other end stays and the wire gets a step in the middle. The steps of several wires
  beside each other (three poles) lie so that they never cross.
"""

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
    rail: WireItem | None = None  # slide: the wire it slides along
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
        self.pieces: list = []  # new lines: (line, style)
        if scene.options.follow and any(isinstance(i, SymbolItem) for i in moved):
            self._plan(moved)
        self.old = [item.geometry() for item in self.changed]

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
        dots = dict.fromkeys(self.dots + [d for a in self.arms for d in a.dots])
        self.changed = [*wires, *dots]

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
        """(new points of the wires' ends, movements of dots, new lines)."""
        ends, dots, pieces = {}, dict.fromkeys(self.dots, delta), []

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
            shift = _point(arm.axis, 0.0, across)
            rail = None
            if arm.far == "slide":
                rail = arm.rail.line() if (arm.rail, 0) not in old else self._now(arm, ends, old)
                if _axis(rail) == 1 - arm.axis:  # it may have moved along with the symbol
                    at = _get(old[arm.wire, 1 - arm.end], arm.axis)
                    shift += _point(arm.axis, _get(rail.p1(), arm.axis) - at, 0.0)
            if abs(shift.x()) + abs(shift.y()) < EPS:
                continue
            far = old[arm.wire, 1 - arm.end] + shift
            if arm.far == "corner":
                other, k = arm.around
                start = ends.get((other, 1 - k), old[other, 1 - k])
                line = QLineF(start, far)
                if all(_inside(p, line) or _same(p, far) for p in arm.held):
                    put(other, k, far)
                else:  # a branch on the other wire would be left behind
                    steps.append(arm)
                    continue
            elif arm.far == "slide" and not _inside(far, rail) or arm.far == "fixed":
                steps.append(arm)
                continue
            put(arm.wire, 1 - arm.end, far)
            dots.update(dict.fromkeys(arm.dots, shift))
        for arm, level in self._levels(steps, old, ends, delta):
            a, b = old[arm.wire, 1 - arm.end], ends[arm.wire, arm.end]
            axis = arm.axis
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
            pieces += [(QLineF(p, q), arm.wire.style) for p, q in pairwise(path[1:])]
        return ends, dots, pieces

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
    def _levels(arms, old, ends, delta):
        """Where each wire gets its step: (arm, position along the wire)."""
        groups: dict = {}
        for arm in arms:
            f, b = _get(arm.stay, arm.axis), _get(ends[arm.wire, arm.end], arm.axis)
            before = _get(old[arm.wire, arm.end], arm.axis)
            if (b - f) * (before - f) < 0 and not _same(arm.stay, old[arm.wire, 1 - arm.end]):
                yield arm, f  # moved past the branch: it steps right at the branch
                continue
            groups.setdefault((arm.axis, b >= f), []).append((arm, f, b))
        for (axis, forward), group in groups.items():
            across = _get(delta, 1 - axis)
            side = 1 if across > 0 else -1
            # the first in the direction of the movement steps first, so none cross
            group.sort(key=lambda g: -side * _get(g[0].stay, 1 - axis))
            at = [_get(g[0].stay, 1 - axis) for g in group]
            apart = min((abs(p - q) for p, q in pairwise(at)), default=float("inf"))
            count = 1 if apart > abs(across) + EPS else len(group)
            lo = max(min(f, b) for _arm, f, b in group)
            hi = min(max(f, b) for _arm, f, b in group)
            for n, (arm, f, b) in enumerate(group):
                low, high = (lo, hi) if hi - lo > EPS else (min(f, b), max(f, b))
                n, way = (n if count > 1 else 0), (1 if forward else -1)
                room, middle = high - low, (low + high) / 2
                step = next((s for s in STEPS if s * (count + 1) <= room), None)
                if step is None:
                    yield arm, middle + way * (n - (count - 1) / 2) * room / (count + 1)
                else:
                    first = round((middle - way * (count - 1) / 2 * step) / step) * step
                    yield arm, first + way * n * step

    def update(self, delta: QPointF):
        if not self.changed:
            return
        ends, dots, self.pieces = self._solve(delta)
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
        for preview, (line, style) in zip(self.previews, self.pieces):
            preview.set(line, style)

    def _clear(self):
        for preview in self.previews:
            self.scene.removeItem(preview)
        self.previews = []
        for item in self.changed:
            item.setVisible(True)

    def leave(self):
        """The wires go back to where they were."""
        self._clear()
        self.pieces = []
        for item, state in zip(self.changed, self.old):
            item.set_geometry(state)

    # --- the end of the move ---
    def push(self, items, old, new, text: str):
        """One undo step for the moved `items` and the wires that followed."""
        self._clear()
        stack = self.scene.undo_stack
        after = [item.geometry() for item in self.changed]
        added = [WireItem(line.p1(), line.p2(), style) for line, style in self.pieces]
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
            if len(here) != 2 or others or any(_inside(p, w.line()) for w in self.wires):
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
