"""Merging lines: a new line that lies on the same straight line as an existing one, overlaps
it or touches it end to end, and has the same look (color, width, type) becomes one line with
it. So drawing over a line, or continuing it, does not pile up extra objects."""

import math

from PySide6.QtCore import QLineF, QPointF

from ohmplan.gui.commands import AddItemsCommand, RemoveItemsCommand
from ohmplan.gui.items import WireItem
from ohmplan.language import tr

EPS = 0.01


def _mergeable(a: QLineF, b: QLineF) -> QLineF | None:
    """One line covering both, if they are on the same straight line and overlap or touch."""
    dx, dy = a.dx(), a.dy()
    length = math.hypot(dx, dy)
    if length < EPS:
        return None
    ux, uy = dx / length, dy / length

    def along(p: QPointF) -> float:
        return (p.x() - a.x1()) * ux + (p.y() - a.y1()) * uy

    def off(p: QPointF) -> float:
        return abs((p.x() - a.x1()) * uy - (p.y() - a.y1()) * ux)

    if off(b.p1()) > EPS or off(b.p2()) > EPS:
        return None
    t1, t2 = sorted((along(b.p1()), along(b.p2())))
    if t1 > length + EPS or t2 < -EPS:
        return None  # on the same line, but with a gap between them
    lo, hi = min(0.0, t1), max(length, t2)

    def at(t: float) -> QPointF:
        return QPointF(round(a.x1() + ux * t, 3), round(a.y1() + uy * t, 3))

    return QLineF(at(lo), at(hi))


def plain_lines(scene) -> list[WireItem]:
    """Lines drawn directly on the page (not parts of symbols, not other line-like shapes)."""
    return [i for i in scene.items() if type(i) is WireItem and i.parentItem() is None]


def merge_plan(scene, new: list[WireItem]):
    """(existing lines to remove, lines to add) so that `new` is merged with the page's lines
    and with each other. Lines that merge with nothing are added unchanged."""
    existing = plain_lines(scene)
    removed: list[WireItem] = []
    result: list[WireItem] = []
    for wire in new:
        line, style = wire.line(), wire.style
        changed = True
        while changed:
            changed = False
            for other in existing + result:
                if other.style != style or other in removed:
                    continue
                joined = _mergeable(line, other.line())
                if joined is None:
                    continue
                line = joined
                if other in result:
                    result.remove(other)
                else:
                    removed.append(other)
                changed = True
                break
        if line == wire.line():
            result.append(wire)
        else:
            result.append(WireItem(line.p1(), line.p2(), style))
    return removed, result


def add_lines(scene, wires: list[WireItem], text=tr("Add line")) -> list[WireItem]:
    """Adds lines with one undo step, merging them with matching lines. Returns what was added."""
    removed, result = merge_plan(scene, wires)
    stack = scene.undo_stack
    if not removed:
        stack.push(AddItemsCommand(scene, result, text))
        return result
    stack.beginMacro(text)
    stack.push(RemoveItemsCommand(scene, removed))
    stack.push(AddItemsCommand(scene, result, text))
    stack.endMacro()
    return result
