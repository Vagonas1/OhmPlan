import math

from PySide6.QtCore import QLineF, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QUndoStack
from PySide6.QtWidgets import QGraphicsItem, QGraphicsScene

from ohmplan.gui.commands import RemoveItemsCommand
from ohmplan.gui.constants import (
    FINE_GRID,
    FINEST_GRID,
    GRID,
    PAGE,
    grid_step,
    shift_step,
)
from ohmplan.gui.constants import snap as snap_point
from ohmplan.gui.guides import Guides
from ohmplan.gui.items import DEFAULT_TEXT_SIZE, SymbolItem
from ohmplan.gui.naming import names_on
from ohmplan.gui.selection import SelectionManager
from ohmplan.gui.style import LineStyle
from ohmplan.gui.title_block import draw_title_block
from ohmplan.io.options import Options

MIN_FINE_SPACING_PX = 10  # the 1.25 mm dots are shown when they are at least this far apart
MIN_DOT_SPACING_PX = 8  # below this the grid is drawn sparser, so it stays fast and readable


def grid_points(rect, step: float) -> QPolygonF:
    x0 = math.ceil(rect.left() / step) * step
    y0 = math.ceil(rect.top() / step) * step
    points = []
    y = y0
    while y <= rect.bottom():
        x = x0
        while x <= rect.right():
            points.append(QPointF(x, y))
            x += step
        y += step
    return QPolygonF(points)


# The grid's pens, from the 5 mm grid to the finest: (color, width in pixels)
DOT_PENS = (("#8a9099", 2.5), ("#8f959c", 2.2), ("#a4aab1", 2))
LINE_PENS = (("#bcc3cb", 1), ("#d8dde2", 1), ("#e9ecef", 1))
STRONG_LINE_PENS = (("#8b949f", 1), ("#c3cad1", 1), ("#dce0e5", 1))


def _grid_pen(level: int, lines: bool, strength: str) -> QPen:
    pens = DOT_PENS if not lines else STRONG_LINE_PENS if strength == "strong" else LINE_PENS
    name, width = pens[level]
    color = QColor(name)
    if strength == "light":  # half way to the white paper
        color = QColor(*((c + 255) // 2 for c in color.getRgb()[:3]))
    elif strength == "strong" and not lines:
        color = color.darker(145)
    pen = QPen(color, width)
    pen.setCosmetic(True)  # width does not depend on zoom
    return pen


def _draw_dots(painter, rect, step: float):
    painter.drawPoints(grid_points(rect, step))


def _draw_lines(painter, rect, step: float):
    xs = range(math.ceil(rect.left() / step), math.floor(rect.right() / step) + 1)
    ys = range(math.ceil(rect.top() / step), math.floor(rect.bottom() / step) + 1)
    lines = [QLineF(x * step, rect.top(), x * step, rect.bottom()) for x in xs]
    lines += [QLineF(rect.left(), y * step, rect.right(), y * step) for y in ys]
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, False)  # sharp, all equally strong
    painter.drawLines(lines)
    painter.restore()


class CircuitScene(QGraphicsScene):
    """One page (paper) of the project."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._owned = set()
        # Room around the paper for panning: one paper on every side
        self.setSceneRect(PAGE.adjusted(-PAGE.width(), -PAGE.height(), PAGE.width(), PAGE.height()))
        self.setBackgroundBrush(QColor("#dfe3e8"))
        self.options = Options()  # the user's (set by the project)
        self.undo_stack = QUndoStack(self)
        self.selection = SelectionManager(self)
        self.guides = Guides(self)  # distances to the neighbours while placing and moving
        self.pen_style = LineStyle()  # look of new lines (Pen tool)
        self.text_size = DEFAULT_TEXT_SIZE  # size of new text (scene units)
        self.last_shape = None  # the last closed shape drawn (F fills it)
        self.printing = False  # while printing: white paper only, no grid, shadow or border
        # The title block shown on this page: a function returning (TitleBlock, cell texts),
        # or None (set by the project, which knows the page number and the project name)
        self.title_block = None
        # Every page of the project (set by the project), and the names used on them
        self.pages = lambda: [self]
        self.used_names = lambda: names_on(self.pages())
        self._border_pen = QPen(QColor("#5f6368"), 1)
        self._border_pen.setCosmetic(True)

    def addItem(self, item):
        # Keep a Python reference: otherwise Python may free an item that is only in the
        # scene (e.g. items of an opened project, which are not in any undo command).
        self._owned.add(item)
        super().addItem(item)
        self.guides.item_changed(item)

    def removeItem(self, item):
        self._owned.discard(item)
        super().removeItem(item)
        self.guides.item_changed(item)

    def has(self, item) -> bool:
        """Whether an element is on this page now."""
        return item in self._owned

    def symbols(self) -> list[SymbolItem]:
        """The placed symbols of the page, in no order (without the one next to the mouse)."""
        return [
            i
            for i in self._owned
            if isinstance(i, SymbolItem)
            and i.parentItem() is None
            and i.flags() & QGraphicsItem.ItemIsSelectable
        ]

    @staticmethod
    def snap(point: QPointF, step: float = GRID) -> QPointF:
        return snap_point(point, step)

    def zoom(self) -> float:
        views = self.views()
        return views[0].transform().m11() if views else 1.0

    def step(self, shift: bool = False) -> float:
        """Current snap step (depends on zoom)."""
        zoom = self.zoom()
        return shift_step(zoom) if shift else grid_step(zoom)

    def delete_selected(self):
        items = self.selectedItems()
        if items:
            self.undo_stack.push(RemoveItemsCommand(self, items))

    def drawForeground(self, painter, rect):
        if self.title_block is None or not rect.intersects(PAGE):
            return
        shown = self.title_block()
        if shown is not None:
            draw_title_block(painter, *shown)

    def drawBackground(self, painter, rect):
        if self.printing:
            painter.fillRect(rect.intersected(PAGE), QColor("#ffffff"))
            return
        super().drawBackground(painter, rect)

        # Paper: shadow, white surface, border
        painter.fillRect(PAGE.translated(6, 6), QColor(0, 0, 0, 40))
        painter.fillRect(PAGE, QColor("#ffffff"))
        painter.setPen(self._border_pen)
        painter.drawRect(PAGE)

        # Grid only on the visible part of the paper
        visible = rect.intersected(PAGE)
        if visible.isEmpty() or self.options.grid == "none":
            return
        lines = self.options.grid == "lines"
        draw = _draw_lines if lines else _draw_dots
        main, mid, fine = (
            _grid_pen(level, lines, self.options.grid_strength) for level in range(3)
        )
        zoom = painter.worldTransform().m11()
        step = grid_step(zoom)
        if FINE_GRID * zoom < MIN_FINE_SPACING_PX:
            # Zoomed out: only the 5 mm dots (the steps are finer), so it stays readable
            shown = GRID
            while shown * zoom < MIN_DOT_SPACING_PX:
                shown *= 2
            painter.setPen(main)
            draw(painter, visible, shown)
            return
        # Zoomed in: every level down to the snap step (finest first, main dots on top)
        for level, pen in (
            (FINEST_GRID, fine),
            (FINE_GRID, mid),
            (GRID, main),
        ):
            if level >= step:
                painter.setPen(pen)
                draw(painter, visible, level)
