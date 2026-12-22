import math

from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPen, QPolygonF, QUndoStack
from PySide6.QtWidgets import QGraphicsScene

from ohmplan.gui.commands import RemoveItemsCommand
from ohmplan.gui.constants import FINE_GRID, FINEST_GRID, GRID, PAGE, grid_step, shift_step
from ohmplan.gui.constants import snap as snap_point
from ohmplan.gui.guides import Guides
from ohmplan.gui.items import DEFAULT_TEXT_SIZE
from ohmplan.gui.selection import SelectionManager
from ohmplan.gui.style import LineStyle
from ohmplan.gui.title_block import draw_title_block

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


class CircuitScene(QGraphicsScene):
    """One page (paper) of the project."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._owned = set()
        # Room around the paper for panning: one paper on every side
        self.setSceneRect(PAGE.adjusted(-PAGE.width(), -PAGE.height(), PAGE.width(), PAGE.height()))
        self.setBackgroundBrush(QColor("#dfe3e8"))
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
        self._dot_pen = QPen(QColor("#8a9099"), 2.5)
        self._dot_pen.setCosmetic(True)  # width does not depend on zoom
        self._mid_pen = QPen(QColor("#8f959c"), 2.2)
        self._mid_pen.setCosmetic(True)
        self._fine_pen = QPen(QColor("#a4aab1"), 2)
        self._fine_pen.setCosmetic(True)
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
        if visible.isEmpty():
            return
        zoom = painter.worldTransform().m11()
        step = grid_step(zoom)
        if step == GRID:
            # Zoomed out: dots are drawn sparser so it stays fast and readable
            shown = GRID
            while shown * zoom < MIN_DOT_SPACING_PX:
                shown *= 2
            painter.setPen(self._dot_pen)
            painter.drawPoints(grid_points(visible, shown))
            return
        # Zoomed in: every level down to the snap step (finest first, main dots on top)
        for level, pen in (
            (FINEST_GRID, self._fine_pen),
            (FINE_GRID, self._mid_pen),
            (GRID, self._dot_pen),
        ):
            if level >= step:
                painter.setPen(pen)
                painter.drawPoints(grid_points(visible, level))
