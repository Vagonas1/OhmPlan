"""Handles around the selected elements.

One line:          a thin dashed frame along it and handles on its ends (change length),
                   click again = rotate.
Several elements:  a box with 4 corners (resize) and a handle in the middle of each side
                   (stretch to the left, right, top or bottom only), click again = rotate.
                   Each element also gets its own thin frame, so you see which are selected.
Clicking what is already selected switches between the two (SCALE <-> ROTATE).
"""

import math
from types import SimpleNamespace

from PySide6.QtCore import QObject, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainterPath, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsSimpleTextItem,
)

from ohmplan.gui.commands import TransformItemsCommand
from ohmplan.gui.constants import MM, on_paper, snap
from ohmplan.gui.items import (
    SELECTED_COLOR,
    TRANSFORMABLE,
    ArrowItem,
    DotItem,
    SymbolItem,
    WireItem,
)
from ohmplan.language import tr

SCALE, ROTATE = "scale", "rotate"
ROTATE_COLOR = QColor("#e37400")
# Handles are sized by the selection as it looks on screen (small object, small handles), so
# the box stays close to it and leaves its neighbours free. In screen pixels:
HANDLE_MIN, HANDLE_MAX = 6.0, 11.0
HANDLE_SHARE = 0.2  # of the selection's shorter side
HANDLE_GAP = 1.5  # between a handle and the elements, so handles never cover them
FRAME_GAP = 3.0  # between an element and its own dashed frame
CLICK_PX = 4  # a handle moved less than this was clicked, not dragged
MIN_SCALE = 0.1
DOT_RESIZE_STEP = 0.25  # scene units: dots alone are resized in fine steps
ANGLE_STEP = 15.0  # rotation snaps to 15°, with Shift to 1°


def _is_plain_line(item) -> bool:
    return isinstance(item, WireItem) and not isinstance(item, ArrowItem)


def _drawn_at(item, pos) -> bool:
    """Whether something is drawn at `pos` (or right next to it): for a symbol its lines or
    texts, not just the empty space in its rectangle."""
    if not isinstance(item, SymbolItem):
        return True  # the click area of the other elements already follows what is drawn
    if item.text_at(pos) is not None:
        return True
    return any(part.shape().contains(part.mapFromScene(pos)) for part in item.parts())


def _on_ink(item, pos) -> bool:
    """Whether `pos` is exactly on something drawn, not just near it."""
    if isinstance(item, SymbolItem):
        return item.text_at(pos) is not None or any(_on_ink(p, pos) for p in item.parts())
    area = item.area() if hasattr(item, "area") else item.shape()
    return area.contains(item.mapFromScene(pos))


def pick(scene, pos, transform, skip_selected=False):
    """The element meant by a click at `pos`, or None. Where several overlap: the upper layer
    (dots, lines, fills), then what is drawn there (exactly there before right next
    to it), then the nearest, then the smallest, then the one on top."""

    def rank(item):
        r = item.scene_bounds()
        dx = max(r.left() - pos.x(), pos.x() - r.right(), 0.0)
        dy = max(r.top() - pos.y(), pos.y() - r.bottom(), 0.0)
        near = 0.0 if isinstance(item, SymbolItem) and item.text_at(pos) is not None else dx + dy
        return (
            -item.zValue(),
            not _drawn_at(item, pos),
            not _on_ink(item, pos),
            round(near, 1),
            r.width() * r.height(),
        )

    found = [
        i
        for i in scene.items(pos, Qt.IntersectsItemShape, Qt.DescendingOrder, transform)
        if i.parentItem() is None  # parts of a symbol: the whole symbol is picked
        and isinstance(i, TRANSFORMABLE)
        and not (skip_selected and i.isSelected())
    ]
    return min(found, key=rank, default=None)  # (equal ones: the first, which is on top)


class Handle(QGraphicsPathItem):
    """Square handle = size, round orange handle = rotation. A click on it without dragging
    selects the element lying under it, if there is one."""

    def __init__(self, manager, kind, index, is_rotate, pos, cursor, size=HANDLE_MAX):
        super().__init__()
        self._pressed = None  # where on screen, until the mouse has really moved
        self.manager = manager
        self.kind = kind  # "end" (of a line), "corner" or "side" (middle of a box side)
        self.index = index
        self.is_rotate = is_rotate
        r = size / 2
        path = QPainterPath()
        if is_rotate:
            path.addEllipse(QPointF(0, 0), r, r)
        else:
            path.addRect(-r, -r, size, size)
        self.setPath(path)
        self.setPen(QPen(ROTATE_COLOR if is_rotate else SELECTED_COLOR, 1.5))
        self.setBrush(QColor("#ffffff"))
        self.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setCursor(cursor)
        self.setZValue(2000)
        self.setPos(pos)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pressed = event.screenPos()
            self.manager.begin_drag(self, event.scenePos())
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        if self._pressed is not None:
            if (event.screenPos() - self._pressed).manhattanLength() <= CLICK_PX:
                return
            self._pressed = None
        pos = on_paper(event.scenePos())  # resizing stops at the edge of the paper
        self.manager.drag(pos, bool(event.modifiers() & Qt.ShiftModifier))

    def mouseReleaseEvent(self, event):
        clicked, self._pressed = self._pressed is not None, None
        self.manager.end_drag()
        if clicked:
            add = bool(event.modifiers() & Qt.ControlModifier)
            self.manager.select_under(event.scenePos(), add)
        event.accept()


class Box(QGraphicsRectItem):
    """Dashed box around the selection. It does not take clicks."""

    def __init__(self):
        super().__init__()
        pen = QPen(SELECTED_COLOR, 1, Qt.DashLine)
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setZValue(1999)

    def shape(self):
        return QPainterPath()


class Frames(QGraphicsPathItem):
    """A thin dashed frame close around each selected element. It does not take clicks."""

    def __init__(self):
        super().__init__()
        pen = QPen(SELECTED_COLOR, 1, Qt.DashLine)
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setZValue(1999)

    def boundingRect(self):  # (Qt would take it from shape(), which is empty)
        return self.path().boundingRect().adjusted(-2, -2, 2, 2)

    def shape(self):
        return QPainterPath()


def frame_corners(item, gap: float) -> QPolygonF:
    """The frame of one element: along a line (also a slanted one), else a level box."""
    if _is_plain_line(item) and item.line().length() > 0:
        line, m = item.line(), item.style.width / 2 + gap
        along = (line.p2() - line.p1()) * (m / line.length())
        across = QPointF(-along.y(), along.x())
        a, b = line.p1() - along, line.p2() + along
        return QPolygonF([a + across, b + across, b - across, a - across])
    return QPolygonF(SelectionManager._corners(item.scene_bounds().adjusted(-gap, -gap, gap, gap)))


class Label(QGraphicsRectItem):
    """A small label next to the mouse while dragging (angle, percent, length)."""

    def __init__(self):
        super().__init__()
        self.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setPen(QPen(Qt.NoPen))
        self.setBrush(QColor(32, 33, 36, 220))
        self.setZValue(3000)
        self._text = QGraphicsSimpleTextItem(self)
        self._text.setBrush(QColor("#ffffff"))

    def show_text(self, text, scene_pos):
        self._text.setText(text)
        r = self._text.boundingRect()
        self.setRect(16, 16, r.width() + 12, r.height() + 4)
        self._text.setPos(22, 18)
        self.setPos(scene_pos)


class SelectionManager(QObject):
    def __init__(self, scene):
        super().__init__(scene)
        self.scene = scene
        self.mode = SCALE
        self._items: list = []
        self._overlay: list[QGraphicsItem] = []
        self._handles: list[Handle] = []
        self._box: Box | None = None
        self._frames: Frames | None = None
        self._label: Label | None = None
        self._drag = None
        self._size = HANDLE_MAX  # of the handles now, in screen pixels
        # Handles are redrawn a moment later (several changes become one redraw)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._rebuild)
        scene.selectionChanged.connect(self.queue_rebuild)
        scene.undo_stack.indexChanged.connect(self.queue_rebuild)

    # --- display ---
    def queue_rebuild(self, *_):
        self._timer.start()

    def rebuild_now(self):
        self._rebuild()

    def toggle_mode(self):
        self.mode = ROTATE if self.mode == SCALE else SCALE
        self._rebuild()

    def _clear_overlay(self):
        for item in self._overlay:
            if item.scene() is self.scene:
                self.scene.removeItem(item)
        self._overlay, self._handles, self._box, self._frames = [], [], None, None

    def _add(self, item):
        self.scene.addItem(item)
        self._overlay.append(item)
        return item

    @staticmethod
    def _corners(rect):
        return [rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft()]

    @staticmethod
    def _sides(rect):
        """Middles of the sides: top, right, bottom, left."""
        c = rect.center()
        return [
            QPointF(c.x(), rect.top()),
            QPointF(rect.right(), c.y()),
            QPointF(c.x(), rect.bottom()),
            QPointF(rect.left(), c.y()),
        ]

    def _handle_pos(self, rect, handle):
        points = self._sides(rect) if handle.kind == "side" else self._corners(rect)
        return points[handle.index]

    def _view_transform(self):
        views = self.scene.views()
        return views[0].transform() if views else QTransform()

    def _zoom(self) -> float:
        return max(self._view_transform().m11(), 1e-6)

    def _fit_handles(self):
        """Handle size for the selection as it is on screen now."""
        r = self._tight()
        # the shorter side; a flat selection (only level lines) has just its length
        side = min((s for s in (r.width(), r.height()) if s > 1e-6), default=0.0)
        self._size = min(HANDLE_MAX, max(HANDLE_MIN, side * self._zoom() * HANDLE_SHARE))

    def _pad(self) -> float:
        """Gap between the box and the elements: just enough that the handles (a fixed size
        on screen) do not cover them, so a click on a selected line grabs the line."""
        return (self._size / 2 + HANDLE_GAP) / self._zoom()

    def select_under(self, pos, add=False):
        """A handle was clicked, not dragged: selects the element lying under it, if any
        (`add`: together with what is selected)."""
        item = pick(self.scene, pos, self._view_transform(), skip_selected=True)
        if item is None:
            return
        if not add:
            self.scene.clearSelection()
        item.setSelected(True)

    def _tight(self):
        """The exact bounds of the selected elements (no gap)."""
        rect = None
        for item in self._items:
            r = item.scene_bounds()
            rect = r if rect is None else rect.united(r)
        return rect

    def _bounds(self):
        pad = self._pad()
        return self._tight().adjusted(-pad, -pad, pad, pad)

    def _rebuild(self):
        if self._drag is not None:
            return
        self._clear_overlay()
        items = [i for i in self.scene.selectedItems() if isinstance(i, TRANSFORMABLE)]
        if set(items) != set(self._items):
            self.mode = SCALE
        self._items = items
        if not items:
            return
        rotate = self.mode == ROTATE
        self._fit_handles()
        size = self._size
        # one line: handles on its ends (an arrow gets a box instead: it resizes with its head)
        single_wire = len(items) == 1 and _is_plain_line(items[0])
        if single_wire or len(items) > 1:
            self._frames = self._add(Frames())
            self._refresh_frames()
        if single_wire:
            line = items[0].line()
            cursor = Qt.PointingHandCursor if rotate else Qt.SizeAllCursor
            for i, p in enumerate((line.p1(), line.p2())):
                self._handles.append(self._add(Handle(self, "end", i, rotate, p, cursor, size)))
        else:
            rect = self._bounds()
            self._box = self._add(Box())
            self._box.setRect(rect)
            cursors = [Qt.SizeFDiagCursor, Qt.SizeBDiagCursor] * 2
            for i, p in enumerate(self._corners(rect)):
                cursor = Qt.PointingHandCursor if rotate else cursors[i]
                self._handles.append(self._add(Handle(self, "corner", i, rotate, p, cursor, size)))
            if not rotate:  # stretch in one direction only
                cursors = [Qt.SizeVerCursor, Qt.SizeHorCursor] * 2
                for i, p in enumerate(self._sides(rect)):
                    handle = Handle(self, "side", i, False, p, cursors[i], size)
                    self._handles.append(self._add(handle))

    def _refresh_frames(self):
        if self._frames is None:
            return
        path, gap = QPainterPath(), FRAME_GAP / self._zoom()
        for item in self._items:
            path.addPolygon(frame_corners(item, gap))
            path.closeSubpath()
        self._frames.setPath(path)

    def _refresh_geometry(self):
        self._refresh_frames()
        if self._box is not None:
            rect = self._bounds()
            self._box.setRect(rect)
            for h in self._handles:
                h.setPos(self._handle_pos(rect, h))
        elif len(self._items) == 1 and _is_plain_line(self._items[0]):
            line = self._items[0].line()
            for h in self._handles:
                h.setPos(line.p1() if h.index == 0 else line.p2())

    # --- dragging handles ---
    @staticmethod
    def _angle(p, center):
        return math.degrees(math.atan2(-(p.y() - center.y()), p.x() - center.x()))

    def dragging(self) -> str | None:
        """What a handle is doing now: "end", "side", "scale", "rotate" or None."""
        return None if self._drag is None else self._drag.kind

    def begin_drag(self, handle, pos):
        if not self._items:
            return
        states = [w.geometry() for w in self._items]
        bounds = self._bounds()
        d = SimpleNamespace(handle=handle, states=states, single=len(states) == 1)
        # Only connection dots: they grow and shrink around their middle (so they stay on
        # their junction), smoothly, not in grid steps (a dot is much smaller than the grid).
        d.dots_only = all(isinstance(i, DotItem) for i in self._items)
        if self.mode == ROTATE:
            d.kind = "rotate"
            d.center = bounds.center()
            d.start_angle = self._angle(pos, d.center)
            d.base_angle = self._items[0].abs_angle(states[0]) if d.single else 0.0
            d.angle_mod = self._items[0].ANGLE_MOD
        elif handle.kind == "end":
            d.kind = "end"
            s = states[0]  # (end handles exist only for a single line)
            d.axis_aligned = s.dx() == 0 or s.dy() == 0
            d.other = s.p2() if handle.index == 0 else s.p1()
        elif handle.kind == "side":
            # Measured on the elements themselves (not the box around them): the opposite
            # side really stays, and the dragged side of the elements lands on the grid.
            d.kind = "side"
            d.start = pos
            sides = self._sides(self._tight())
            d.edge = sides[handle.index]
            d.anchor = sides[(handle.index + 2) % 4]  # the opposite side stays in place
            if d.dots_only:
                d.anchor = self._tight().center()
            d.vertical = handle.index in (0, 2)  # top/bottom: changes the height
        else:
            d.kind = "scale"
            d.start = pos
            corners = self._corners(self._tight())
            d.corner = corners[handle.index]
            d.anchor = corners[(handle.index + 2) % 4]
            if d.dots_only:
                d.anchor = self._tight().center()
        self._drag = d
        self._label = Label()
        self.scene.addItem(self._label)

    def drag(self, pos, shift):
        d = self._drag
        if d is None:
            return
        text = {
            "end": self._drag_end,
            "scale": self._drag_scale,
            "side": self._drag_side,
            "rotate": self._drag_rotate,
        }[d.kind](d, pos, shift)
        if text:
            self._label.show_text(text, pos)

    def _apply(self, d, transform):
        for item, state in zip(self._items, d.states):
            item.set_geometry(item.mapped_geometry(state, transform))
        self._refresh_frames()  # (they also follow a rotation, unlike the box)

    def _drag_end(self, d, pos, shift):
        # Without Shift: grid, a horizontal/vertical line stays so. With Shift: free.
        other = d.other
        step = self.scene.step(shift)
        if shift:
            p = snap(pos, step)
        else:
            p = snap(pos, step)
            p, _joined = self.scene.guides.join(pos, p, p)
            if d.axis_aligned:
                if abs(p.x() - other.x()) >= abs(p.y() - other.y()):
                    p = QPointF(p.x(), other.y())
                else:
                    p = QPointF(other.x(), p.y())
        if p == other:  # a line must not become a point
            return None
        self._items[0].set_endpoint(d.handle.index, p)
        self._refresh_geometry()
        return f"{self._items[0].line().length() / MM:.1f} mm"

    def _resize_step(self, d, shift) -> float:
        return DOT_RESIZE_STEP if d.dots_only else self.scene.step(shift)

    def _drag_scale(self, d, pos, shift):
        # the dragged corner of the elements follows the mouse, on the grid
        c = snap(d.corner + (pos - d.start), self._resize_step(d, shift))
        a, k = d.anchor, d.corner
        dx, dy = k.x() - a.x(), k.y() - a.y()
        if dx == 0 and dy == 0:
            return None
        if shift:  # any proportions (a flat selection keeps its flat direction)
            sx = max(MIN_SCALE, (c.x() - a.x()) / dx) if dx else 1.0
            sy = max(MIN_SCALE, (c.y() - a.y()) / dy) if dy else 1.0
        else:  # same proportions
            s = ((c.x() - a.x()) * dx + (c.y() - a.y()) * dy) / (dx * dx + dy * dy)
            sx = sy = max(MIN_SCALE, s)
        t = QTransform()
        t.translate(a.x(), a.y())
        t.scale(sx, sy)
        t.translate(-a.x(), -a.y())
        self._apply(d, t)
        self._refresh_geometry()
        if shift:
            return f"{sx * 100:.0f} % × {sy * 100:.0f} %"
        return f"{sx * 100:.0f} %"

    def _drag_side(self, d, pos, shift):
        """A side handle: only the width (left/right) or only the height (top/bottom)
        changes; the opposite side stays where it is."""
        c = snap(d.edge + (pos - d.start), self._resize_step(d, shift))
        a, e = d.anchor, d.edge
        size = (e.y() - a.y()) if d.vertical else (e.x() - a.x())
        if abs(size) < 1e-9:  # e.g. only horizontal lines: they have no height to stretch
            return None
        t = QTransform()
        t.translate(a.x(), a.y())
        if d.vertical:
            s = max(MIN_SCALE, (c.y() - a.y()) / size)
            t.scale(1.0, s)
        else:
            s = max(MIN_SCALE, (c.x() - a.x()) / size)
            t.scale(s, 1.0)
        t.translate(-a.x(), -a.y())
        self._apply(d, t)
        self._refresh_geometry()
        return f"{tr('height') if d.vertical else tr('width')} {s * 100:.0f} %"

    def _drag_rotate(self, d, pos, shift):
        raw = self._angle(pos, d.center) - d.start_angle
        raw = (raw + 180) % 360 - 180
        step = 1.0 if shift else ANGLE_STEP
        if d.single:  # one element: its absolute angle snaps to the step
            delta = round((d.base_angle + raw) / step) * step - d.base_angle
        else:
            delta = round(raw / step) * step
        c = d.center
        t = QTransform()
        t.translate(c.x(), c.y())
        t.rotate(-delta)  # Qt rotates clockwise, we measure counterclockwise
        t.translate(-c.x(), -c.y())
        self._apply(d, t)
        if d.single:
            return f"{(d.base_angle + delta) % d.angle_mod:.0f}°"
        return f"{delta:+.0f}°"

    def end_drag(self):
        d = self._drag
        if d is None:
            return
        self._drag = None
        if self._label is not None:
            self.scene.removeItem(self._label)
            self._label = None
        new_lines = [w.geometry() for w in self._items]
        if new_lines != d.states:
            text = {
                "end": tr("Change length"),
                "scale": tr("Resize"),
                "side": tr("Resize"),
                "rotate": tr("Rotate"),
            }
            self.scene.undo_stack.push(
                TransformItemsCommand(self._items, d.states, new_lines, text[d.kind])
            )
        self.queue_rebuild()
