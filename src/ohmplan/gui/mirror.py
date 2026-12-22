"""Mirroring the selection: left-right (horizontally) or top-bottom (vertically).

The mirror line goes through the middle of the selection, on a half grid step, so elements
that were on the grid stay on it. A single symbol or text is mirrored in place: around its
insertion point. Text moves to its mirrored place but is never drawn backwards.
"""

from PySide6.QtCore import QPointF
from PySide6.QtGui import QTransform

from ohmplan.gui.commands import TransformItemsCommand
from ohmplan.gui.constants import GRID, snap
from ohmplan.gui.items import TRANSFORMABLE, SymbolItem, TextItem
from ohmplan.gui.serialize import bounds
from ohmplan.language import tr


def flip(center: QPointF, horizontal: bool) -> QTransform:
    """The transform that mirrors around a vertical line through `center` (horizontal
    flip: left and right swap) or a horizontal line (vertical flip)."""
    t = QTransform()
    t.translate(center.x(), center.y())
    t.scale(-1, 1) if horizontal else t.scale(1, -1)
    t.translate(-center.x(), -center.y())
    return t


def mirror_center(items) -> QPointF:
    if len(items) == 1 and isinstance(items[0], (SymbolItem, TextItem)):
        return items[0].pos()
    return snap(bounds(items).center(), GRID / 2)


def mirror_items(scene, items, horizontal: bool) -> bool:
    """Mirrors the elements (one undo step). Returns False if there was nothing to do."""
    items = [i for i in items if isinstance(i, TRANSFORMABLE)]
    if not items:
        return False
    t = flip(mirror_center(items), horizontal)
    old = [i.geometry() for i in items]
    new = [i.mapped_geometry(g, t) for i, g in zip(items, old)]
    text = tr("Mirror horizontally") if horizontal else tr("Mirror vertically")
    scene.undo_stack.push(TransformItemsCommand(items, old, new, text))
    return True


def mirrored_turn(angle: float, mirror: bool, horizontal: bool) -> tuple[float, bool]:
    """The (angle, mirror) of something drawn "flipped if `mirror`, then turned by `angle`"
    after it is mirrored once more (used while placing a symbol or pasting)."""
    return ((-angle if horizontal else 180 - angle) % 360, not mirror)
