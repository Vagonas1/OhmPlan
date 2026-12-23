from dataclasses import replace
from types import SimpleNamespace

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QTransform
from PySide6.QtWidgets import QGraphicsLineItem, QGraphicsView

from ohmplan.gui.commands import AddItemsCommand, ChangeTextCommand, TransformItemsCommand
from ohmplan.gui.constants import PAGE, on_paper
from ohmplan.gui.hints import DRAG, ENTER, SHIFT, hint
from ohmplan.gui.items import TextItem
from ohmplan.gui.text_edit import TextEditor
from ohmplan.gui.tools import (
    ArcTool,
    ArrowTool,
    BucketTool,
    CircleTool,
    CrossTool,
    CurveTool,
    DiamondTool,
    DotTool,
    EllipseTool,
    HalfEllipseTool,
    HexagonTool,
    PasteTool,
    PenTool,
    RectTool,
    SelectTool,
    SemicircleTool,
    SymbolTool,
    TextTool,
    Tool,
    TriangleTool,
)
from ohmplan.language import tr

ZOOM_MIN, ZOOM_MAX = 0.05, 16.0
WHEEL_MOST = 480  # one wheel signal zooms at most 4 clicks (some mice send a wild one)
ZOOM_OUT_ROOM = 1.06  # zoomed out the most, the paper just fits, with a thin margin
MODIFIER_KEYS = {Qt.Key_Shift: Qt.ShiftModifier, Qt.Key_Control: Qt.ControlModifier}
CROSSHAIR_COLOR = QColor(26, 115, 232, 220)  # the Pen tool's big crosshair


CROSSHAIR_Z = -100  # under everything drawn, fills included (but above the paper)


class CrosshairLine(QGraphicsLineItem):
    """One line of the Pen tool's big crosshair: 1 pixel thin at any zoom, not clickable,
    never printed or saved."""

    def __init__(self):
        super().__init__()
        pen = QPen(CROSSHAIR_COLOR, 1)
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setZValue(CROSSHAIR_Z)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def paint(self, painter, option, widget=None):
        if self.scene() is not None and self.scene().printing:
            return
        painter.setRenderHint(QPainter.Antialiasing, False)  # sharp, not a blurred 2 px
        painter.setPen(self.pen())
        painter.drawLine(self.line())


class CircuitView(QGraphicsView):
    text_editing = Signal()  # the text editor opened or closed (the panel shows its size)
    tool_changed = Signal(str)  # tool key, whenever the tool changes (also from code)
    message = Signal(str)  # short message for the status bar (e.g. "area is not closed")
    activity = Signal()  # the mouse, a key, the tool or the selection: the hints may change
    title_block_clicked = Signal()  # double-click on the title block: edit it

    def __init__(self, scene):
        super().__init__(scene)
        self.setRenderHint(QPainter.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        # Always the whole drawing area: redrawing only parts left thin old lines at their edges
        # when the screen is scaled by e.g. 125 % (many laptops)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        # The paper and its dot grid are kept as a picture until the page is moved or zoomed, so
        # drawing and dragging do not draw every dot again
        self.setCacheMode(QGraphicsView.CacheBackground)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Panning goes no farther than the paper (and the thin margin around it): with the
        # whole paper in view there is nothing to move, zoomed in it stops at the paper's edges
        mx = PAGE.width() * (ZOOM_OUT_ROOM - 1) / 2
        my = PAGE.height() * (ZOOM_OUT_ROOM - 1) / 2
        self.setSceneRect(PAGE.adjusted(-mx, -my, mx, my))
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)

        self.tools = {
            "select": SelectTool(),
            "pen": PenTool(),
            "dot": DotTool(),
            "circle": CircleTool(),
            "ellipse": EllipseTool(),
            "semicircle": SemicircleTool(),
            "rect": RectTool(),
            "triangle": TriangleTool(),
            "diamond": DiamondTool(),
            "hexagon": HexagonTool(),
            "cross": CrossTool(),
            "halfellipse": HalfEllipseTool(),
            "curve": CurveTool(),
            "arc": ArcTool(),
            "arrow": ArrowTool(),
            "bucket": BucketTool(),
            "text": TextTool(),
            "symbol": SymbolTool(),
            "paste": PasteTool(),
        }
        self.modifiers = Qt.NoModifier  # Shift and Ctrl as they are held now (for the hints)
        scene.selectionChanged.connect(self.activity)
        self._text_edit = None
        self.tool: Tool = self.tools["select"]
        self._panning = False
        self._space = False
        self._whole_page = False  # showing the whole paper: kept so when the window resizes
        self._pan_last = None
        self._zoom_anchor = None  # (view state, scene point) of the wheel zoom going on
        self._crosshair: QPointF | None = None  # scene point of the big crosshair (Pen tool)
        self._cross_lines: list[CrosshairLine] = []
        self.set_tool("select")

    # --- the big crosshair (Pen tool): two lines across the whole drawing area ---
    def set_crosshair(self, point: QPointF | None):
        """Shows the crosshair through a scene point (None hides it). Its lines go across the
        drawing area from edge to edge, so things line up easily; they stay in the window.
        They lie under everything drawn, so the line being drawn is never hidden by them."""
        scene = self.scene()
        if not scene.options.crosshair:  # switched off in the options
            point = None
        if point is None or (self._cross_lines and self._cross_lines[0].scene() is not scene):
            for line in self._cross_lines:
                if line.scene() is not None:
                    line.scene().removeItem(line)
            self._cross_lines = []
        self._crosshair = None if point is None else QPointF(point)
        if point is None:
            return
        if not self._cross_lines:
            self._cross_lines = [CrosshairLine(), CrosshairLine()]
            for line in self._cross_lines:
                scene.addItem(line)
        far = self.sceneRect().adjusted(-PAGE.width(), -PAGE.height(), PAGE.width(), PAGE.height())
        horizontal, vertical = self._cross_lines
        horizontal.setLine(far.left(), point.y(), far.right(), point.y())
        vertical.setLine(point.x(), far.top(), point.x(), far.bottom())

    def crosshair(self) -> QPointF | None:
        return self._crosshair

    def leaveEvent(self, event):
        self.set_crosshair(None)  # the mouse left the drawing area: no crosshair
        super().leaveEvent(event)

    # --- pages ---
    def set_page_scene(self, scene):
        """Shows another page. The current tool stays, but anything half drawn is dropped
        (a text being typed is kept)."""
        if scene is self.scene():
            return
        self.finish_text(True)
        self.tool.deactivate(self)
        self.scene().selectionChanged.disconnect(self.activity)
        scene.selectionChanged.connect(self.activity)
        self.setScene(scene)
        self.resetCachedContent()  # the kept picture of the paper belongs to the old page
        self.tool.activate(self)
        self.activity.emit()

    # --- tools ---
    def set_tool(self, key: str):
        self.tool.deactivate(self)
        if key != "select":
            self.scene().clearSelection()
        self.tool = self.tools[key]
        self.setDragMode(self.tool.drag_mode)
        self.viewport().setCursor(self.tool.cursor)
        self.tool.activate(self)
        self.tool_changed.emit(key)
        self.activity.emit()

    # --- what is possible now (see hints.py) ---
    def hints(self) -> list:
        options = getattr(self.scene(), "options", None)  # None: the window is being closed
        if options is None or not options.hints:
            return []
        if self._text_edit is not None:
            return [
                hint(tr("done"), ENTER),
                hint(tr("new line"), SHIFT, ENTER),
                hint(tr("cancel"), "Esc"),
            ]
        if self._panning or self._space:
            return [hint(tr("move the page"), DRAG)]
        return self.tool.hints(self)

    def _now(self, event, key=None, down=False):
        """Keeps up with Shift and Ctrl, then lets the hints follow."""
        held = event.modifiers()
        if key is not None:  # the key itself: not every system counts it the same way
            held = held | key if down else held & ~key
        self.modifiers = held
        self.activity.emit()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.modifiers = Qt.NoModifier
        self.activity.emit()

    # --- text: editor on the canvas ---
    def edit_text(self, item=None, anchor=None):
        """Opens the editor: for existing text (item) or new text at point `anchor`."""
        self.finish_text(True)
        scene = self.scene()
        if item is not None:
            text, color, size = item.text(), item.color, item.geometry().size
            top_left = item.top_left()
            item.setVisible(False)  # while editing, the editor is shown instead
        else:
            text, color, size = "", scene.pen_style.color, scene.text_size
            top_left = anchor
        editor = TextEditor(self.viewport(), text, color, size * self.transform().m11())
        editor.committed.connect(lambda: self.finish_text(True))
        editor.cancelled.connect(lambda: self.finish_text(False))
        self._text_edit = SimpleNamespace(
            editor=editor, item=item, anchor=anchor, top_left=top_left, size=size
        )
        self._place_editor()
        editor.show()
        editor.setFocus()
        self.text_editing.emit()
        self.activity.emit()

    def editing_text_size(self) -> float | None:
        """Size of the text being typed, or None when no text is being typed."""
        return None if self._text_edit is None else self._text_edit.size

    def set_editor_text_size(self, size: float):
        """The text size was changed in the panel: the text being typed takes it."""
        st = self._text_edit
        if st is not None:
            st.size = size
            self._place_editor()

    def _place_editor(self):
        """The editor is tied to a point of the drawing, so it follows zoom and panning."""
        st = self._text_edit
        if st is None:
            return
        st.editor.set_pixel_size(st.size * self.transform().m11())
        st.editor.move(self.mapFromScene(st.top_left))

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        # Qt keeps the paper with its grid as a picture, shifts it and adds the new strip. The
        # dots lie between whole pixels, so at the seam a row of them was cut or doubled: a
        # thin line that stayed until the next zoom. So that picture is made anew.
        self.resetCachedContent()
        self._place_editor()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._whole_page:  # e.g. the window was just maximized: the paper fits again
            self.fit_page()
        self._place_editor()

    def finish_text(self, commit: bool):
        st, self._text_edit = self._text_edit, None
        if st is None:
            return
        self.text_editing.emit()
        self.activity.emit()
        text = st.editor.toPlainText().strip("\n")
        st.editor.finish()
        st.editor.hide()
        st.editor.deleteLater()
        scene = self.scene()
        if st.item is not None:
            st.item.setVisible(True)
            old_geom = st.item.geometry()
            resized = abs(old_geom.size - st.size) > 1e-9
            if commit and text.strip() and (text != st.item.text() or resized):
                scene.undo_stack.beginMacro(tr("Edit text"))
                if text != st.item.text():
                    scene.undo_stack.push(ChangeTextCommand(st.item, st.item.text(), text))
                if resized:  # the top-left corner stays where it was
                    c = TextItem.center_for_top_left(text, st.top_left, st.size)
                    new_geom = replace(old_geom, x=c.x(), y=c.y(), size=st.size)
                    scene.undo_stack.push(
                        TransformItemsCommand([st.item], [old_geom], [new_geom], tr("Text size"))
                    )
                scene.undo_stack.endMacro()
        elif commit and text.strip():
            center = TextItem.center_for_top_left(text, st.anchor, st.size)
            item = TextItem(text, center, scene.pen_style.color, st.size)
            scene.undo_stack.push(AddItemsCommand(scene, [item], tr("Add text")))
        self.setFocus()

    # --- zoom ---
    def fit_page(self):
        """The whole paper in the middle, as far out as zooming goes."""
        zoom = self.min_zoom()
        self.setTransform(QTransform.fromScale(zoom, zoom))
        self.centerOn(PAGE.center())
        self._whole_page = True
        self._zoom_changed()

    def min_zoom(self) -> float:
        """Zooming out stops when the whole paper just fits, with a thin margin around it:
        farther out only makes the drawing smaller, never more useful."""
        vp = self.viewport()
        fit = min(vp.width() / PAGE.width(), vp.height() / PAGE.height())
        return max(ZOOM_MIN, fit / ZOOM_OUT_ROOM)

    def wheelEvent(self, event):
        event.accept()
        turn = event.angleDelta().y()  # 120 = one click; many mice send several small parts
        if turn == 0:
            return  # only a sideways turn, or the start or end of a scroll
        turn = max(-WHEEL_MOST, min(WHEEL_MOST, turn))
        options = self.scene().options
        if options.wheel_reversed:
            turn = -turn
        factor = 1.15 ** (turn / 120 * options.wheel_speed)
        current = self.transform().m11()
        lowest = min(self.min_zoom(), current)  # (a very small window: no jump)
        factor = max(lowest / current, min(ZOOM_MAX / current, factor))
        self._zoom_at(event.position(), factor)
        self._whole_page = False
        self._zoom_changed()

    def _zoom_at(self, pos: QPointF, factor: float):
        """Zooms so that the drawing under `pos` (in the window) stays there. The place comes
        from the wheel event: what Qt remembers of the mouse is out of date after panning, and
        can be wrong with some mice and systems, and then the drawing jumped away."""
        bars = (self.horizontalScrollBar(), self.verticalScrollBar())

        def state():
            return (QPointF(pos), self.transform(), *(b.value() for b in bars))

        if self._zoom_anchor is None or self._zoom_anchor[0] != state():
            self._zoom_anchor = (state(), self.viewportTransform().inverted()[0].map(pos))
        point = self._zoom_anchor[1]  # kept while only the wheel turns: rounding never adds up
        usual = self.transformationAnchor()
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.scale(factor, factor)
        self.setTransformationAnchor(usual)
        away = self.viewportTransform().map(point) - pos
        bars[0].setValue(bars[0].value() + round(away.x()))
        bars[1].setValue(bars[1].value() + round(away.y()))
        self._zoom_anchor = (state(), point)

    def _zoom_changed(self):
        self._place_editor()
        self.scene().selection.queue_rebuild()  # the selection box keeps its gap on screen

    # --- pan: middle button, or space + left button ---
    def _start_pan(self, event):
        self._panning = True
        self._whole_page = False
        self._pan_last = event.position().toPoint()
        self.viewport().setCursor(Qt.ClosedHandCursor)

    def _end_pan(self):
        self._panning = False
        self.viewport().setCursor(Qt.OpenHandCursor if self._space else self.tool.cursor)

    # --- events ---
    def _tool_pos(self, event) -> QPointF:
        """The mouse point for the tool: kept on the paper for the drawing tools."""
        pos = self.mapToScene(event.position().toPoint())
        return on_paper(pos) if self.tool.on_paper else pos

    def mousePressEvent(self, event):
        self._mousePress(event)
        self._now(event)

    def _mousePress(self, event):
        if event.button() == Qt.MiddleButton or (event.button() == Qt.LeftButton and self._space):
            self._start_pan(event)
            return
        if self.tool.mouse_press(self, self._tool_pos(event), event):
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        self._mouseMove(event)
        self._now(event)

    def _mouseMove(self, event):
        if self._panning:
            pos = event.position().toPoint()
            delta = pos - self._pan_last
            self._pan_last = pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            return
        self.tool.mouse_move(self, self._tool_pos(event), event)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._mouseRelease(event)
        self._now(event)

    def _mouseRelease(self, event):
        if self._panning:
            self._end_pan()
            return
        if self.tool.mouse_release(self, self._tool_pos(event), event):
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self._mouseDoubleClick(event)
        self._now(event)

    def _mouseDoubleClick(self, event):
        if self.tool.mouse_double_click(self, self._tool_pos(event), event):
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):
        self._keyPress(event)
        self._now(event, MODIFIER_KEYS.get(event.key()), True)

    def _keyPress(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space = True
            self.viewport().setCursor(Qt.OpenHandCursor)
            return
        if self.tool.key_press(self, event):
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        self._keyRelease(event)
        self._now(event, MODIFIER_KEYS.get(event.key()), False)

    def _keyRelease(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space = False
            if not self._panning:
                self.viewport().setCursor(self.tool.cursor)
            return
        if self.tool.key_release(self, event):
            return
        super().keyReleaseEvent(event)
