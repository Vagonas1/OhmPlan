"""Drawing elements on the canvas."""

import math
from dataclasses import dataclass, replace
from itertools import pairwise

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainterPath,
    QPainterPathStroker,
    QPolygonF,
    QTransform,
)
from PySide6.QtWidgets import QGraphicsItem

from ohmplan.gui.style import SOLID, LineStyle
from ohmplan.io.symbol_library import MAX_TERMINALS

SELECTED_COLOR = QColor("#1a73e8")
CLICK_MARGIN_PX = 4.0  # a click this close to a line (in screen pixels) still picks it
MITER_LIMIT = 2.0  # Qt's default: a sharp corner reaches at most 2 pen widths out
S_CURVE_BULGE = 0.45  # how far the "S" line bulges (share of its length); more = wavier


def click_margin(item, width: float) -> float:
    """How far beside a line `width` wide a click still picks it (scene units). It is measured
    on screen, so lines close together can be picked one by one after zooming in. Zoomed far
    out it stops growing, so it never covers half the drawing."""
    most = max(5.0 - width / 2, 3.0)
    # (not the part's own scene(): asked before its symbol is on a page, PySide deletes the part)
    scene = item.topLevelItem().scene()
    views = scene.views() if scene is not None else []
    if not views:
        return most
    return min(most, CLICK_MARGIN_PX / max(views[0].transform().m11(), 1e-6))


def stroke_area(path: QPainterPath, width: float) -> QPainterPath:
    """The area covered by a line `width` wide along `path`."""
    stroker = QPainterPathStroker()
    stroker.setWidth(max(width, 0.1))
    return stroker.createStroke(path)


def map_line(line: QLineF, transform: QTransform) -> QLineF:
    """A line after a transform (scaling, rotation...)."""
    p1, p2 = transform.map(line.p1()), transform.map(line.p2())
    return QLineF(
        QPointF(round(p1.x(), 3), round(p1.y(), 3)),
        QPointF(round(p2.x(), 3), round(p2.y(), 3)),
    )


def draw_line(painter, line: QLineF, style: LineStyle):
    for pen, piece in style.line_strokes(line):
        painter.setPen(pen)
        painter.drawLine(piece)


def draw_circle(painter, center: QPointF, radius: float, style: LineStyle):
    painter.setBrush(Qt.NoBrush)
    if style.dash == SOLID:
        painter.setPen(style.pen())
        painter.drawEllipse(center, radius, radius)
        return
    path = QPainterPath()
    path.addEllipse(center, radius, radius)
    draw_path(painter, path, style)


class CirclePreview(QGraphicsItem):
    """Preview of a circle while drawing (like LinePreview: not part of the drawing, just see-through)."""

    def __init__(self):
        super().__init__()
        self._center = QPointF()
        self._radius = 0.0
        self._style = LineStyle()
        self.setOpacity(0.7)
        self.setZValue(1000)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def set(self, center: QPointF, radius: float, style: LineStyle):
        self.prepareGeometryChange()
        self._center, self._radius, self._style = QPointF(center), radius, style
        self.update()

    def boundingRect(self):
        m = self._radius + self._style.width / 2 + 2
        return QRectF(self._center.x() - m, self._center.y() - m, 2 * m, 2 * m)

    def shape(self):
        return QPainterPath()

    def paint(self, painter, option, widget=None):
        draw_circle(painter, self._center, self._radius, self._style)


class LinePreview(QGraphicsItem):
    """Preview of a line while drawing: looks like the final line, just see-through.
    It is not a WireItem, so it does not count as part of the drawing."""

    def __init__(self):
        super().__init__()
        self._line = QLineF()
        self._style = LineStyle()
        self.setOpacity(0.7)
        self.setZValue(1000)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def set(self, line: QLineF, style: LineStyle):
        self.prepareGeometryChange()
        self._line, self._style = QLineF(line), style
        self.update()

    def boundingRect(self):
        m = self._style.width / 2 + 2
        return QRectF(self._line.p1(), self._line.p2()).normalized().adjusted(-m, -m, m, m)

    def shape(self):
        return QPainterPath()

    def paint(self, painter, option, widget=None):
        draw_line(painter, self._line, self._style)


class WireItem(QGraphicsItem):
    """A straight line between two points. The handles for resizing and rotating
    are drawn by SelectionManager (selection.py), not by the line itself."""

    def __init__(self, p1: QPointF, p2: QPointF, style: LineStyle | None = None):
        super().__init__()
        self._line = QLineF(p1, p2)
        self._style = style or LineStyle()
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)

    # --- style ---
    @property
    def style(self) -> LineStyle:
        return self._style

    def set_style(self, style: LineStyle):
        self.prepareGeometryChange()
        self._style = style
        self.update()

    # --- shared API for moving/scaling/rotating (see SelectionManager) ---
    ANGLE_MOD = 180  # a line looks the same after turning it by 180°

    def geometry(self) -> QLineF:
        return self.line()

    def set_geometry(self, state: QLineF):
        self.set_line(state)

    @staticmethod
    def mapped_geometry(state: QLineF, transform: QTransform) -> QLineF:
        return map_line(state, transform)

    @staticmethod
    def abs_angle(state: QLineF) -> float:
        """Angle in degrees, counterclockwise."""
        return state.angle()

    def scene_bounds(self) -> QRectF:
        return QRectF(self._line.p1(), self._line.p2()).normalized()

    def tight_rect(self) -> QRectF:
        """Exact bounding box in item coordinates (no margins)."""
        return self.scene_bounds()

    # --- geometry ---
    def line(self) -> QLineF:
        return QLineF(self._line)

    def set_line(self, line: QLineF):
        self.prepareGeometryChange()
        self._line = QLineF(line)
        self.update()

    def set_endpoint(self, index: int, point: QPointF):
        line = QLineF(self._line)
        if index == 0:
            line.setP1(point)
        else:
            line.setP2(point)
        self.set_line(line)

    def boundingRect(self):
        m = self._style.width / 2 + 8
        return QRectF(self._line.p1(), self._line.p2()).normalized().adjusted(-m, -m, m, m)

    def shape(self):
        return self.area(click_margin(self, self._style.width))

    def area(self, margin: float = 0.0) -> QPainterPath:
        """What is drawn, and `margin` more on each side."""
        path = QPainterPath(self._line.p1())
        path.lineTo(self._line.p2())
        return stroke_area(path, self._style.width + 2 * margin)

    def paint(self, painter, option, widget=None):
        draw_line(painter, self._line, self._style)


@dataclass(frozen=True)
class CircleGeom:
    """Circle: center and radius (in scene units)."""

    x: float
    y: float
    r: float


class Fillable:
    """For closed shapes (circle, oval, rectangle): an optional fill color inside the outline.
    The fill belongs to the shape, so it moves, rotates and is copied together with it."""

    _fill: str | None = None

    @property
    def fill_color(self) -> str | None:
        return self._fill

    def set_fill(self, color: str | None):
        self.prepareGeometryChange()
        self._fill = color
        self.update()

    def outline_path(self) -> QPainterPath:
        raise NotImplementedError

    def _with_inside(self, stroke: QPainterPath) -> QPainterPath:
        """Click zone: the outline, plus the inside when the shape is filled."""
        if self._fill is None:
            return stroke
        return stroke.united(self.outline_path())

    def _paint_fill(self, painter):
        if self._fill is not None:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(self._fill))
            painter.drawPath(self.outline_path())


class CircleItem(Fillable, QGraphicsItem):
    """Circle (outline, optionally filled). Its style (color, width, type) works like a line's."""

    ANGLE_MOD = 360  # rotating a circle does not change its look, it only moves the center

    def __init__(
        self,
        center: QPointF,
        radius: float,
        style: LineStyle | None = None,
        fill: str | None = None,
    ):
        super().__init__()
        self._center = QPointF(center)
        self._radius = float(radius)
        self._style = style or LineStyle()
        self._fill = fill
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)

    @property
    def style(self) -> LineStyle:
        return self._style

    def set_style(self, style: LineStyle):
        self.prepareGeometryChange()
        self._style = style
        self.update()

    def geometry(self) -> CircleGeom:
        return CircleGeom(self._center.x(), self._center.y(), self._radius)

    def set_geometry(self, g: CircleGeom):
        self.prepareGeometryChange()
        self._center = QPointF(g.x, g.y)
        self._radius = g.r
        self.update()

    @staticmethod
    def mapped_geometry(g: CircleGeom, transform: QTransform) -> CircleGeom:
        c = transform.map(QPointF(g.x, g.y))
        det = transform.m11() * transform.m22() - transform.m12() * transform.m21()
        return CircleGeom(round(c.x(), 3), round(c.y(), 3), round(g.r * math.sqrt(abs(det)), 3))

    @staticmethod
    def abs_angle(g: CircleGeom) -> float:
        return 0.0

    def center(self) -> QPointF:
        return QPointF(self._center)

    def radius(self) -> float:
        return self._radius

    def scene_bounds(self) -> QRectF:
        r = self._radius
        return QRectF(self._center.x() - r, self._center.y() - r, 2 * r, 2 * r)

    def tight_rect(self) -> QRectF:
        return self.scene_bounds()

    def boundingRect(self):
        m = self._style.width / 2 + 8
        return self.scene_bounds().adjusted(-m, -m, m, m)

    def outline_path(self) -> QPainterPath:
        path = QPainterPath()
        path.addEllipse(self._center, self._radius, self._radius)
        return path

    def shape(self):
        return self.area(click_margin(self, self._style.width))

    def area(self, margin: float = 0.0) -> QPainterPath:
        """What is drawn, and `margin` more on each side."""
        return self._with_inside(stroke_area(self.outline_path(), self._style.width + 2 * margin))

    def paint(self, painter, option, widget=None):
        self._paint_fill(painter)
        draw_circle(painter, self._center, self._radius, self._style)


def semicircle_path(p1: QPointF, p2: QPointF) -> QPainterPath:
    """Half circle over the diameter p1–p2. The arc is on the left of the direction p1 -> p2
    (with p1 on the left and p2 on the right: the arc is on top, like a dome)."""
    center = (p1 + p2) / 2
    r = QLineF(center, p1).length()
    path = QPainterPath(p1)
    if r > 0:
        start = QLineF(center, p1).angle()  # degrees, counterclockwise (like arcTo)
        path.arcTo(QRectF(center.x() - r, center.y() - r, 2 * r, 2 * r), start, -180)
    return path


def semicircle_ends(center: QPointF, r: float, apex_angle: float) -> tuple[QPointF, QPointF]:
    """Diameter ends of a half circle with center `center` and radius `r`, whose arc top
    points in the direction `apex_angle` (degrees, counterclockwise)."""
    a = math.radians(apex_angle)
    ux, uy = math.cos(a), -math.sin(a)  # direction of the arc top in the scene (y grows down)
    dx, dy = -uy, ux  # direction p1 -> p2: the arc top is on its left
    p1 = QPointF(round(center.x() - r * dx, 3), round(center.y() - r * dy, 3))
    p2 = QPointF(round(center.x() + r * dx, 3), round(center.y() + r * dy, 3))
    return p1, p2


class SemicirclePreview(QGraphicsItem):
    """Preview of a half circle while drawing."""

    def __init__(self):
        super().__init__()
        self._path = QPainterPath()
        self._style = LineStyle()
        self.setOpacity(0.7)
        self.setZValue(1000)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def set(self, p1: QPointF, p2: QPointF, style: LineStyle):
        self.prepareGeometryChange()
        self._path, self._style = semicircle_path(p1, p2), style
        self.update()

    def boundingRect(self):
        m = self._style.width / 2 + 2
        return self._path.boundingRect().adjusted(-m, -m, m, m)

    def shape(self):
        return QPainterPath()

    def paint(self, painter, option, widget=None):
        draw_path(painter, self._path, self._style)


@dataclass(frozen=True)
class SemicircleGeom:
    """Half circle: diameter ends (x1, y1) and (x2, y2). The arc is left of the direction 1 -> 2."""

    x1: float
    y1: float
    x2: float
    y2: float


class SemicircleItem(QGraphicsItem):
    """Half circle (only the arc, no diameter and no fill). Its style (color, width, type)
    works like a line's. It is stored by its diameter ends, so it moves, scales and
    rotates like a line."""

    ANGLE_MOD = 360

    def __init__(self, p1: QPointF, p2: QPointF, style: LineStyle | None = None):
        super().__init__()
        self._style = style or LineStyle()
        self._geom = SemicircleGeom(0.0, 0.0, 0.0, 0.0)
        self._path = QPainterPath()
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.set_geometry(SemicircleGeom(p1.x(), p1.y(), p2.x(), p2.y()))

    @property
    def style(self) -> LineStyle:
        return self._style

    def set_style(self, style: LineStyle):
        self.prepareGeometryChange()
        self._style = style
        self.update()

    def geometry(self) -> SemicircleGeom:
        return self._geom

    def set_geometry(self, g: SemicircleGeom):
        self.prepareGeometryChange()
        self._geom = g
        self._path = semicircle_path(QPointF(g.x1, g.y1), QPointF(g.x2, g.y2))
        self.update()

    @staticmethod
    def mapped_geometry(g: SemicircleGeom, transform: QTransform) -> SemicircleGeom:
        p1 = transform.map(QPointF(g.x1, g.y1))
        p2 = transform.map(QPointF(g.x2, g.y2))
        det = transform.m11() * transform.m22() - transform.m12() * transform.m21()
        if det < 0:  # mirrored: the arc would switch sides, so the ends are swapped
            p1, p2 = p2, p1
        return SemicircleGeom(
            round(p1.x(), 3), round(p1.y(), 3), round(p2.x(), 3), round(p2.y(), 3)
        )

    @staticmethod
    def abs_angle(g: SemicircleGeom) -> float:
        """Direction of the arc top in degrees, counterclockwise."""
        return (QLineF(g.x1, g.y1, g.x2, g.y2).angle() + 90) % 360

    def ends(self) -> tuple[QPointF, QPointF]:
        g = self._geom
        return QPointF(g.x1, g.y1), QPointF(g.x2, g.y2)

    def center(self) -> QPointF:
        p1, p2 = self.ends()
        return (p1 + p2) / 2

    def radius(self) -> float:
        p1, p2 = self.ends()
        return QLineF(p1, p2).length() / 2

    def path(self) -> QPainterPath:
        return QPainterPath(self._path)

    def scene_bounds(self) -> QRectF:
        return self._path.boundingRect()

    def tight_rect(self) -> QRectF:
        return self.scene_bounds()

    def boundingRect(self):
        m = self._style.width / 2 + 8
        return self._path.boundingRect().adjusted(-m, -m, m, m)

    def shape(self):
        return self.area(click_margin(self, self._style.width))

    def area(self, margin: float = 0.0) -> QPainterPath:
        """What is drawn, and `margin` more on each side."""
        return stroke_area(self._path, self._style.width + 2 * margin)

    def paint(self, painter, option, widget=None):
        draw_path(painter, self._path, self._style)


def s_curve(p1: QPointF, p2: QPointF) -> tuple[tuple[float, float], ...]:
    """Control points of an "S" line (one sine period, like the ~ sign) from p1 to p2:
    it first goes to the left of the drawing direction, then to the right."""
    dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux  # "up" relative to the drawing direction
    h = S_CURVE_BULGE * length
    pts = (
        (p1.x(), p1.y()),
        (p1.x() + ux * length * 0.3 + nx * h, p1.y() + uy * length * 0.3 + ny * h),
        (p2.x() - ux * length * 0.3 - nx * h, p2.y() - uy * length * 0.3 - ny * h),
        (p2.x(), p2.y()),
    )
    return tuple((round(x, 3), round(y, 3)) for x, y in pts)


def curve_path(pts) -> QPainterPath:
    path = QPainterPath(QPointF(*pts[0]))
    path.cubicTo(QPointF(*pts[1]), QPointF(*pts[2]), QPointF(*pts[3]))
    return path


def draw_path(painter, path: QPainterPath, style: LineStyle):
    painter.setBrush(Qt.NoBrush)
    for pen, piece in style.path_strokes(path):
        painter.setPen(pen)
        painter.drawPath(piece)


def rect_corners(p1: QPointF, p2: QPointF) -> tuple[tuple[float, float], ...]:
    """The 4 corners of an upright rectangle with opposite corners p1 and p2,
    clockwise from the top left."""
    left, right = sorted((p1.x(), p2.x()))
    top, bottom = sorted((p1.y(), p2.y()))
    pts = ((left, top), (right, top), (right, bottom), (left, bottom))
    return tuple((round(x, 3), round(y, 3)) for x, y in pts)


def rect_path(pts) -> QPainterPath:
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    path.closeSubpath()
    return path


def draw_closed(painter, path: QPainterPath, style: LineStyle):
    """Like draw_path, but with sharp corners (a rectangle should not look rounded)."""
    painter.setBrush(Qt.NoBrush)
    for pen, piece in style.path_strokes(path):
        pen.setJoinStyle(Qt.MiterJoin)
        painter.setPen(pen)
        painter.drawPath(piece)


class RectPreview(QGraphicsItem):
    """Preview of a rectangle while drawing."""

    make_path = staticmethod(rect_path)

    def __init__(self):
        super().__init__()
        self._path = QPainterPath()
        self._style = LineStyle()
        self.setOpacity(0.7)
        self.setZValue(1000)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def set(self, pts, style: LineStyle):
        self.prepareGeometryChange()
        self._path, self._style = self.make_path(pts), style
        self.update()

    def boundingRect(self):
        m = MITER_LIMIT * self._style.width + 2  # sharp corners reach out (see RectItem)
        return self._path.boundingRect().adjusted(-m, -m, m, m)

    def shape(self):
        return QPainterPath()

    def paint(self, painter, option, widget=None):
        draw_closed(painter, self._path, self._style)


@dataclass(frozen=True)
class RectGeom:
    """Rectangle: its 4 corners in order (x, y). After rotating it is still 4 corners."""

    pts: tuple


class RectItem(Fillable, QGraphicsItem):
    """Rectangle or square (outline, optionally filled). Its style (color, width, type) works
    like a line's. It is stored by its 4 corners, so it can be moved, scaled and rotated."""

    KIND = "rect"
    ANGLE_MOD = 90  # a rectangle turned by 90° looks like a rectangle again
    OPEN = False  # an open shape (X, half ellipse) has no inside: it cannot be filled
    make_path = staticmethod(rect_path)

    def __init__(self, pts, style: LineStyle | None = None, fill: str | None = None):
        super().__init__()
        self._style = style or LineStyle()
        self._fill = None if self.OPEN else fill
        self._pts = ()
        self._path = QPainterPath()
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.set_geometry(RectGeom(tuple((float(x), float(y)) for x, y in pts)))

    @property
    def style(self) -> LineStyle:
        return self._style

    def set_style(self, style: LineStyle):
        self.prepareGeometryChange()
        self._style = style
        self.update()

    def geometry(self) -> RectGeom:
        return RectGeom(self._pts)

    def set_geometry(self, g: RectGeom):
        self.prepareGeometryChange()
        self._pts = tuple(g.pts)
        self._path = self.make_path(self._pts)
        self.update()

    @staticmethod
    def mapped_geometry(g: RectGeom, transform: QTransform) -> RectGeom:
        out = []
        for x, y in g.pts:
            p = transform.map(QPointF(x, y))
            out.append((round(p.x(), 3), round(p.y(), 3)))
        return RectGeom(tuple(out))

    @staticmethod
    def abs_angle(g: RectGeom) -> float:
        """Angle of the first side, counterclockwise."""
        return QLineF(QPointF(*g.pts[0]), QPointF(*g.pts[1])).angle()

    def corners(self) -> tuple:
        return self._pts

    def path(self) -> QPainterPath:
        return QPainterPath(self._path)

    def outline_path(self) -> QPainterPath:
        return QPainterPath(self._path)

    def scene_bounds(self) -> QRectF:
        return self._path.boundingRect()

    def tight_rect(self) -> QRectF:
        return self.scene_bounds()

    def boundingRect(self):
        # Sharp (mitered) corners reach up to 2 pen widths out. The area must cover all of
        # it, or a moving triangle or diamond leaves traces behind.
        m = MITER_LIMIT * self._style.width + 8
        return self._path.boundingRect().adjusted(-m, -m, m, m)

    def shape(self):
        return self.area(click_margin(self, self._style.width))

    def area(self, margin: float = 0.0) -> QPainterPath:
        """What is drawn, and `margin` more on each side."""
        return self._with_inside(stroke_area(self._path, self._style.width + 2 * margin))

    def paint(self, painter, option, widget=None):
        self._paint_fill(painter)
        draw_closed(painter, self._path, self._style)


def ellipse_path(pts) -> QPainterPath:
    """The oval that fits inside the 4 corners (also after rotating or slanting them)."""
    (x0, y0), (x1, y1), _, (x3, y3) = pts
    unit = QPainterPath()
    unit.addEllipse(QRectF(0, 0, 1, 1))
    # maps the unit square onto the box: (0,0) -> corner 0, (1,0) -> corner 1, (0,1) -> corner 3
    box = QTransform(x1 - x0, y1 - y0, x3 - x0, y3 - y0, x0, y0)
    return box.map(unit)


class EllipsePreview(RectPreview):
    """Preview of a circle or oval while drawing."""

    make_path = staticmethod(ellipse_path)


class EllipseItem(RectItem):
    """Circle or oval (outline only, no fill), drawn inside the box of its 4 corners.
    Its style works like a line's; it moves, scales and rotates like a rectangle."""

    KIND = "ellipse"
    ANGLE_MOD = 180  # an oval turned by 180° looks the same
    make_path = staticmethod(ellipse_path)


def _box_polygon(unit):
    """A path function: the polygon `unit` (points in a 1×1 square) fitted into the 4 corners."""

    def make(pts) -> QPainterPath:
        (x0, y0), (x1, y1), _, (x3, y3) = pts
        box = QTransform(x1 - x0, y1 - y0, x3 - x0, y3 - y0, x0, y0)
        path = QPainterPath(box.map(QPointF(*unit[0])))
        for u in unit[1:]:
            path.lineTo(box.map(QPointF(*u)))
        path.closeSubpath()
        return path

    return make


class TriangleItem(RectItem):
    """Triangle pointing up, fitted in its box (rotate it to point another way)."""

    KIND = "triangle"
    ANGLE_MOD = 360
    make_path = staticmethod(_box_polygon(((0.5, 0), (1, 1), (0, 1))))


class DiamondItem(RectItem):
    """Diamond (a square standing on a corner), fitted in its box."""

    KIND = "diamond"
    ANGLE_MOD = 180
    make_path = staticmethod(_box_polygon(((0.5, 0), (1, 0.5), (0.5, 1), (0, 0.5))))


class HexagonItem(RectItem):
    """Hexagon with flat top and bottom, fitted in its box."""

    KIND = "hexagon"
    ANGLE_MOD = 180
    make_path = staticmethod(
        _box_polygon(((0.25, 0), (0.75, 0), (1, 0.5), (0.75, 1), (0.25, 1), (0, 0.5)))
    )


def cross_path(pts) -> QPainterPath:
    """The two diagonals of the box: an X."""
    a, b, c, d = (QPointF(x, y) for x, y in pts)
    path = QPainterPath(a)
    path.lineTo(c)
    path.moveTo(b)
    path.lineTo(d)
    return path


class CrossItem(RectItem):
    """An X: the two diagonals of its box. It is not closed, so it cannot be filled."""

    KIND = "cross"
    ANGLE_MOD = 180
    OPEN = True
    make_path = staticmethod(cross_path)

    def set_fill(self, color):
        pass  # an X has no inside

    def outline_path(self) -> QPainterPath:
        return QPainterPath()  # no inside: nothing to fill, not a closed area for the bucket


def half_ellipse_path(pts) -> QPainterPath:
    """The upper half of an oval, filling its box: from the bottom left corner up to the
    middle of the top side and down to the bottom right corner. The bottom stays open."""
    (x0, y0), (x1, y1), _, (x3, y3) = pts
    unit = QPainterPath(QPointF(0, 1))
    unit.arcTo(QRectF(0, 0, 1, 2), 180, -180)
    box = QTransform(x1 - x0, y1 - y0, x3 - x0, y3 - y0, x0, y0)
    return box.map(unit)


class HalfEllipseItem(CrossItem):
    """Half of an oval: stretch it to any width and height with its handles, unlike the
    half circle. Open like the X, so it has no fill."""

    KIND = "halfellipse"
    ANGLE_MOD = 360
    make_path = staticmethod(half_ellipse_path)


BOX_SHAPES = {
    cls.KIND: cls
    for cls in (
        RectItem,
        EllipseItem,
        TriangleItem,
        DiamondItem,
        HexagonItem,
        CrossItem,
        HalfEllipseItem,
    )
}


ARROW_HEAD_BASE = 10.0  # scene units (2.5 mm)...
ARROW_HEAD_PER_WIDTH = 2.0  # ...plus this many times the line width


def arrow_head_size(width: float) -> float:
    """Length of a new arrow's head for a line width (scene units). It depends only on the
    width, not on how long the arrow is: 0.25 mm line -> 3 mm, 0.5 -> 3.5, 1 -> 4.5, 2 -> 6.5
    mm. Resizing the arrow afterwards scales its head with it (see ArrowItem)."""
    return ARROW_HEAD_BASE + ARROW_HEAD_PER_WIDTH * width


def arrow_head(line: QLineF, width: float, scale: float = 1.0) -> QPainterPath:
    """Filled arrowhead at the end (p2) of the line: the usual size for the line width,
    times `scale` (an arrow that was made bigger or smaller)."""
    length = line.length()
    if length < 1e-6:
        return QPainterPath()
    size = arrow_head_size(width) * scale
    ux, uy = line.dx() / length, line.dy() / length
    tip = line.p2()
    base = QPointF(tip.x() - ux * size, tip.y() - uy * size)
    half = size * 0.4
    path = QPainterPath(tip)
    path.lineTo(base.x() - uy * half, base.y() + ux * half)
    path.lineTo(base.x() + uy * half, base.y() - ux * half)
    path.closeSubpath()
    return path


@dataclass(frozen=True)
class ArrowGeom:
    """An arrow: its line (the head is at p2) and how big its head is compared with the
    usual size for its line width (1 = usual; resizing the arrow changes it)."""

    line: QLineF
    head: float = 1.0


class ArrowItem(WireItem):
    """A straight line with an arrowhead at its end. Never merged with plain lines.
    Resized like a shape (box handles): the head grows and shrinks with it."""

    KIND = "arrow"
    ANGLE_MOD = 360  # turned by 180° it points the other way

    def __init__(self, p1: QPointF, p2: QPointF, style: LineStyle | None = None, head=1.0):
        super().__init__(p1, p2, style)
        self._head = float(head)

    @property
    def head_scale(self) -> float:
        return self._head

    def _head_path(self) -> QPainterPath:
        return arrow_head(self._line, self._style.width, self._head)

    def geometry(self) -> ArrowGeom:
        return ArrowGeom(self.line(), self._head)

    def set_geometry(self, g: ArrowGeom):
        self.prepareGeometryChange()
        self._head = g.head
        self.set_line(g.line)

    @staticmethod
    def mapped_geometry(g: ArrowGeom, transform: QTransform) -> ArrowGeom:
        """The line is mapped; the head grows or shrinks with the area (turning and mirroring
        keep its size, a stretch in one direction scales it by the square root)."""
        factor = math.sqrt(
            abs(transform.m11() * transform.m22() - transform.m12() * transform.m21())
        )
        return ArrowGeom(map_line(g.line, transform), round(g.head * factor, 4))

    @staticmethod
    def abs_angle(g: ArrowGeom) -> float:
        return g.line.angle()

    def scene_bounds(self) -> QRectF:
        """The line and its head: the resize box goes around both."""
        return super().scene_bounds().united(self._head_path().boundingRect())

    def _shaft(self) -> QLineF:
        """The line without the part under the head, so a wide line does not poke out."""
        head = self._head_path()
        if head.isEmpty():
            return QLineF(self._line)
        size = QLineF(self._line.p2(), head.pointAtPercent(0.5)).length()
        line = QLineF(self._line)
        line.setLength(max(0.0, line.length() - size * 0.5))
        return line

    def boundingRect(self):
        m = max(self._style.width / 2, 8) + 8
        rect = QRectF(self._line.p1(), self._line.p2()).normalized().adjusted(-m, -m, m, m)
        head = self._head_path().boundingRect()
        g = self._style.width / 2 + 8
        return rect.united(head.adjusted(-g, -g, g, g))  # a short arrow: the head reaches back

    def area(self, margin: float = 0.0) -> QPainterPath:
        return super().area(margin).united(self._head_path())

    def paint(self, painter, option, widget=None):
        head = self._head_path()
        draw_line(painter, self._shaft(), self._style)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self._style.color))
        painter.drawPath(head)


class CurvePreview(QGraphicsItem):
    """Preview of a curve while drawing (or of any line given as a path: set_path)."""

    def __init__(self):
        super().__init__()
        self._path = QPainterPath()
        self._style = LineStyle()
        self.setOpacity(0.7)
        self.setZValue(1000)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def set(self, pts, style: LineStyle):
        self.set_path(curve_path(pts), style)

    def set_path(self, path: QPainterPath, style: LineStyle):
        self.prepareGeometryChange()
        self._path, self._style = path, style
        self.update()

    def boundingRect(self):
        m = self._style.width / 2 + 2
        return self._path.controlPointRect().adjusted(-m, -m, m, m)

    def shape(self):
        return QPainterPath()

    def paint(self, painter, option, widget=None):
        draw_path(painter, self._path, self._style)


@dataclass(frozen=True)
class CurveGeom:
    """Cubic Bézier curve: start, two control points, end."""

    pts: tuple


class CurveItem(QGraphicsItem):
    """Curved line ("S" line, e.g. the ~ sign for alternating current).
    Its style (color, width, type) works like a line's."""

    KIND = "curve"
    ANGLE_MOD = 360
    make_path = staticmethod(curve_path)

    def __init__(self, pts, style: LineStyle | None = None):
        super().__init__()
        self._pts = tuple((float(x), float(y)) for x, y in pts)
        self._path = self.make_path(self._pts)
        self._style = style or LineStyle()
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)

    @property
    def style(self) -> LineStyle:
        return self._style

    def set_style(self, style: LineStyle):
        self.prepareGeometryChange()
        self._style = style
        self.update()

    def geometry(self) -> CurveGeom:
        return CurveGeom(self._pts)

    def set_geometry(self, g: CurveGeom):
        self.prepareGeometryChange()
        self._pts = tuple(g.pts)
        self._path = self.make_path(self._pts)
        self.update()

    @staticmethod
    def mapped_geometry(g: CurveGeom, transform: QTransform) -> CurveGeom:
        out = []
        for x, y in g.pts:
            p = transform.map(QPointF(x, y))
            out.append((round(p.x(), 3), round(p.y(), 3)))
        return CurveGeom(tuple(out))

    @staticmethod
    def abs_angle(g: CurveGeom) -> float:
        """Angle from start to end, counterclockwise."""
        return QLineF(QPointF(*g.pts[0]), QPointF(*g.pts[3])).angle()

    def scene_bounds(self) -> QRectF:
        return self._path.boundingRect()

    def tight_rect(self) -> QRectF:
        return self.scene_bounds()

    def boundingRect(self):
        m = self._style.width / 2 + 8
        return self._path.controlPointRect().adjusted(-m, -m, m, m)

    def curve(self) -> QPainterPath:
        return QPainterPath(self._path)

    def shape(self):
        return self.area(click_margin(self, self._style.width))

    def area(self, margin: float = 0.0) -> QPainterPath:
        """What is drawn, and `margin` more on each side."""
        return stroke_area(self._path, self._style.width + 2 * margin)

    def paint(self, painter, option, widget=None):
        draw_path(painter, self._path, self._style)


@dataclass(frozen=True)
class ArcGeom:
    """Part of a circle or oval: the 4 corners of the box of the whole circle (like an
    ellipse), and where the arc starts and how far it goes (degrees, counterclockwise, 0 =
    the right side of the box), measured on the circle before any stretching."""

    pts: tuple
    start: float
    span: float


def arc_path(g: ArcGeom) -> QPainterPath:
    (x0, y0), (x1, y1), _, (x3, y3) = g.pts
    unit = QPainterPath()
    unit.arcMoveTo(QRectF(0, 0, 1, 1), g.start)
    unit.arcTo(QRectF(0, 0, 1, 1), g.start, g.span)
    box = QTransform(x1 - x0, y1 - y0, x3 - x0, y3 - y0, x0, y0)
    return box.map(unit)


def circle_box(center: QPointF, r: float) -> tuple:
    """The 4 corners of the square around a circle, clockwise from the top left."""
    cx, cy = center.x(), center.y()
    pts = ((cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r))
    return tuple((round(x, 3), round(y, 3)) for x, y in pts)


class ArcItem(CurveItem):
    """An arc: part of a circle (Arc tool: center, start, end), e.g. a door swing. Stretch it
    with the handles and it becomes part of an oval; it turns and mirrors like any element."""

    KIND = "arc"

    def __init__(self, geom: ArcGeom, style: LineStyle | None = None):
        QGraphicsItem.__init__(self)
        self._style = style or LineStyle()
        self._geom = geom
        self._pts = geom.pts
        self._path = arc_path(geom)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)

    def geometry(self) -> ArcGeom:
        return self._geom

    def set_geometry(self, g: ArcGeom):
        self.prepareGeometryChange()
        self._geom, self._pts = g, g.pts
        self._path = arc_path(g)
        self.update()

    @staticmethod
    def mapped_geometry(g: ArcGeom, transform: QTransform) -> ArcGeom:
        pts = []
        for x, y in g.pts:
            p = transform.map(QPointF(x, y))
            pts.append((round(p.x(), 3), round(p.y(), 3)))
        return ArcGeom(tuple(pts), g.start, g.span)

    @staticmethod
    def abs_angle(g: ArcGeom) -> float:
        return QLineF(QPointF(*g.pts[0]), QPointF(*g.pts[1])).angle()


@dataclass(frozen=True)
class FillGeom:
    """Filled area: list of polygons (outer edge and any holes), points (x, y).
    `centered`: the edge lies on the middle of the lines around it, so the lines hide it
    (bucket fills since this was added). Otherwise (older fills) it lies a little inside
    the lines, and a strip is drawn around it to reach under them."""

    polys: tuple
    centered: bool = False


FILL_Z = -5  # the fill is below the lines
FILL_OVERLAP = 2.0  # the fill reaches a little under the lines, so no white gaps show at the edge


class FillItem(QGraphicsItem):
    """Filled closed area (Fill tool). Made from polygons taken from the drawing when
    filling; afterwards it moves and scales like any other element."""

    ANGLE_MOD = 360

    def __init__(self, polys, color: str = "#d93025", centered: bool = False):
        super().__init__()
        self._color = color
        self._polys = ()
        self._path = QPainterPath()
        self._edge = QPainterPath()
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setZValue(FILL_Z)
        polys = tuple(tuple(tuple(p) for p in poly) for poly in polys)
        self.set_geometry(FillGeom(polys, centered))

    @property
    def color(self) -> str:
        return self._color

    def set_color(self, color: str):
        self._color = color
        self.update()

    def geometry(self) -> FillGeom:
        return FillGeom(self._polys, self._centered)

    def set_geometry(self, g: FillGeom):
        self.prepareGeometryChange()
        self._polys = g.polys
        self._centered = g.centered
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)  # holes inside stay unfilled
        for poly in g.polys:
            path.addPolygon(QPolygonF([QPointF(x, y) for x, y in poly]))
            path.closeSubpath()
        self._path = path
        # The strip that reaches under the lines, made once here, not on every repaint.
        # Square corners: rounded ones on a long stepped edge made panning stutter.
        if g.centered:
            self._edge = QPainterPath()  # the lines already cover its edge
        else:
            stroker = QPainterPathStroker()
            stroker.setWidth(FILL_OVERLAP)
            stroker.setJoinStyle(Qt.MiterJoin)
            self._edge = stroker.createStroke(path)
        self.update()

    @staticmethod
    def mapped_geometry(g: FillGeom, transform: QTransform) -> FillGeom:
        polys = []
        for poly in g.polys:
            pts = []
            for x, y in poly:
                p = transform.map(QPointF(x, y))
                pts.append((round(p.x(), 3), round(p.y(), 3)))
            polys.append(tuple(pts))
        return FillGeom(tuple(polys), g.centered)

    @staticmethod
    def abs_angle(g: FillGeom) -> float:
        return 0.0

    def scene_bounds(self) -> QRectF:
        return self._path.boundingRect()

    def tight_rect(self) -> QRectF:
        return self.scene_bounds()

    def boundingRect(self):
        m = FILL_OVERLAP + 6
        return self._path.boundingRect().adjusted(-m, -m, m, m)

    def shape(self):
        return QPainterPath(self._path)

    def paint(self, painter, option, widget=None):
        color = QColor(self._color)
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawPath(self._path)
        painter.drawPath(self._edge)


FONT_PX = 100  # text is built as a path at this size, then scaled (same on every system)
DEFAULT_TEXT_SIZE = 14.0  # line height in scene units (3.5 mm, a usual size on drawings)


def turned_angle(angle: float, transform: QTransform) -> float:
    """The angle (degrees, clockwise as in Qt) of something turned by `angle` after
    `transform`. A mirroring transform reverses the direction of turning: mirror = the
    left-right flip followed by a turn, and a flip turns angles the other way."""
    det = transform.m11() * transform.m22() - transform.m12() * transform.m21()
    if det >= 0:
        return angle + math.degrees(math.atan2(transform.m12(), transform.m11()))
    turn = math.degrees(math.atan2(-transform.m12(), -transform.m11()))  # flip, then turn
    return turn - angle


def _upright(angle: float) -> bool:
    """Text at this angle reads left to right (not upside down)."""
    return (angle + 90) % 360 < 180


@dataclass(frozen=True)
class TextGeom:
    """Text position: center, angle (clockwise, as in Qt) and size."""

    x: float
    y: float
    angle: float = 0.0
    size: float = DEFAULT_TEXT_SIZE


class TextItem(QGraphicsItem):
    """Text on the canvas (several lines are possible). Drawn as a vector path, so it
    is sharp at any zoom, and can be freely scaled and rotated."""

    ANGLE_MOD = 360

    def __init__(self, text: str, center: QPointF, color: str = "#1a1a1a", size=DEFAULT_TEXT_SIZE):
        super().__init__()
        self._color = color
        self._text = ""
        self._path = QPainterPath()
        self._rect = QRectF()
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.set_text(text)
        self.set_geometry(TextGeom(center.x(), center.y(), 0.0, size))

    # --- content ---
    def text(self) -> str:
        return self._text

    def set_text(self, text: str):
        self.prepareGeometryChange()
        self._text = text
        font = QFont()
        font.setPixelSize(FONT_PX)
        fm = QFontMetricsF(font)
        lines = text.split("\n")
        width = max(fm.horizontalAdvance(line) for line in lines)
        height = fm.lineSpacing() * len(lines)
        path = QPainterPath()
        for i, line in enumerate(lines):
            path.addText(0, i * fm.lineSpacing() + fm.ascent(), font, line)
        path.translate(-width / 2, -height / 2)  # the origin is the middle of the text
        self._path = path
        self._rect = QRectF(-width / 2, -height / 2, width, height)
        self.update()

    @property
    def color(self) -> str:
        return self._color

    def set_color(self, color: str):
        self._color = color
        self.update()

    # --- shared API for moving/scaling/rotating ---
    def geometry(self) -> TextGeom:
        size = round(self.scale() * FONT_PX, 6)  # no float noise (14.000000000000002)
        return TextGeom(self.pos().x(), self.pos().y(), self.rotation(), size)

    def set_geometry(self, g: TextGeom):
        self.setPos(g.x, g.y)
        self.setRotation(g.angle)
        self.setScale(g.size / FONT_PX)

    @staticmethod
    def mapped_geometry(g: TextGeom, transform: QTransform) -> TextGeom:
        c = transform.map(QPointF(g.x, g.y))
        det = transform.m11() * transform.m22() - transform.m12() * transform.m21()
        angle = turned_angle(g.angle, transform)
        if det < 0 and _upright(g.angle) and not _upright(angle):
            # mirrored: the text moves and keeps its slant, but its letters are never drawn
            # backwards or upside down
            angle = (angle + 180) % 360
        return TextGeom(
            round(c.x(), 3),
            round(c.y(), 3),
            round(angle, 3) % 360,
            round(g.size * math.sqrt(abs(det)), 3),
        )

    @staticmethod
    def abs_angle(g: TextGeom) -> float:
        """Angle in degrees, counterclockwise."""
        return (-g.angle) % 360

    def scene_bounds(self) -> QRectF:
        return self.sceneBoundingRect()

    def tight_rect(self) -> QRectF:
        """Exact bounding box in item coordinates (no margins)."""
        return QRectF(self._rect)

    def top_left(self) -> QPointF:
        """Top-left corner of the text in the scene (when not rotated)."""
        return self.mapToScene(self._rect.topLeft())

    @staticmethod
    def center_for_top_left(text: str, top_left: QPointF, size=DEFAULT_TEXT_SIZE) -> QPointF:
        probe = TextItem(text, QPointF(0, 0), size=size)
        s = size / FONT_PX
        return QPointF(top_left.x() - probe._rect.left() * s, top_left.y() - probe._rect.top() * s)

    # --- Qt ---
    def boundingRect(self):
        return self._rect.adjusted(-4, -4, 4, 4)

    def shape(self):
        path = QPainterPath()
        path.addRect(self._rect)  # click anywhere inside the text box
        return path

    def paint(self, painter, option, widget=None):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self._color))
        painter.drawPath(self._path)


DOT_RADIUS = 3.2  # scene units: a dot 1.6 mm across, about 3 times a 0.5 mm line
DOT_MIN_RADIUS = 0.5  # a dot never shrinks to nothing
DOT_Z = 5  # dots are above the lines they join, so a click on a dot picks the dot


@dataclass(frozen=True)
class DotGeom:
    """Connection dot: its center and radius."""

    x: float
    y: float
    r: float = DOT_RADIUS


class DotItem(QGraphicsItem):
    """A filled dot where lines are connected. New dots are DOT_RADIUS; resizing with the
    selection handles makes it bigger or smaller, like a circle. It has only a color."""

    ANGLE_MOD = 360
    KIND = "dot"

    def __init__(self, center: QPointF, color: str = "#1a1a1a", radius: float = DOT_RADIUS):
        super().__init__()
        self._center = QPointF(center)
        self._color = color
        self._radius = float(radius)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setZValue(DOT_Z)

    @property
    def color(self) -> str:
        return self._color

    def set_color(self, color: str):
        self._color = color
        self.update()

    def radius(self) -> float:
        return self._radius

    def center(self) -> QPointF:
        return QPointF(self._center)

    def geometry(self) -> DotGeom:
        return DotGeom(self._center.x(), self._center.y(), self._radius)

    def set_geometry(self, g: DotGeom):
        self.prepareGeometryChange()
        self._center = QPointF(g.x, g.y)
        self._radius = g.r
        self.update()

    @staticmethod
    def mapped_geometry(g: DotGeom, transform: QTransform) -> DotGeom:
        c = transform.map(QPointF(g.x, g.y))
        det = transform.m11() * transform.m22() - transform.m12() * transform.m21()
        r = max(DOT_MIN_RADIUS, g.r * math.sqrt(abs(det)))  # stretched one way: in between
        return DotGeom(round(c.x(), 3), round(c.y(), 3), round(r, 3))

    @staticmethod
    def abs_angle(g: DotGeom) -> float:
        return 0.0

    def scene_bounds(self) -> QRectF:
        r = self._radius
        return QRectF(self._center.x() - r, self._center.y() - r, 2 * r, 2 * r)

    def tight_rect(self) -> QRectF:
        return self.scene_bounds()

    def boundingRect(self):
        return self.scene_bounds().adjusted(-8, -8, 8, 8)

    def shape(self):
        path = QPainterPath()
        r = self._radius + click_margin(self, 2 * self._radius)  # small: easy to click anyway
        path.addEllipse(self._center, r, r)
        return path

    def paint(self, painter, option, widget=None):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self._color))
        painter.drawEllipse(self._center, self._radius, self._radius)


def _style_from(d: dict) -> LineStyle:
    return LineStyle(
        d["color"], d["width"], d["dash"], d["color2"], d.get("dash_on"), d.get("dash_off")
    )


def item_from_dict(d: dict):
    """Makes a line, circle, text... from a (validated) element record."""
    if d["type"] == "curve":
        style = _style_from(d)
        return CurveItem(d["p"], style)
    if d["type"] == "arc":
        style = _style_from(d)
        pts = tuple((float(x), float(y)) for x, y in d["p"])
        return ArcItem(ArcGeom(pts, float(d["start"]), float(d["span"])), style)
    if d["type"] == "fill":
        return FillItem(d["polys"], d["color"], d.get("edge") == "center")
    if d["type"] == "dot":
        return DotItem(QPointF(*d["c"]), d["color"], d.get("r", DOT_RADIUS))
    if d["type"] == "circle":
        style = _style_from(d)
        return CircleItem(QPointF(*d["c"]), d["r"], style, d.get("fill"))
    if d["type"] in BOX_SHAPES:
        style = _style_from(d)
        return BOX_SHAPES[d["type"]](d["p"], style, d.get("fill"))
    if d["type"] == "semicircle":
        style = _style_from(d)
        return SemicircleItem(QPointF(*d["p1"]), QPointF(*d["p2"]), style)
    if d["type"] in ("line", "arrow"):
        style = _style_from(d)
        if d["type"] == "arrow":
            return ArrowItem(QPointF(*d["p1"]), QPointF(*d["p2"]), style, d.get("head", 1.0))
        return WireItem(QPointF(*d["p1"]), QPointF(*d["p2"]), style)
    item = TextItem(d["text"], QPointF(d["x"], d["y"]), d["color"], d["size"])
    item.set_geometry(TextGeom(d["x"], d["y"], d["angle"], d["size"]))
    return item


@dataclass(frozen=True)
class SymbolGeom:
    """Symbol position: insertion point, angle (clockwise, as in Qt), scale, and whether it
    is mirrored (left and right swapped, before it is turned by `angle`)."""

    x: float
    y: float
    angle: float = 0.0
    scale: float = 1.0
    mirror: bool = False


def _readable(text: "TextItem"):
    """Text in a mirrored symbol: flipped back (never drawn backwards) and, when the
    mirroring turned it upside down, turned around its middle (as exploding it does)."""
    own = _upright(text.rotation())
    for turn in (0, 180):
        t = QTransform.fromScale(-1, 1)
        t.rotate(turn)
        text.setTransform(t)
        st = text.sceneTransform()
        if not own or _upright(math.degrees(math.atan2(st.m12(), st.m11()))):
            return


REF_TEXT_SIZE = 10.0  # the name and fields of a placed symbol (E1, 16 A...): 2.5 mm high
REF_GAP = 6.0  # their gap to the symbol (1.5 mm)
MAX_FIELDS = 30
TERMINAL_TEXT_SIZE = 8.0  # the contact numbers (13, 14...): 2 mm high
TERMINAL_KEYS = tuple(f"t{n + 1}" for n in range(MAX_TERMINALS))  # the number at each end
# contact numbers (DIN EN 50005): Schließer end in 3/4, Öffner in 1/2; the first digit counts
DIGIT_SHARE = 0.65  # how much of a text's height its digits fill
DEFAULT_CONTACT_NUMBERS = {"NO": ("13", "14"), "NC": ("11", "12")}
LINK = "link"  # the key of a line of `SymbolItem.set_links` is (LINK, its number)


def _number_spot(end: QPointF, side: str, width, height, gap, slide) -> tuple[float, float]:
    """Where the number at a symbol's end stands (its left edge and its middle): left of an
    upper or lower lead, above a lead on the left or right, moved outwards by `slide`."""
    if side == "top":
        return end.x() - gap / 2 - width, end.y() + height / 2 - slide
    if side == "bottom":
        return end.x() - gap / 2 - width, end.y() - height / 2 + slide
    left = end.x() - slide if side == "left" else end.x() - width + slide
    return left, end.y() - gap / 4 - height / 2


def _is_small(key) -> bool:
    """Whether a text next to a symbol is written in the size of the contact numbers."""
    return isinstance(key, tuple) or key in TERMINAL_KEYS


@dataclass(frozen=True)
class SymbolField:
    """A value written next to a placed symbol, e.g. label "Nennstrom", value "16 A".
    Only the value is shown on the drawing (when `show` and it is not empty).
    `at`: where it was dragged to, as (dx, dy) of its left middle point from the symbol's
    insertion point (None = placed on its own, under the name)."""

    label: str
    value: str = ""
    show: bool = True
    at: tuple[float, float] | None = None


@dataclass(frozen=True)
class SymbolTexts:
    """The name of a placed symbol (E1), its fields and the numbers at its ends (`terminals`,
    e.g. ("13", "14") or ("1", "3", "5", "2", "4", "6"); () = none). `ref_at`,
    `terminals_at`: like SymbolField.at."""

    ref: str = ""
    ref_at: tuple[float, float] | None = None
    fields: tuple[SymbolField, ...] = ()
    terminals: tuple[str, ...] = ()
    terminals_at: tuple = (None, None)
    # the texts' own size: 1 = normal (2.5 mm name and values, 2 mm contact numbers); they
    # also grow and shrink with the symbol
    size: float = 1.0

    def __post_init__(self):
        count = max(2, len(self.terminals))
        ats = (*self.terminals_at, *[None] * count)[:count]
        object.__setattr__(self, "terminals_at", ats)

    def entries(self) -> list[tuple[object, str, tuple | None]]:
        """What is shown, top to bottom: (key, text, at); key is "ref" or a field's index."""
        out = []
        if self.ref:
            out.append(("ref", self.ref, self.ref_at))
        for i, f in enumerate(self.fields):
            if f.show and f.value.strip():
                out.append((i, f.value.strip(), f.at))
        for key, text, at in zip(TERMINAL_KEYS, self.terminals, self.terminals_at):
            if text.strip():
                out.append((key, text.strip(), at))
        return out

    def moved(self, key, at) -> "SymbolTexts":
        """A copy with the text `key` at `at` (None = back to its own place)."""
        at = None if at is None else (round(at[0], 3), round(at[1], 3))
        if key == "ref":
            return replace(self, ref_at=at)
        if key in TERMINAL_KEYS:
            ats = list(self.terminals_at)
            ats[TERMINAL_KEYS.index(key)] = at
            return replace(self, terminals_at=tuple(ats))
        fields = list(self.fields)
        fields[key] = replace(fields[key], at=at)
        return replace(self, fields=tuple(fields))

    def reset_positions(self) -> "SymbolTexts":
        fields = tuple(replace(f, at=None) for f in self.fields)
        return replace(self, ref_at=None, fields=fields, terminals_at=())


class SymbolItem(QGraphicsItem):
    """A placed symbol. It is made of lines and text (children) that cannot be
    selected one by one: the symbol moves, scales and rotates as a whole,
    around its insertion point.

    Its name (`ref`, e.g. E1) and the values of its fields (16 A, 30 mA...) are shown to the
    right of it, one under the other, always upright and the same size, however the symbol
    is turned, mirrored or scaled. Each can be dragged elsewhere; it then keeps its place
    next to the symbol when the symbol moves."""

    ANGLE_MOD = 360

    def __init__(
        self,
        definition,
        geom: SymbolGeom | None = None,
        ref: str = "",
        texts: SymbolTexts | None = None,
    ):
        super().__init__()
        self.definition = definition
        if texts is None:  # a new symbol: the fields its library symbol asks for, still empty
            labels = getattr(definition, "fields", ()) or ()
            numbers = tuple(getattr(definition, "terminals", ()) or ())
            numbers = numbers or DEFAULT_CONTACT_NUMBERS.get(getattr(definition, "contact", ""), ())
            fields = tuple(SymbolField(label) for label in labels)
            texts = SymbolTexts(ref, None, fields, numbers)
        self._texts = SymbolTexts()
        self._labels: list[tuple[object, TextItem]] = []  # (key, text) shown next to it
        self._links: tuple[str, ...] = ()  # see set_links
        self._labels_rect: QRectF | None = None  # where they are, in the symbol's coordinates
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        rect = None
        for d in definition.items:
            child = item_from_dict(d)
            child.setFlag(QGraphicsItem.ItemIsSelectable, False)
            child.setAcceptedMouseButtons(Qt.NoButton)
            child.setParentItem(self)
            r = child.mapRectToParent(child.tight_rect())
            rect = r if rect is None else rect.united(r)
        self._rect = rect if rect is not None else QRectF(-10, -10, 20, 20)
        self.set_geometry(geom or SymbolGeom(0.0, 0.0))
        self.set_texts(texts)

    # --- its name (Betriebsmittelkennzeichen) and fields ---
    def ref(self) -> str:
        return self._texts.ref

    def set_ref(self, text: str):
        """Shows `text` as the symbol's name ("" = no name); a dragged name keeps its place."""
        self.set_texts(replace(self._texts, ref=(text or "").strip()))

    def texts(self) -> SymbolTexts:
        return self._texts

    def fields(self) -> tuple[SymbolField, ...]:
        return self._texts.fields

    def set_texts(self, texts: SymbolTexts):
        self._texts = texts
        self._show_texts()

    def set_links(self, lines):
        """Small lines under the name that are worked out from the drawing and not saved:
        where the contacts of a coil are (see links.py)."""
        lines = tuple(lines)
        if lines != self._links:
            self._links = lines
            self._show_texts()

    def links(self) -> tuple[str, ...]:
        return self._links

    def _show_texts(self):
        old = [(key, label.text()) for key, label in self._labels]
        shown = [(key, text) for key, text, _at in self._texts.entries()]
        shown += [((LINK, n), text) for n, text in enumerate(self._links)]
        if shown != old:
            self.prepareGeometryChange()
            for _key, label in self._labels:
                if label.scene() is not None:
                    label.scene().removeItem(label)
                label.setParentItem(None)
            self._labels = []
            for key, text in shown:
                size = TERMINAL_TEXT_SIZE if _is_small(key) else REF_TEXT_SIZE
                label = TextItem(text, QPointF(0, 0), size=size)
                label.setFlag(QGraphicsItem.ItemIsSelectable, False)
                label.setAcceptedMouseButtons(Qt.NoButton)
                label.setParentItem(self)
                self._labels.append((key, label))
        self._place_texts()

    def _label(self, key) -> TextItem | None:
        return next((label for k, label in self._labels if k == key), None)

    def text_bounds(self, key) -> QRectF | None:
        """Where a shown text ("ref" or a field's index) is on the paper, or None."""
        label = self._label(key)
        return None if label is None else label.mapRectToScene(label.tight_rect())

    def ref_bounds(self) -> QRectF | None:
        """Where the name is on the paper (scene coordinates), or None."""
        return self.text_bounds("ref")

    def text_at(self, point: QPointF):
        """The key of the text shown at a scene point, or None."""
        for key, label in reversed(self._labels):
            if not isinstance(key, tuple) and label.mapRectToScene(label.tight_rect()).adjusted(
                -1, -1, 1, 1
            ).contains(point):
                return key
        return None

    def text_offset(self, spot: QPointF) -> tuple[float, float]:
        """A scene point as a dragged text's place: from the insertion point, at scale 1
        (so it grows with the symbol)."""
        d = spot - self.scenePos()
        s = abs(self.scale()) or 1.0
        return (d.x() / s, d.y() / s)

    def text_anchor(self, key) -> QPointF:
        """The left middle point of a shown text (scene coordinates)."""
        r = self.text_bounds(key)
        return QPointF(r.left(), r.center().y())

    def parts(self) -> list:
        """The symbol's own drawing: its children without the name and fields."""
        labels = {id(label) for _key, label in self._labels}
        return [c for c in self.childItems() if id(c) not in labels]

    def _place_texts(self):
        """Each text upright, sized by the symbol's scale times the texts' own size: where it
        was dragged to (that spot grows with the symbol too), or (not dragged) the name
        and values to the right of the symbol, one under the other, the group centered on the
        symbol, and the numbers at its ends: left of an upper or lower end, above an end on
        the left or right. Where the contacts of a coil are stands under its name."""
        if not self._labels:
            if self._labels_rect is not None:
                self.prepareGeometryChange()
                self._labels_rect = None
            return
        parent, ok = self.sceneTransform().inverted()
        if not ok:
            return
        box = self.mapRectToScene(self._rect)
        origin = self.scenePos()
        grow = abs(self.scale())  # dragged spots and gaps grow with the symbol
        f = grow * self._texts.size  # the texts grow with the symbol and their own size
        gap = REF_GAP * grow
        k = REF_TEXT_SIZE / FONT_PX * f
        ats = {key: at for key, _text, at in self._texts.entries()}
        free = [k_ for k_, _label in self._labels if ats.get(k_) is None and not _is_small(k_)]
        step = max(
            (label.tight_rect().height() * k for key, label in self._labels if not _is_small(key)),
            default=0,
        )
        top = box.center().y() - step * len(free) / 2 + step / 2
        ends = self._ends_and_sides(box) if self._texts.terminals else []
        # where the contacts of a coil are: under the name and values, or a dragged name
        under = QPointF(box.right() + gap, top + step * len(free) - step / 2)
        if not free and self._texts.ref_at is not None and self._texts.ref:
            x, y = self._texts.ref_at
            under = QPointF(origin.x() + x * grow, origin.y() + y * grow + step / 2)
        share, slides = self._number_sizes(ends, ats, gap, TERMINAL_TEXT_SIZE / FONT_PX * f)
        self.prepareGeometryChange()
        rect = None
        for key, label in self._labels:
            size = f * share if key in TERMINAL_KEYS else f
            kk = (TERMINAL_TEXT_SIZE if _is_small(key) else REF_TEXT_SIZE) / FONT_PX * size
            width = label.tight_rect().width() * kk
            height = label.tight_rect().height() * kk
            at = ats.get(key)
            if isinstance(key, tuple):
                left, middle = under.x(), under.y() + height * (key[1] + 0.5)
            elif at is None and key in TERMINAL_KEYS:
                end, side = ends[TERMINAL_KEYS.index(key)]
                left, middle = _number_spot(end, side, width, height, gap, slides[side])
            elif at is None:
                left, middle = box.right() + gap, top + step * free.index(key)
            else:
                left, middle = origin.x() + at[0] * grow, origin.y() + at[1] * grow
            # local -> scene must be: scale(k) (the label's own scale, applied first by Qt),
            # then the size factor, then move to the spot, with nothing of the symbol's turn,
            # mirror or scale
            label.setTransform(
                QTransform.fromScale(size, size)
                * QTransform.fromTranslate(left + width / 2, middle)
                * parent
            )
            r = label.mapRectToParent(label.tight_rect())
            rect = r if rect is None else rect.united(r)
        self._labels_rect = rect

    def _number_sizes(self, ends, ats, gap: float, k: float) -> tuple[float, dict[str, float]]:
        """(how much of their size the numbers keep, their slides). Very big numbers get smaller
        until none touches another one: 12 and 14 of a changeover contact are close together."""
        ink = self._ink_lines() if ends else []
        for share in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2):
            slides = self._number_slides(ends, ats, gap, k * share, ink)
            spots = []
            for key, label in self._labels:
                if key in TERMINAL_KEYS and ats.get(key) is None:
                    end, side = ends[TERMINAL_KEYS.index(key)]
                    width = label.tight_rect().width() * k * share
                    height = label.tight_rect().height() * k * share
                    left, middle = _number_spot(end, side, width, height, gap, slides[side])
                    spots.append(QRectF(left, middle - height / 2, width, height))
            space = [r.height() * (1 - DIGIT_SHARE) / 2 for r in spots]  # above the digits
            if not any(
                spot.adjusted(0, space[n], 0, -space[n]).intersects(other)
                for n, spot in enumerate(spots)
                for other in spots[:n]
            ):
                break
        return share, slides

    def _number_slides(self, ends, ats, gap: float, k: float, ink) -> dict[str, float]:
        """How far the numbers on each side are pushed outwards along their leads: just so far
        that none covers the symbol (big numbers beside short leads), all on a side alike.
        `ink`: the lines of the symbol."""
        slides = dict.fromkeys(("top", "bottom", "left", "right"), 0.0)
        for key, label in self._labels:
            if key not in TERMINAL_KEYS or ats.get(key) is not None:
                continue
            end, side = ends[TERMINAL_KEYS.index(key)]
            width, height = label.tight_rect().width() * k, label.tight_rect().height() * k
            digits = height * DIGIT_SHARE
            # at the most right past the end, where nothing of the symbol is
            most = width + 1 if side in ("left", "right") else (height + digits) / 2 + 1
            while slides[side] < most:
                left, middle = _number_spot(end, side, width, height, gap, slides[side])
                spot = QRectF(left, middle - digits / 2, width, digits)
                if not any(path.intersects(spot) for path in ink):
                    break
                slides[side] = min(slides[side] + most / 12, most)
        return slides

    def _ink_lines(self) -> list[QPainterPath]:
        """What is drawn, as paths in scene coordinates (without dots: they are on lines)."""
        out = []
        for part in self.parts():
            if isinstance(part, DotItem):
                continue
            if isinstance(part, WireItem):
                path = QPainterPath(part.line().p1())
                path.lineTo(part.line().p2())
            elif hasattr(part, "outline_path"):
                path = part.outline_path()
            elif hasattr(part, "path"):
                path = part.path()
            elif isinstance(part, CurveItem):
                path = part.curve()
            else:
                path = QPainterPath()
                path.addRect(part.tight_rect())
            out.append(part.sceneTransform().map(path))
        return out

    def _ends_and_sides(self, box: QRectF) -> list[tuple[QPointF, str]]:
        """Each end a number belongs to (scene coordinates) and the side it is on."""
        from ohmplan.gui.connect import terminal_ends  # (it needs this module)

        ends = [self.mapToScene(p) for p in terminal_ends(self)]
        if len(ends) < len(self._texts.terminals):  # (drawn without leads there)
            c = box.center()
            if box.height() >= box.width():
                ends = [QPointF(c.x(), box.top()), QPointF(c.x(), box.bottom())]
            else:
                ends = [QPointF(box.left(), c.y()), QPointF(box.right(), c.y())]
            ends += [box.bottomLeft()] * len(self._texts.terminals)
        leads = []
        for part in self.parts():
            if isinstance(part, WireItem):
                a, b = part.mapToScene(part.line().p1()), part.mapToScene(part.line().p2())
                leads += [(a, b), (b, a)]
        out = []
        for p in ends:
            far = {
                "top": p.y() - box.top(),
                "bottom": box.bottom() - p.y(),
                "left": p.x() - box.left(),
                "right": box.right() - p.x(),
            }
            side = min(far, key=lambda name: round(far[name], 1))
            for end, other in leads:  # the way its lead points, if there is one
                way = end - other
                if (end - p).manhattanLength() < 0.5 and way.manhattanLength() > 1:
                    if abs(way.y()) >= abs(way.x()):
                        side = "bottom" if way.y() > 0 else "top"
                    else:
                        side = "right" if way.x() > 0 else "left"
                    break
            out.append((p, side))
        return out

    # --- shared API for moving/scaling/rotating ---
    def geometry(self) -> SymbolGeom:
        # Qt flips (transform()) after turning; the geometry means "flip, then turn", and a
        # turn by -a followed by a flip is the same as the flip followed by a turn by a.
        angle = (-self.rotation()) % 360 if self._mirror else self.rotation()
        return SymbolGeom(self.pos().x(), self.pos().y(), angle, self.scale(), self._mirror)

    def set_geometry(self, g: SymbolGeom):
        before = (self.rotation(), self.scale(), getattr(self, "_mirror", None))
        self.setPos(g.x, g.y)
        self.setRotation((-g.angle) % 360 if g.mirror else g.angle)
        self.setScale(g.scale)
        if g.mirror != getattr(self, "_mirror", False):
            self.prepareGeometryChange()
        self._mirror = g.mirror
        flip = QTransform.fromScale(-1, 1) if g.mirror else QTransform()
        self.setTransform(flip)
        for child in self.parts():
            if isinstance(child, TextItem):
                child.setTransform(QTransform())
                if g.mirror:
                    _readable(child)
        if before != (self.rotation(), self.scale(), g.mirror) and getattr(self, "_labels", None):
            self._place_texts()  # (only moved: the texts just move along)

    @staticmethod
    def mapped_geometry(g: SymbolGeom, transform: QTransform) -> SymbolGeom:
        c = transform.map(QPointF(g.x, g.y))
        det = transform.m11() * transform.m22() - transform.m12() * transform.m21()
        return SymbolGeom(
            round(c.x(), 3),
            round(c.y(), 3),
            round(turned_angle(g.angle, transform), 3) % 360,
            round(g.scale * math.sqrt(abs(det)), 4),
            g.mirror != (det < 0),
        )

    @staticmethod
    def abs_angle(g: SymbolGeom) -> float:
        """Angle in degrees, counterclockwise."""
        return (-g.angle) % 360

    def own_rect(self) -> QRectF:
        """What its drawing covers, in its own coordinates."""
        return QRectF(self._rect)

    def scene_bounds(self) -> QRectF:
        return self.mapRectToScene(self._rect)

    # --- Qt ---
    def boundingRect(self):
        rect = self._rect.adjusted(-8, -8, 8, 8)
        if self._labels_rect is None:
            return rect
        return rect.united(self._labels_rect.adjusted(-2, -2, 2, 2))

    def shape(self):
        path = QPainterPath()
        path.addRect(self._rect.adjusted(-3, -3, 3, 3))  # click anywhere inside the symbol box
        for _key, label in self._labels:  # or on its name and values
            path.addRect(label.mapRectToParent(label.tight_rect()).adjusted(-1, -1, 1, 1))
        return path

    def paint(self, painter, option, widget=None):
        pass  # drawn by its children


TRANSFORMABLE = (
    WireItem,
    CircleItem,
    SemicircleItem,
    RectItem,
    CurveItem,
    FillItem,
    DotItem,
    TextItem,
    SymbolItem,
)
# elements with a color, width and line type
STYLED = (WireItem, CircleItem, SemicircleItem, RectItem, CurveItem)
FILLABLE = (CircleItem, RectItem)  # closed shapes that can be filled (F); ovals are RectItems


# shapes made of straight lines only: they can be exploded into those lines
STRAIGHT_SHAPES = ("rect", "triangle", "diamond", "hexagon", "cross")


def explodable(item) -> bool:
    """A symbol, or a shape made of straight lines (not a circle, oval, arc, wave...)."""
    if isinstance(item, SymbolItem):
        return True
    return isinstance(item, RectItem) and item.KIND in STRAIGHT_SHAPES


def shape_lines(item) -> list:
    """The sides of a straight shape as separate lines that look the same, on top of its
    fill (if it has one) as a separate filled area."""
    parts = []
    for polygon in item.path().toSubpathPolygons():
        points = [QPointF(round(p.x(), 3), round(p.y(), 3)) for p in polygon]
        if item.fill_color is not None:
            ring = [(p.x(), p.y()) for p in points[:-1]]  # (the last point is the first again)
            parts.append(FillItem([ring], item.fill_color, centered=True))
        parts += [WireItem(a, b, item.style) for a, b in pairwise(points) if a != b]
    return parts


def fillable(item) -> bool:
    """A closed shape that F can fill (not an X: it has no inside)."""
    return isinstance(item, FILLABLE) and not getattr(item, "OPEN", False)
