"""Tools. Every tool gets the mouse/keyboard events from the view.

Methods return True if they handled the event; False leaves it to Qt
(e.g. selecting and moving in the Select tool).
"""

import itertools
import math
from types import SimpleNamespace

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen, QTransform
from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsItem, QGraphicsView

from ohmplan.gui.clipboard import arranged, paste_at
from ohmplan.gui.commands import (
    AddItemsCommand,
    FillShapesCommand,
    SymbolTextsCommand,
    TextColorCommand,
)
from ohmplan.gui.connect import JOIN_COLOR, free_ends
from ohmplan.gui.constants import into_paper, room_on_paper, snap
from ohmplan.gui.fill import FillError, region_at, shape_at
from ohmplan.gui.follow import Follower
from ohmplan.gui.guides import marks_of
from ohmplan.gui.hints import CLICK, CTRL, DELETE, DRAG, RIGHT, SHIFT, SPACE, WHEEL, hint
from ohmplan.gui.items import (
    TRANSFORMABLE,
    ArcGeom,
    ArcItem,
    ArrowItem,
    CircleItem,
    CirclePreview,
    CrossItem,
    CurveItem,
    CurvePreview,
    DiamondItem,
    DotGeom,
    DotItem,
    EllipseItem,
    EllipsePreview,
    FillItem,
    HalfEllipseItem,
    HexagonItem,
    LinePreview,
    RectItem,
    RectPreview,
    SemicircleItem,
    SemicirclePreview,
    SymbolGeom,
    SymbolItem,
    TextItem,
    TriangleItem,
    WireItem,
    arc_path,
    circle_box,
    rect_corners,
    s_curve,
    semicircle_ends,
)
from ohmplan.gui.merge import add_lines
from ohmplan.gui.mirror import mirrored_turn
from ohmplan.gui.naming import new_name, new_symbol
from ohmplan.gui.selection import ROTATE, Handle, pick
from ohmplan.gui.style import DOTTED, LineStyle
from ohmplan.gui.title_block import box_rect
from ohmplan.language import tr


class Tool:
    name = ""
    shortcut = ""
    toolbar = True  # False: the tool has no toolbar button (e.g. symbols are picked in the panel)
    cursor = Qt.ArrowCursor
    drag_mode = QGraphicsView.NoDrag
    on_paper = True  # the mouse point is kept on the paper: nothing is drawn outside it

    def activate(self, view):
        pass

    def deactivate(self, view):
        pass

    def hints(self, view) -> list:
        """What is possible right now, the most important first (see hints.py)."""
        return []

    def mouse_press(self, view, pos, event):
        return False

    def mouse_move(self, view, pos, event):
        return False

    def mouse_release(self, view, pos, event):
        return False

    def mouse_double_click(self, view, pos, event):
        return False

    def key_press(self, view, event):
        return False

    def key_release(self, view, event):
        return False


def _bounds(items) -> QRectF:
    """What the elements cover on the paper (scene coordinates)."""
    rect = QRectF()
    for item in items:
        if hasattr(item, "scene_bounds"):
            rect = rect.united(item.scene_bounds())
        else:
            rect = rect.united(item.sceneBoundingRect())
    return rect


class SelectTool(Tool):
    """Click or drag a box to select. Dragging a selected element moves it (snaps to the grid).
    Clicking what is already selected switches between resizing and rotating
    (SelectionManager draws the handles). Wires at the ends of a moved symbol follow it
    (see follow.py), unless Ctrl is held. Double-click on text edits it."""

    name = tr("Select")
    shortcut = "V"
    cursor = Qt.ArrowCursor
    drag_mode = QGraphicsView.RubberBandDrag
    on_paper = False  # the real point; moved elements are kept on the paper instead

    def __init__(self):
        self._press = None  # state between mouse press and release

    def deactivate(self, view):
        view.scene().guides.hide()
        view.scene().guides.following = frozenset()
        if self._press is not None and getattr(self._press, "follower", None) is not None:
            self._press.follower.leave()

    def hints(self, view):
        scene, st = view.scene(), self._press
        if st is not None and st.moved:
            if hasattr(st, "symbol"):
                return [hint(tr("off the grid"), SHIFT)]
            found = [hint(tr("disconnect from the wires"), CTRL)] if st.follower.changed else []
            return [*found, hint(tr("finer steps, no snapping"), SHIFT)]
        doing = scene.selection.dragging()
        if doing is not None:
            what = {
                "scale": tr("any width and height"),
                "side": tr("finer steps"),
                "end": tr("any angle"),
                "rotate": tr("steps of 1°"),
            }
            return [hint(what[doing], SHIFT)]
        chosen = scene.selectedItems()
        if not chosen:
            return [
                hint(tr("select"), CLICK),
                hint(tr("select several"), DRAG),
                hint(tr("pen"), "W"),
                hint(tr("symbols"), "S"),
                hint(tr("zoom"), WHEEL),
                hint(tr("move the page"), SPACE, DRAG),
            ]
        found = [hint(tr("move"), DRAG)]
        if scene.options.follow and any(isinstance(i, SymbolItem) for i in chosen):
            found.append(hint(tr("move without the wires"), CTRL, DRAG))
        if scene.selection.mode == ROTATE:
            found.append(hint(tr("again: change the size"), CLICK))
        else:
            found.append(hint(tr("again: turn"), CLICK))
        return [*found, hint(tr("mirror"), "M"), hint(tr("delete"), DELETE)]

    @staticmethod
    def _hit(view, pos):
        """A handle, or the element meant by a click there (see selection.pick)."""
        scene = view.scene()
        for item in scene.items(pos, Qt.IntersectsItemShape, Qt.DescendingOrder, view.transform()):
            if isinstance(item, Handle):
                return item
        return pick(scene, pos, view.transform())

    def mouse_press(self, view, pos, event):
        if event.button() != Qt.LeftButton:
            return False
        scene = view.scene()
        if event.modifiers() & Qt.ControlModifier:
            # Ctrl+click adds to or takes from the selection, Ctrl+drag moves without the wires
            hit = self._hit(view, pos)
            if not isinstance(hit, TRANSFORMABLE):
                return False
            self._press = SimpleNamespace(
                screen=event.position().toPoint(), pos=pos, toggle=hit, moved=False
            )
            return True
        # a selected symbol's name or value wins over a handle lying on it
        hit = next(
            (
                i
                for i in scene.selectedItems()
                if isinstance(i, SymbolItem) and i.text_at(pos) is not None
            ),
            None,
        ) or self._hit(view, pos)
        if not isinstance(hit, TRANSFORMABLE):
            return False  # empty spot (rubber band) or a handle: left to Qt
        key = hit.text_at(pos) if isinstance(hit, SymbolItem) else None
        if key is not None:  # on a symbol's name or value: that text is dragged on its own
            if not hit.isSelected() or len(scene.selectedItems()) > 1:
                scene.clearSelection()
                hit.setSelected(True)
            self._press = SimpleNamespace(
                screen=event.position().toPoint(),
                pos=pos,
                symbol=hit,
                key=key,
                anchor=hit.text_anchor(key),
                old=hit.texts(),
                moved=False,
            )
            return True
        was_selected = hit.isSelected()
        if not was_selected:
            scene.clearSelection()
            hit.setSelected(True)
        scene.selection.rebuild_now()
        self._press = SimpleNamespace(
            screen=event.position().toPoint(),
            pos=pos,
            was_selected=was_selected,
            toggle=None,
            moved=False,
        )
        return True

    @staticmethod
    def _start_move(scene, st):
        """The mouse really moved: what is selected is moved from now on."""
        if st.toggle is not None and not st.toggle.isSelected():
            scene.clearSelection()
            st.toggle.setSelected(True)
        st.items = [i for i in scene.selectedItems() if isinstance(i, TRANSFORMABLE)]
        st.states = [i.geometry() for i in st.items]
        st.bounds = _bounds(st.items)
        st.marks, st.ends = marks_of(st.items), free_ends(st.items)
        st.follower = Follower(scene, st.items)

    def mouse_move(self, view, pos, event):
        st = self._press
        if st is None:
            return False
        st.last = pos, event.position()
        if not st.moved:
            if (event.position().toPoint() - st.screen).manhattanLength() <= 4:
                return True
            if not hasattr(st, "symbol"):
                self._start_move(view.scene(), st)
            st.moved = True
        scene = view.scene()
        if hasattr(st, "symbol"):  # dragging a symbol's text: on the fine grid, Shift: free
            delta = pos - st.pos
            if not event.modifiers() & Qt.ShiftModifier:
                delta = snap(delta, scene.step(True))
            spot = st.symbol.text_offset(st.anchor + delta)
            st.symbol.set_texts(st.old.moved(st.key, spot))
            return True
        shift = bool(event.modifiers() & Qt.ShiftModifier)
        step = scene.step(shift)
        follow = not event.modifiers() & Qt.ControlModifier
        scene.guides.following = frozenset(st.follower.changed if follow else ())
        delta = snap(pos - st.pos, step)
        if not shift:
            delta = scene.guides.fit(st.marks, pos - st.pos, delta, st.ends)
        delta += into_paper(st.bounds.translated(delta), step)  # never off the paper
        t = QTransform.fromTranslate(delta.x(), delta.y())
        for item, state in zip(st.items, st.states):
            item.set_geometry(item.mapped_geometry(state, t))
        if follow:
            st.follower.update(delta)
        else:
            st.follower.leave()
        scene.selection.rebuild_now()
        if shift:
            scene.guides.hide()
        else:
            scene.guides.show(st.marks, delta, st.ends)
        return True

    def mouse_release(self, view, pos, event):
        st, self._press = self._press, None
        if st is None:
            return False
        scene = view.scene()
        scene.guides.hide()
        scene.guides.following = frozenset()
        if hasattr(st, "symbol"):
            if st.moved and st.symbol.texts() != st.old:
                new = st.symbol.texts()
                scene.undo_stack.push(SymbolTextsCommand(st.symbol, st.old, new, tr("Move text")))
            return True
        if st.moved:
            new = [i.geometry() for i in st.items]
            if new != st.states:
                st.follower.push(st.items, st.states, new, tr("Move"))
            else:
                st.follower.leave()
        elif st.toggle is not None:
            st.toggle.setSelected(not st.toggle.isSelected())
        elif st.was_selected:
            scene.selection.toggle_mode()  # a plain click on what is already selected
        return True

    def mouse_double_click(self, view, pos, event):
        hit = self._hit(view, pos)
        if isinstance(hit, TextItem) and event.button() == Qt.LeftButton:
            self._press = None
            view.edit_text(item=hit)
            return True
        scene = view.scene()
        shown = scene.title_block() if scene.title_block is not None else None
        if hit is None and shown is not None and box_rect(shown[0]).contains(pos):
            self._press = None
            view.title_block_clicked.emit()
            return True
        # Qt reports a quick second click as a double-click: treat it as a normal click
        return self.mouse_press(view, pos, event)

    def key_press(self, view, event):
        if event.key() == Qt.Key_Escape:
            view.scene().clearSelection()
            return True
        self._modifier(view, event, True)
        return False

    def key_release(self, view, event):
        self._modifier(view, event, False)
        return False

    def _modifier(self, view, event, down: bool):
        """Shift or Ctrl while something is moved: it takes effect at once, not only when the
        mouse moves on."""
        key = {Qt.Key_Shift: Qt.ShiftModifier, Qt.Key_Control: Qt.ControlModifier}.get(event.key())
        st = self._press
        if key is None or event.isAutoRepeat() or st is None or not st.moved:
            return
        held = event.modifiers() | key if down else event.modifiers() & ~key
        pos, screen = st.last
        self.mouse_move(view, pos, SimpleNamespace(position=lambda: screen, modifiers=lambda: held))


class TextTool(Tool):
    """Text: click an empty spot and type (Enter = done, Shift+Enter = new line,
    Esc = cancel). Clicking existing text edits it. Right click: back to Select.
    The text color is the pen color."""

    name = tr("Text")
    shortcut = "T"
    cursor = Qt.IBeamCursor

    def deactivate(self, view):
        view.finish_text(True)

    def hints(self, view):
        return [hint(tr("write here, or change a text"), CLICK), hint(tr("done"), RIGHT)]

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            view.set_tool("select")  # finishes typing (deactivate) and goes back to Select
            return True
        if event.button() != Qt.LeftButton:
            return False
        view.finish_text(True)
        for item in view.scene().items(pos, Qt.IntersectsItemShape, Qt.DescendingOrder):
            if isinstance(item, TextItem) and item.parentItem() is None:
                view.edit_text(item=item)
                return True
        scene = view.scene()
        view.edit_text(anchor=scene.snap(pos, scene.step()))
        return True

    def mouse_double_click(self, view, pos, event):
        return self.mouse_press(view, pos, event)


class PenTool(Tool):
    """Pen: every click adds a point, and the line goes on from there until you right-click
    (or press Esc); a second right click (or Esc) goes back to Select. Lines are horizontal or vertical and snap to the grid: a point that is not
    in line with the last one is reached by the shortest L-shaped path (two pieces), going
    first the way the mouse moved farther. Ends and wires that are off the grid (scaled symbols)
    are reached too, when the mouse is nearer to them than to the grid. Shift: one straight piece at any angle, only on the fine grid.
    New lines that overlap or continue a line of the same look are merged into it."""

    name = tr("Pen")
    shortcut = "W"
    cursor = Qt.BlankCursor  # the view draws a big crosshair across the window instead

    def __init__(self):
        self.start: QPointF | None = None
        self._preview: LinePreview | None = None
        self._preview2: LinePreview | None = None  # second piece of an L-shaped path
        self._last_pos: QPointF | None = None
        self._marker: QGraphicsEllipseItem | None = None
        self._joined = False  # the point is at an end of something or on a wire

    def activate(self, view):
        self._cancel(view)

    def deactivate(self, view):
        self._cancel(view)
        view.set_crosshair(None)
        if self._marker is not None:
            view.scene().removeItem(self._marker)
            self._marker = None

    first = tr("start a line")  # what the first click does, and the next one
    then = tr("next point")
    shift_does = tr("any angle")

    def hints(self, view):
        if self.start is None:
            return [hint(self.first, CLICK), hint(tr("done"), RIGHT)]
        return [
            hint(self.then, CLICK),
            hint(self.shift_does, SHIFT),
            hint(tr("stop"), RIGHT),
        ]

    def _update_marker(self, view, p):
        """A small circle shows the point the line will snap to: green where it is joined."""
        if self._marker is None:
            self._marker = QGraphicsEllipseItem(-6, -6, 12, 12)
            self._marker.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            self._marker.setAcceptedMouseButtons(Qt.NoButton)
            self._marker.setZValue(1001)
            view.scene().addItem(self._marker)
        color = JOIN_COLOR if self._joined else QColor("#1a73e8")
        self._marker.setPen(QPen(color, 3 if self._joined else 2))
        self._marker.setPos(p)
        view.set_crosshair(p)  # the big crosshair, through the same grid point

    def _target(self, view, pos, shift):
        scene, step = view.scene(), view.scene().step(shift)
        p = grid = scene.snap(pos, step)
        self._joined = False
        if shift:
            return p
        if self.start is not None:  # started off the grid: a straight line stays straight
            a = self.start
            p = QPointF(
                a.x() if abs(pos.x() - a.x()) <= step / 2 else p.x(),
                a.y() if abs(pos.y() - a.y()) <= step / 2 else p.y(),
            )
        p, self._joined = scene.guides.join(pos, grid, p)
        return p

    def route(self, end: QPointF, shift=False) -> list[QPointF]:
        """The points from the start to `end`: [start, end] for a straight piece, or
        [start, corner, end] for an L-shaped path (the longer direction goes first)."""
        a = self.start
        if shift or a.x() == end.x() or a.y() == end.y():
            return [a, end]
        if abs(end.x() - a.x()) >= abs(end.y() - a.y()):
            corner = QPointF(end.x(), a.y())
        else:
            corner = QPointF(a.x(), end.y())
        return [a, corner, end]

    def _update_preview(self, view, end, shift=False):
        pts = self.route(end, shift)
        style = view.scene().pen_style
        if self._preview is None:
            self._preview = LinePreview()
            view.scene().addItem(self._preview)
        self._preview.set(QLineF(pts[0], pts[1]), style)
        if len(pts) == 3:
            if self._preview2 is None:
                self._preview2 = LinePreview()
                view.scene().addItem(self._preview2)
            self._preview2.set(QLineF(pts[1], pts[2]), style)
        elif self._preview2 is not None:
            view.scene().removeItem(self._preview2)
            self._preview2 = None

    def _refresh(self, view, shift):
        if self.start is not None and self._last_pos is not None:
            self._update_preview(view, self._target(view, self._last_pos, shift), shift)

    def _cancel(self, view):
        self.start = None
        for name in ("_preview", "_preview2"):
            item = getattr(self, name, None)
            if item is not None:
                view.scene().removeItem(item)
                setattr(self, name, None)

    def _stop(self, view):
        """Right click or Esc: stops the line or shape being drawn; with nothing being
        drawn, back to Select (so two right clicks end drawing)."""
        if self.start is None:
            view.set_tool("select")
        else:
            self._cancel(view)

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            self._stop(view)
            return True
        if event.button() != Qt.LeftButton:
            return False
        self._last_pos = pos
        shift = bool(event.modifiers() & Qt.ShiftModifier)
        p = self._target(view, pos, shift)
        if self.start is None:
            self.start = p
            self._update_preview(view, p, shift)
        elif p != self.start:
            pts = self.route(p, shift)
            style = view.scene().pen_style
            wires = [WireItem(a, b, style) for a, b in itertools.pairwise(pts)]
            add_lines(view.scene(), wires)
            self.start = p  # the next piece starts where this one ended
            self._update_preview(view, p, shift)
        return True

    def mouse_double_click(self, view, pos, event):
        # Qt reports a quick click-click as a double-click: treat it as a normal click
        return self.mouse_press(view, pos, event)

    def mouse_move(self, view, pos, event):
        self._last_pos = pos
        shift = bool(event.modifiers() & Qt.ShiftModifier)
        self._update_marker(view, self._target(view, pos, shift))
        self._refresh(view, shift)
        return False

    def key_press(self, view, event):
        if event.key() == Qt.Key_Escape:
            self._stop(view)
            return True
        if event.key() == Qt.Key_Shift:
            self._refresh(view, True)
        return False

    def key_release(self, view, event):
        if event.key() == Qt.Key_Shift:
            self._refresh(view, False)
        return False


class SemicircleTool(PenTool):
    """Half circle: the first click is the center, the second click sets the radius and the
    side the arc bulges to (toward the mouse). The arc faces up, down, left or right, and the
    radius snaps to the grid. Shift: any angle, fine grid. Right click/Esc: cancel, again: Select."""

    name = tr("Half circle")
    shortcut = "H"
    first, then = tr("the middle"), tr("size and side")

    def __init__(self):
        super().__init__()
        self._preview: SemicirclePreview | None = None

    def _target(self, view, pos, shift):
        scene = view.scene()
        return scene.snap(pos, scene.step(shift))

    def ends_for(self, view, end, shift=False):
        """Diameter ends for the mouse point `end`, or None if the radius is 0."""
        step = view.scene().step(shift)
        dx, dy = end.x() - self.start.x(), end.y() - self.start.y()
        if shift:  # any angle
            dist, angle = math.hypot(dx, dy), math.degrees(math.atan2(-dy, dx))
        elif abs(dx) >= abs(dy):  # arc top to the left or right
            dist, angle = abs(dx), 0.0 if dx >= 0 else 180.0
        else:  # arc top up or down
            dist, angle = abs(dy), 90.0 if dy < 0 else 270.0
        r = min(round(dist / step) * step, room_on_paper(self.start, step))
        if r <= 0:
            return None
        return semicircle_ends(self.start, r, angle)

    def _update_preview(self, view, end, shift=False):
        ends = self.ends_for(view, end, shift)
        if ends is None:
            if self._preview is not None:
                self._preview.hide()
            return
        if self._preview is None:
            self._preview = SemicirclePreview()
            view.scene().addItem(self._preview)
        self._preview.show()
        self._preview.set(*ends, view.scene().pen_style)

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            self._stop(view)
            return True
        if event.button() != Qt.LeftButton:
            return False
        self._last_pos = pos
        shift = bool(event.modifiers() & Qt.ShiftModifier)
        if self.start is None:
            self.start = self._target(view, pos, shift)
            return True
        # Second click: the real mouse position is used (not snapped), so even a small half
        # circle at high zoom goes to the side the mouse points to
        ends = self.ends_for(view, pos, shift)
        if ends is not None:
            item = SemicircleItem(*ends, view.scene().pen_style)
            view.scene().undo_stack.push(
                AddItemsCommand(view.scene(), [item], tr("Add half circle"))
            )
            self._cancel(view)
        return True

    def _refresh(self, view, shift):
        if self.start is not None and self._last_pos is not None:
            self._update_preview(view, self._last_pos, shift)


class RectTool(PenTool):
    """Rectangle: the first click is one corner, the second click the opposite corner
    (both snap to the grid). Shift: a square. Right click/Esc: cancel, again: Select.
    Color, width and line type are the pen's."""

    name = tr("Rectangle")
    shortcut = "Q"
    first, then = tr("first corner"), tr("opposite corner")
    shift_does = tr("all sides equal")
    preview_class = RectPreview
    item_class = RectItem
    undo_text = tr("Add rectangle")

    def __init__(self):
        super().__init__()
        self._preview = None

    def _target(self, view, pos, shift):
        scene = view.scene()
        return scene.snap(pos, scene.step())

    def corner_for(self, end: QPointF, square: bool) -> QPointF:
        """The opposite corner; with `square`, moved so that all sides are equal."""
        if not square:
            return end
        dx, dy = end.x() - self.start.x(), end.y() - self.start.y()
        side = max(abs(dx), abs(dy))
        return QPointF(
            self.start.x() + math.copysign(side, dx or 1),
            self.start.y() + math.copysign(side, dy or 1),
        )

    def _update_preview(self, view, end, square=False):
        end = self.corner_for(end, square)
        if end.x() == self.start.x() or end.y() == self.start.y():
            if self._preview is not None:
                self._preview.hide()
            return
        if self._preview is None:
            self._preview = self.preview_class()
            self._preview.make_path = self.item_class.make_path  # outline of this shape
            view.scene().addItem(self._preview)
        self._preview.show()
        self._preview.set(rect_corners(self.start, end), view.scene().pen_style)

    def _refresh(self, view, shift):
        if self.start is not None and self._last_pos is not None:
            self._update_preview(view, self._target(view, self._last_pos, shift), shift)

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            self._stop(view)
            return True
        if event.button() != Qt.LeftButton:
            return False
        self._last_pos = pos
        shift = bool(event.modifiers() & Qt.ShiftModifier)
        p = self._target(view, pos, shift)
        if self.start is None:
            self.start = p
            return True
        end = self.corner_for(p, shift)
        if end.x() != self.start.x() and end.y() != self.start.y():
            item = self.item_class(rect_corners(self.start, end), view.scene().pen_style)
            view.scene().undo_stack.push(AddItemsCommand(view.scene(), [item], self.undo_text))
            view.scene().last_shape = item  # F fills it when nothing is selected
            self._cancel(view)
        return True


class EllipseTool(RectTool):
    """Ellipse (oval), drawn like a rectangle: the first click is one corner of its box, the
    second click the opposite corner (both snap to the grid). Shift: a perfect circle.
    Right click/Esc: cancel, again: Select. Color, width and line type are the pen's."""

    name = tr("Ellipse")
    shortcut = "E"
    shift_does = tr("a perfect circle")
    preview_class = EllipsePreview
    item_class = EllipseItem
    undo_text = tr("Add ellipse")


class CircleTool(PenTool):
    """Circle from its middle: the first click is the center, the second click a point on
    the circle; it grows evenly in every direction. The radius snaps to the grid
    (Shift: finer). Right click/Esc: cancel, again: Select. Color, width and line type are
    the pen's."""

    name = tr("Circle")
    shortcut = "K"
    first, then = tr("the middle"), tr("the size")
    shift_does = tr("finer steps")

    def __init__(self):
        super().__init__()
        self._preview: CirclePreview | None = None

    def _target(self, view, pos, shift):
        scene = view.scene()
        return scene.snap(pos, scene.step(shift))

    def radius_for(self, view, end: QPointF, shift=False) -> float:
        """The radius for the mouse at `end`: its distance from the center, on the grid."""
        step = view.scene().step(shift)
        dist = math.hypot(end.x() - self.start.x(), end.y() - self.start.y())
        return min(round(dist / step) * step, room_on_paper(self.start, step))

    def _update_preview(self, view, end, shift=False):
        r = self.radius_for(view, end, shift)
        if r <= 0:
            if self._preview is not None:
                self._preview.hide()
            return
        if self._preview is None:
            self._preview = CirclePreview()
            view.scene().addItem(self._preview)
        self._preview.show()
        self._preview.set(self.start, r, view.scene().pen_style)

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            self._stop(view)
            return True
        if event.button() != Qt.LeftButton:
            return False
        self._last_pos = pos
        shift = bool(event.modifiers() & Qt.ShiftModifier)
        if self.start is None:
            self.start = self._target(view, pos, shift)
            return True
        r = self.radius_for(view, pos, shift)  # the real mouse point: also small circles
        if r > 0:
            item = CircleItem(self.start, r, view.scene().pen_style)
            view.scene().undo_stack.push(AddItemsCommand(view.scene(), [item], tr("Add circle")))
            view.scene().last_shape = item  # F fills it when nothing is selected
            self._cancel(view)
        return True

    def _refresh(self, view, shift):
        if self.start is not None and self._last_pos is not None:
            self._update_preview(view, self._last_pos, shift)


class TriangleTool(RectTool):
    """Triangle in a box: click one corner, then the opposite one. Shift: equal box sides."""

    name = tr("Triangle")
    shortcut = ""
    item_class = TriangleItem
    undo_text = tr("Add triangle")


class DiamondTool(RectTool):
    """Diamond in a box: click one corner, then the opposite one. Shift: a square diamond."""

    name = tr("Diamond")
    shortcut = ""
    item_class = DiamondItem
    undo_text = tr("Add diamond")


class HexagonTool(RectTool):
    """Hexagon in a box: click one corner, then the opposite one. Shift: equal box sides."""

    name = tr("Hexagon")
    shortcut = ""
    item_class = HexagonItem
    undo_text = tr("Add hexagon")


class CrossTool(RectTool):
    """X in a box: click one corner, then the opposite one. Shift: equal box sides."""

    name = "X"
    shortcut = ""
    item_class = CrossItem
    undo_text = tr("Add X")


class HalfEllipseTool(RectTool):
    """Half of an oval in a box: click one corner, then the opposite one. The open side is
    at the bottom (turn it with the selection, or mirror it). Shift: equal box sides."""

    name = tr("Half ellipse")
    shortcut = ""
    item_class = HalfEllipseItem
    undo_text = tr("Add half ellipse")


class CurveTool(PenTool):
    """Wave ("S" line, e.g. the ~ sign for alternating current): click = start, click = end.
    Like the pen: horizontal/vertical snaps to the grid, Shift = slanted. Esc: cancel.
    Right click/Esc: cancel, again: Select."""

    name = tr("Wave")
    shortcut = "Z"
    first, then = tr("the start"), tr("the end")

    def __init__(self):
        super().__init__()
        self._preview: CurvePreview | None = None

    def _target(self, view, pos, shift):
        """Horizontal or vertical from the start (Shift: any angle), snapped to the grid."""
        scene = view.scene()
        p = scene.snap(pos, scene.step(shift))
        if shift or self.start is None:
            return p
        if abs(p.x() - self.start.x()) >= abs(p.y() - self.start.y()):
            return QPointF(p.x(), self.start.y())
        return QPointF(self.start.x(), p.y())

    def _update_preview(self, view, end, shift=False):
        if end == self.start:
            return
        if self._preview is None:
            self._preview = CurvePreview()
            view.scene().addItem(self._preview)
        self._preview.set(s_curve(self.start, end), view.scene().pen_style)

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            self._stop(view)
            return True
        if event.button() != Qt.LeftButton:
            return False
        self._last_pos = pos
        p = self._target(view, pos, bool(event.modifiers() & Qt.ShiftModifier))
        if self.start is None:
            self.start = p
        elif p != self.start:
            item = CurveItem(s_curve(self.start, p), view.scene().pen_style)
            view.scene().undo_stack.push(AddItemsCommand(view.scene(), [item], tr("Add wave")))
            self._cancel(view)
        return True


ARC_STEP = 15.0  # the arc's length snaps to 15° (90° = a quarter: a door), Shift: 1°


class ArcTool(PenTool):
    """Arc (part of a circle), in three clicks: the center, where the arc starts (this sets
    its size; on the grid), then where it ends: move the mouse around the center, either
    way. Its length snaps to 15° steps (Shift: 1°). Right click/Esc: one step back."""

    name = tr("Arc")
    shortcut = "A"

    def __init__(self):
        super().__init__()
        self.radius_point: QPointF | None = None
        self._sweep = (
            0.0  # how far the mouse went around the center (degrees, + = counterclockwise)
        )
        self._last_angle = 0.0
        self._guide: LinePreview | None = None

    def hints(self, view):
        if self.start is None:
            return [hint(tr("the middle"), CLICK), hint(tr("done"), RIGHT)]
        if self.radius_point is None:
            return [hint(tr("where the arc starts"), CLICK), hint(tr("back"), RIGHT)]
        return [
            hint(tr("where the arc ends"), CLICK),
            hint(tr("steps of 1°"), SHIFT),
            hint(tr("back"), RIGHT),
        ]

    def _cancel(self, view):
        super()._cancel(view)
        self.radius_point = None
        if self._guide is not None:
            view.scene().removeItem(self._guide)
            self._guide = None

    def _stop(self, view):
        if self.radius_point is not None:  # back to choosing the start
            self.radius_point = None
            if self._preview is not None:
                view.scene().removeItem(self._preview)
                self._preview = None
            self._refresh(view, False)
            return
        super()._stop(view)

    def geometry(self, shift=False) -> ArcGeom | None:
        """The arc as it would be drawn now, or None (no length yet)."""
        step = 1.0 if shift else ARC_STEP
        span = max(-360.0, min(360.0, round(self._sweep / step) * step))
        if span == 0:
            return None
        r = QLineF(self.start, self.radius_point).length()
        start = QLineF(self.start, self.radius_point).angle()
        return ArcGeom(circle_box(self.start, r), round(start, 3) % 360, span)

    def _update_preview(self, view, end, shift=False):
        scene = view.scene()
        if self._guide is None:
            self._guide = LinePreview()
            scene.addItem(self._guide)
        guide_style = LineStyle(scene.pen_style.color, 1.0, DOTTED)
        if self.radius_point is None:  # the size: a dotted line from the center
            self._guide.set(QLineF(self.start, end), guide_style)
            return
        angle = QLineF(self.start, self._last_pos).angle() if self._last_pos else 0.0
        delta = (angle - self._last_angle + 180) % 360 - 180
        self._sweep += delta
        self._last_angle = angle
        self._guide.set(QLineF(self.start, self.radius_point), guide_style)
        g = self.geometry(shift)
        if g is None:
            if self._preview is not None:
                self._preview.hide()
            return
        if self._preview is None:
            self._preview = CurvePreview()
            scene.addItem(self._preview)
        self._preview.show()
        self._preview.set_path(arc_path(g), scene.pen_style)

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            self._stop(view)
            return True
        if event.button() != Qt.LeftButton:
            return False
        self._last_pos = pos
        shift = bool(event.modifiers() & Qt.ShiftModifier)
        p = self._target(view, pos, shift)
        if self.start is None:
            self.start = p
            self._update_preview(view, p, shift)
        elif self.radius_point is None:
            if p != self.start:
                self.radius_point = p
                self._sweep = 0.0
                self._last_angle = QLineF(self.start, p).angle()
        else:
            self._update_preview(view, p, shift)
            g = self.geometry(shift)
            if g is not None:
                scene = view.scene()
                item = ArcItem(g, scene.pen_style)
                scene.undo_stack.push(AddItemsCommand(scene, [item], tr("Add arc")))
                self._cancel(view)
        return True

    def mouse_double_click(self, view, pos, event):
        return self.mouse_press(view, pos, event)


class ArrowTool(CurveTool):
    """Arrow: click = start, click = the tip. Horizontal/vertical snaps to the grid,
    Shift = any angle. Right click/Esc: cancel, again: Select."""

    name = tr("Arrow")
    shortcut = ""

    def _update_preview(self, view, end, shift=False):
        if end == self.start:
            return
        if self._preview is None:
            self._preview = ArrowItem(self.start, end)
            self._preview.setFlag(QGraphicsItem.ItemIsSelectable, False)
            self._preview.setAcceptedMouseButtons(Qt.NoButton)
            self._preview.setOpacity(0.7)
            self._preview.setZValue(1000)
            view.scene().addItem(self._preview)
        self._preview.set_style(view.scene().pen_style)
        self._preview.set_line(QLineF(self.start, end))

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            self._stop(view)
            return True
        if event.button() != Qt.LeftButton:
            return False
        self._last_pos = pos
        p = self._target(view, pos, bool(event.modifiers() & Qt.ShiftModifier))
        if self.start is None:
            self.start = p
        elif p != self.start:
            item = ArrowItem(self.start, p, view.scene().pen_style)
            view.scene().undo_stack.push(AddItemsCommand(view.scene(), [item], tr("Add arrow")))
            self._cancel(view)
        return True


class DotTool(Tool):
    """Connection dot: every click puts a filled dot on the grid point (where lines touch), or
    exactly on a wire or end that is off the grid, in the pen color. Shift: fine grid. Right click or Esc: back to Select."""

    name = tr("Dot")
    shortcut = "D"
    cursor = Qt.CrossCursor

    def __init__(self):
        self._ghost: DotItem | None = None

    def hints(self, view):
        return [
            hint(tr("put a dot"), CLICK),
            hint(tr("finer steps, no snapping"), SHIFT),
            hint(tr("done"), RIGHT),
        ]

    def deactivate(self, view):
        if self._ghost is not None:
            view.scene().removeItem(self._ghost)
            self._ghost = None

    def _snap(self, view, pos, event):
        """The nearest end or place on a wire, else the grid (Shift: always the fine grid)."""
        scene, shift = view.scene(), bool(event.modifiers() & Qt.ShiftModifier)
        at = scene.snap(pos, scene.step(shift))
        return at if shift else scene.guides.join(pos, at, at)[0]

    def mouse_move(self, view, pos, event):
        at = self._snap(view, pos, event)
        color = view.scene().pen_style.color
        if self._ghost is None:
            self._ghost = DotItem(at, color)
            self._ghost.setFlag(QGraphicsItem.ItemIsSelectable, False)
            self._ghost.setAcceptedMouseButtons(Qt.NoButton)
            self._ghost.setOpacity(0.5)
            self._ghost.setZValue(1000)
            view.scene().addItem(self._ghost)
        else:
            self._ghost.set_geometry(DotGeom(at.x(), at.y(), self._ghost.radius()))
            self._ghost.set_color(color)
        return False

    @staticmethod
    def dot_at(scene, at: QPointF):
        for item in scene.items(at):
            if (
                isinstance(item, DotItem)
                and item.parentItem() is None
                and item.flags() & QGraphicsItem.ItemIsSelectable  # not the preview
                and item.center() == at
            ):
                return item
        return None

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            view.set_tool("select")
            return True
        if event.button() != Qt.LeftButton:
            return False
        scene = view.scene()
        at = self._snap(view, pos, event)
        if self.dot_at(scene, at) is None:  # one dot per point is enough
            dot = DotItem(at, scene.pen_style.color)
            scene.undo_stack.push(AddItemsCommand(scene, [dot], tr("Add dot")))
        return True

    def mouse_double_click(self, view, pos, event):
        return self.mouse_press(view, pos, event)

    def key_press(self, view, event):
        if event.key() == Qt.Key_Escape:
            view.set_tool("select")
            return True
        return False


class BucketTool(Tool):
    """Fill (bucket): clicking inside a closed area fills it with the pen color. Clicking an
    area that is already filled changes its color. The area must be closed by lines, circles,
    half circles or curves. Inside a closed shape (rectangle, oval, triangle...) with nothing
    else in it, the shape itself is filled, exactly like F. Right click: back to Select."""

    name = tr("Fill")
    shortcut = "B"
    cursor = Qt.PointingHandCursor
    on_paper = False  # a click beside the paper fills nothing

    def hints(self, view):
        return [hint(tr("fill a closed area"), CLICK), hint(tr("done"), RIGHT)]

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            view.set_tool("select")
            return True
        if event.button() != Qt.LeftButton:
            return False
        self.fill_at(view, pos)
        return True

    def mouse_double_click(self, view, pos, event):
        return self.mouse_press(view, pos, event)

    def fill_at(self, view, pos) -> bool:
        scene = view.scene()
        color = scene.pen_style.color
        shape = shape_at(scene, pos)
        if shape is not None:  # inside a closed shape: the shape gets the fill (exact corners)
            if shape.fill_color != color:
                scene.undo_stack.push(FillShapesCommand([shape], color, tr("Fill")))
            return True
        try:
            polys = region_at(scene, pos)
        except FillError as e:
            view.message.emit(str(e))
            return False
        new = FillItem(polys, color, getattr(polys, "centered", False))
        same = new.scene_bounds()
        for item in scene.items(pos):
            if isinstance(item, FillItem):
                b = item.scene_bounds()
                if all(abs(a - c) <= 2 for a, c in zip(_rect(b), _rect(same))):
                    if (
                        item.color != color
                    ):  # the same area is already filled: only change its color
                        scene.undo_stack.push(TextColorCommand([item], [item.color], [color]))
                    return True
        scene.undo_stack.push(AddItemsCommand(scene, [new], tr("Fill")))
        return True


def _rect(r):
    return (r.left(), r.top(), r.right(), r.bottom())


def _placing_hints() -> list:
    return [
        hint(tr("place"), CLICK),
        hint(tr("turn"), "R"),
        hint(tr("mirror"), "M"),
        hint(tr("no snapping"), SHIFT),
        hint(tr("done"), RIGHT),
    ]


class SymbolTool(Tool):
    """Placing a symbol from a library: click = place (as many times as you like), R = turn
    by 90°, right click or Esc = done. The symbol is picked in the Symbols panel. A symbol with
    a letter gets its name at once: the letter and the next free number (see naming.py)."""

    name = tr("Symbol")
    toolbar = False
    cursor = Qt.CrossCursor

    def __init__(self):
        self.symbol = None
        self.angle = 0.0
        self.mirror = False  # mirrored left-right (before it is turned by `angle`)
        self._ghost: SymbolItem | None = None
        self._at: QPointF | None = None

    def set_symbol(self, symbol):
        self.symbol = symbol
        self.angle = 0.0
        self.mirror = False
        self._at = None

    def hints(self, view):
        return _placing_hints()

    def _geom(self) -> SymbolGeom:
        return SymbolGeom(self._at.x(), self._at.y(), self.angle, 1.0, self.mirror)

    def flip(self, view, horizontal: bool):
        """M / Shift+M while placing: the symbol is mirrored before it is placed."""
        self.angle, self.mirror = mirrored_turn(self.angle, self.mirror, horizontal)
        self._show_ghost(view)

    def deactivate(self, view):
        self._remove_ghost(view)

    def _remove_ghost(self, view):
        view.scene().guides.hide()
        if self._ghost is not None:
            view.scene().removeItem(self._ghost)
            self._ghost = None

    def _show_ghost(self, view):
        """See-through preview of the symbol next to the mouse, on the grid point where it will go."""
        view.scene().guides.hide()
        if self.symbol is None or self._at is None:
            return
        geom = self._geom()
        if self._ghost is None or self._ghost.definition is not self.symbol:
            self._remove_ghost(view)
            self._ghost = new_symbol(view.scene(), self.symbol, geom)
            self._ghost.setFlag(QGraphicsItem.ItemIsSelectable, False)
            self._ghost.setAcceptedMouseButtons(Qt.NoButton)
            self._ghost.setOpacity(0.6)
            self._ghost.setZValue(1000)
            view.scene().addItem(self._ghost)
        else:
            self._ghost.set_geometry(geom)
        shift = into_paper(self._ghost.sceneBoundingRect(), view.scene().step())
        if not shift.isNull():  # it would stick out over the edge: moved onto the paper
            self._at += shift
            self._ghost.set_geometry(self._geom())

    def _snap(self, view, pos):
        scene = view.scene()
        return scene.snap(pos, scene.step())

    def _aim(self, view, pos, event):
        """The ghost goes to the mouse: on the grid, or (without Shift) in line with the
        symbols around it and evenly spaced; always with the whole symbol on the paper."""
        self._at = self._snap(view, pos)
        self._show_ghost(view)
        if self._ghost is None or event.modifiers() & Qt.ShiftModifier:
            return
        guides, start = view.scene().guides, QPointF(self._at)
        marks, ends = marks_of([self._ghost]), free_ends([self._ghost])
        self._at = start + guides.fit(marks, pos - start, QPointF(0, 0), ends)
        self._show_ghost(view)
        guides.show(marks, self._at - start, ends)

    def mouse_move(self, view, pos, event):
        self._aim(view, pos, event)
        return False

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            view.set_tool("select")
            return True
        if event.button() != Qt.LeftButton or self.symbol is None:
            return False
        self._aim(view, pos, event)
        scene = view.scene()
        item = new_symbol(scene, self.symbol, self._geom(), new_name(scene, self.symbol))
        scene.undo_stack.push(AddItemsCommand(scene, [item], tr("Add symbol")))
        self._show_ghost(view)
        return True

    def mouse_double_click(self, view, pos, event):
        return self.mouse_press(view, pos, event)

    def key_press(self, view, event):
        if event.key() == Qt.Key_Escape:
            view.set_tool("select")
            return True
        if event.key() == Qt.Key_R and not event.isAutoRepeat():
            self.angle = (self.angle + 90) % 360
            self._show_ghost(view)
            return True
        return False


class _PasteGhost(QGraphicsItem):
    """Holds the see-through copy that follows the mouse while pasting (draws nothing itself)."""

    def __init__(self):
        super().__init__()
        self.setFlag(QGraphicsItem.ItemHasNoContents, True)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setOpacity(0.55)
        self.setZValue(1000)

    def boundingRect(self):
        return QRectF()

    def paint(self, painter, option, widget=None):
        pass


class PasteTool(Tool):
    """Pasting: a see-through copy of what was copied follows the mouse (on the grid);
    every left click places a copy, R turns it by 90°, right click or Esc = done.
    Started with Ctrl+V; it has no toolbar button."""

    name = tr("Paste")
    toolbar = False
    cursor = Qt.CrossCursor

    def __init__(self):
        self.records: list[dict] = []
        self.angle = 0.0
        self.mirror = False
        self._ghost: _PasteGhost | None = None
        self._ghost_items: list = []  # keeps the copies alive (they belong to the ghost)
        self._ghost_angle: tuple | None = None
        self._at: QPointF | None = None
        self._marks: list = []  # of the copy, with its middle at (0, 0) (see guides.py)
        self._ends: list = []  # of the copy, with its middle at (0, 0) (see connect.py)
        self._extent = QRectF()  # what the copy covers, with its middle at (0, 0)

    def hints(self, view):
        return _placing_hints()

    def start(self, records: list[dict], at: QPointF | None = None):
        """What to paste, and where the mouse is now (None: not over the drawing)."""
        self.records = records
        self.angle = 0.0
        self.mirror = False
        self._at = at
        self._ghost_angle = None

    def activate(self, view):
        if self._at is not None:
            self._at = self._snap(view, self._at)
        self._show_ghost(view)

    def deactivate(self, view):
        view.scene().guides.hide()
        if self._ghost is not None:
            view.scene().removeItem(self._ghost)
        self._ghost, self._ghost_items, self._ghost_angle = None, [], None

    def _snap(self, view, pos):
        scene = view.scene()
        return scene.snap(pos, scene.step())

    def _show_ghost(self, view):
        view.scene().guides.hide()
        if not self.records or self._at is None:
            return
        if self._ghost is None or self._ghost_angle != (self.angle, self.mirror):
            self.deactivate(view)
            self._ghost = _PasteGhost()
            self._ghost_items = arranged(self.records, QPointF(0, 0), self.angle, self.mirror)
            # measured now: once they belong to the ghost, they move along with it
            self._marks = marks_of(self._ghost_items)
            self._ends = free_ends(self._ghost_items)
            self._extent = _bounds(self._ghost_items)
            for item in self._ghost_items:
                item.setFlag(QGraphicsItem.ItemIsSelectable, False)
                item.setAcceptedMouseButtons(Qt.NoButton)
                item.setParentItem(self._ghost)
            self._ghost_angle = (self.angle, self.mirror)
            view.scene().addItem(self._ghost)
        self._ghost.setPos(self._at)
        shift = into_paper(self._extent.translated(self._at), view.scene().step())
        if not shift.isNull():  # it would stick out over the edge: moved onto the paper
            self._at += shift
            self._ghost.setPos(self._at)

    def flip(self, view, horizontal: bool):
        """M / Shift+M while pasting: the copy is mirrored before it is placed."""
        self.angle, self.mirror = mirrored_turn(self.angle, self.mirror, horizontal)
        self._show_ghost(view)

    def _aim(self, view, pos, guided: bool):
        """The copy goes to the mouse, like a symbol being placed (see SymbolTool._aim)."""
        self._at = self._snap(view, pos)
        self._show_ghost(view)
        if self._ghost is None or not guided:
            return
        guides = view.scene().guides
        self._at = guides.fit(self._marks, pos, self._at, self._ends)
        self._show_ghost(view)
        guides.show(self._marks, self._at, self._ends)

    def place(self, view, pos, guided: bool = True) -> list:
        """Places one copy at `pos` (snapped to its neighbours if `guided`, else to the grid).
        Returns the new elements."""
        self._aim(view, pos, guided)
        items = paste_at(view.scene(), self.records, self._at, self.angle, self.mirror)
        self._show_ghost(view)
        return items

    def mouse_move(self, view, pos, event):
        self._aim(view, pos, not event.modifiers() & Qt.ShiftModifier)
        return False

    def mouse_press(self, view, pos, event):
        if event.button() == Qt.RightButton:
            view.set_tool("select")
            return True
        if event.button() != Qt.LeftButton or not self.records:
            return False
        self.place(view, pos, not event.modifiers() & Qt.ShiftModifier)
        return True

    def mouse_double_click(self, view, pos, event):
        return self.mouse_press(view, pos, event)

    def key_press(self, view, event):
        if event.key() == Qt.Key_Escape:
            view.set_tool("select")
            return True
        if event.key() == Qt.Key_R and not event.isAutoRepeat():
            self.angle = (self.angle + 90) % 360
            self._show_ghost(view)
            return True
        return False
