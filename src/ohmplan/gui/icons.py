"""Tool icons.

If resources/icons/<name>.svg exists (e.g. pen.svg), it is used.
Otherwise a simple built-in icon is drawn. Names: select, pen, circle, ellipse, semicircle, rect, triangle,
diamond, hexagon, cross, curve, arrow, shapes, bucket, text, symbols, undo, redo, fit, save, print, parts.
"""

from pathlib import Path

from PySide6.QtCore import QLineF, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication

from ohmplan.gui.style import LineStyle

ICON_DIR = Path(__file__).resolve().parent.parent / "resources" / "icons"
SIZE = 64


def _ink() -> QColor:
    return QApplication.palette().color(QPalette.WindowText)


def _pixmap(draw, fill=False) -> QPixmap:
    pm = QPixmap(SIZE, SIZE)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(_ink(), 4.5)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(_ink() if fill else Qt.NoBrush)
    draw(p)
    p.end()
    return pm


def _select(p):
    pts = [(16, 8), (16, 52), (28, 41), (36, 58), (44, 54), (36, 38), (51, 38)]
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))


def _pen(p):
    p.translate(32, 32)
    p.rotate(45)
    p.drawRect(QRectF(-7, -28, 14, 38))
    p.drawPolygon(QPolygonF([QPointF(-7, 10), QPointF(7, 10), QPointF(0, 26)]))
    p.drawLine(QPointF(-7, -18), QPointF(7, -18))


def _dot(p):
    """Two lines that touch, with the connection dot."""
    p.drawLine(QPointF(8, 32), QPointF(56, 32))
    p.drawLine(QPointF(32, 32), QPointF(32, 56))
    p.setBrush(_ink())
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(32, 32), 9, 9)


def _circle(p):
    p.drawEllipse(QRectF(12, 12, 40, 40))


def _ellipse(p):
    p.drawEllipse(QRectF(8, 18, 48, 28))  # a squashed circle


def _semicircle(p):
    path = QPainterPath(QPointF(12, 44))
    path.arcTo(QRectF(12, 24, 40, 40), 180, -180)
    p.drawPath(path)


def _arc(p):
    p.drawArc(QRectF(-28, 12, 80, 80), 0, 90 * 16)  # a quarter: a door swing
    p.drawLine(QLineF(12, 52, 12, 12))


def _halfellipse(p):
    path = QPainterPath(QPointF(6, 48))
    path.arcTo(QRectF(6, 16, 52, 64), 180, -180)  # wide and low: not a half circle
    p.drawPath(path)


def _rect(p):
    p.drawRect(QRectF(12, 14, 40, 36))


def _poly(p, pts):
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))


def _triangle(p):
    _poly(p, [(32, 10), (54, 52), (10, 52)])


def _diamond(p):
    _poly(p, [(32, 8), (56, 32), (32, 56), (8, 32)])


def _hexagon(p):
    _poly(p, [(20, 12), (44, 12), (56, 32), (44, 52), (20, 52), (8, 32)])


def _cross(p):
    p.drawLine(QLineF(12, 12, 52, 52))
    p.drawLine(QLineF(52, 12, 12, 52))


def _arrow(p):
    p.drawLine(QLineF(10, 54, 46, 18))
    p.setBrush(_ink())
    _poly(p, [(54, 10), (49, 31), (33, 15)])


def _shapes(p):
    """The Shapes button: a square and a triangle, overlapping a little."""
    p.drawRect(QRectF(8, 24, 30, 30))
    _poly(p, [(42, 8), (58, 40), (26, 40)])


def _curve(p):
    path = QPainterPath(QPointF(8, 36))
    path.cubicTo(QPointF(20, 6), QPointF(44, 58), QPointF(56, 28))
    p.drawPath(path)


def _bucket(p):
    """A paint bucket tipped over to the right, with paint pouring from its lip."""
    pen = p.pen()
    p.save()
    p.translate(24, 30)
    p.rotate(40)  # tipped to the right: the opening faces up and to the right
    body = QPainterPath(QPointF(-14, -6))
    body.lineTo(-10, 15)
    body.arcTo(QRectF(-10, 11, 20, 8), 180, 180)  # the round bottom
    body.lineTo(14, -6)
    p.drawPath(body)
    p.drawEllipse(QRectF(-14, -10, 28, 8))  # the opening
    handle = QPen(pen)
    handle.setWidthF(pen.widthF() * 0.7)
    p.setPen(handle)
    p.drawArc(QRectF(-15, -25, 30, 30), 15 * 16, 150 * 16)
    p.restore()
    p.setPen(Qt.NoPen)
    p.setBrush(_ink())
    paint = QPainterPath(QPointF(37, 31))  # from the lip down into a drop
    paint.cubicTo(QPointF(44, 33), QPointF(48, 38), QPointF(49, 45))
    paint.cubicTo(QPointF(55, 49), QPointF(55, 58), QPointF(49, 58))
    paint.cubicTo(QPointF(43, 58), QPointF(42, 51), QPointF(46, 46))
    paint.cubicTo(QPointF(45, 41), QPointF(41, 37), QPointF(35, 35))
    paint.closeSubpath()
    p.drawPath(paint)


def _text(p):
    p.drawLine(QPointF(14, 14), QPointF(50, 14))
    p.drawLine(QPointF(32, 14), QPointF(32, 52))
    p.drawLine(QPointF(24, 52), QPointF(40, 52))


def _symbols(p):
    p.drawLine(QPointF(6, 32), QPointF(18, 32))
    p.drawRect(QRectF(18, 22, 28, 20))
    p.drawLine(QPointF(46, 32), QPointF(58, 32))


def _undo(p):
    path = QPainterPath(QPointF(12, 22))
    path.lineTo(36, 22)
    path.arcTo(QRectF(24, 22, 24, 24), 90, -180)
    path.lineTo(18, 46)
    p.drawPath(path)
    p.drawPolyline(QPolygonF([QPointF(22, 12), QPointF(12, 22), QPointF(22, 32)]))


def _redo(p):
    p.translate(SIZE, 0)
    p.scale(-1, 1)
    _undo(p)


def _fit(p):
    p.drawRect(QRectF(21, 24, 22, 16))
    n = 12
    for x, y, dx, dy in [(8, 8, 1, 1), (56, 8, -1, 1), (8, 56, 1, -1), (56, 56, -1, -1)]:
        path = QPainterPath(QPointF(x + dx * n, y))
        path.lineTo(x, y)
        path.lineTo(x, y + dy * n)
        p.drawPath(path)


def _save(p):
    """A floppy disk: the metal shutter on top, the label below."""
    p.drawPolygon(
        QPolygonF([QPointF(x, y) for x, y in [(10, 10), (46, 10), (54, 18), (54, 54), (10, 54)]])
    )
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in [(19, 54), (19, 35), (45, 35), (45, 54)]]))
    p.setBrush(_ink())
    p.drawRect(QRectF(21, 10, 20, 13))
    p.setPen(Qt.NoPen)
    p.setCompositionMode(QPainter.CompositionMode_Clear)
    p.drawRect(QRectF(32, 11, 5, 9))  # the slot in the shutter


def _print(p):
    """A printer: paper goes in at the top and comes out printed at the bottom."""
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in [(18, 24), (18, 8), (46, 8), (46, 24)]]))
    body = [(18, 46), (8, 46), (8, 24), (56, 24), (56, 46), (46, 46)]
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in body]))
    p.drawRect(QRectF(18, 38, 28, 19))
    thin = QPen(p.pen())
    thin.setWidthF(3.2)
    p.setPen(thin)
    p.drawLine(QLineF(24, 45, 40, 45))
    p.drawLine(QLineF(24, 51, 34, 51))
    p.setPen(Qt.NoPen)
    p.setBrush(_ink())
    p.drawEllipse(QPointF(48, 31), 2.8, 2.8)  # its light


def _parts(p):
    """A clipboard with a list: a box and a line for each part."""
    p.drawRoundedRect(QRectF(11, 12, 42, 46), 4, 4)
    p.setBrush(_ink())
    p.drawRoundedRect(QRectF(23, 6, 18, 10), 2, 2)  # the clip
    thin = QPen(p.pen())
    thin.setWidthF(3.6)
    for y in (27, 38, 49):
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(18, y - 3, 6, 6))
        p.setPen(thin)
        p.drawLine(QLineF(31, y, 45, y))


_DRAWN = {
    "select": (_select, True),
    "pen": (_pen, False),
    "dot": (_dot, False),
    "circle": (_circle, False),
    "ellipse": (_ellipse, False),
    "semicircle": (_semicircle, False),
    "halfellipse": (_halfellipse, False),
    "arc": (_arc, False),
    "rect": (_rect, False),
    "triangle": (_triangle, False),
    "diamond": (_diamond, False),
    "hexagon": (_hexagon, False),
    "cross": (_cross, False),
    "arrow": (_arrow, False),
    "shapes": (_shapes, False),
    "curve": (_curve, False),
    "bucket": (_bucket, False),
    "text": (_text, False),
    "symbols": (_symbols, False),
    "undo": (_undo, False),
    "redo": (_redo, False),
    "fit": (_fit, False),
    "save": (_save, False),
    "print": (_print, False),
    "parts": (_parts, False),
}


def make_icon(name: str) -> QIcon:
    svg = ICON_DIR / f"{name}.svg"
    if svg.exists():
        return QIcon(str(svg))
    draw, fill = _DRAWN[name]
    return QIcon(_pixmap(draw, fill))


def sample_icon(
    color: str, width: float, dash: str, size=None, scale=0.8, color2: str = "#8a9099"
) -> QIcon:
    """A small line sample (for menus and buttons). 1 scene unit = `scale` pixels."""
    size = size or QSize(56, 16)
    pm = QPixmap(size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(scale, scale)
    style = LineStyle(color, width, dash, color2)
    y = size.height() / 2 / scale
    line = QLineF(QPointF(3 / scale, y), QPointF((size.width() - 3) / scale, y))
    p.setPen(style.pen())
    p.drawLine(line)
    if style.stripe_pen() is not None:
        p.setPen(style.stripe_pen())
        p.drawLine(line)
    p.end()
    return QIcon(pm)


def swatch_icon(color: str, size=24, color2: str | None = None) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(_ink(), 2))  # border in the theme color: white on dark, black on light
    p.setBrush(QColor(color))
    rect = QRectF(2, 2, size - 4, size - 4)
    p.drawRoundedRect(rect, 4, 4)
    if color2:  # two-color: the second color in the bottom-right corner (diagonal split)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 4, 4)
        p.save()
        p.setClipPath(clip)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color2))
        p.drawPolygon(QPolygonF([QPointF(size, 0), QPointF(size, size), QPointF(0, size)]))
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(_ink(), 2))
        p.drawRoundedRect(rect, 4, 4)
    p.end()
    return QIcon(pm)
