"""Fill tool: finds the closed area around a point and returns its polygons.

How: lines, circles, half circles, rectangles and curves are drawn (solid, no antialiasing) onto an image
where one pixel is one scene unit (0.25 mm). From the clicked point the area is flooded
(4-neighbour, row by row). If the flood reaches the edge of the image, the area is not
closed. Otherwise the rows are joined into polygons (outer edge and holes).

A click inside a closed shape (rectangle, oval, triangle...) with nothing else inside it
fills the shape itself instead (see shape_at): that fill is exact, also in sharp corners,
where the pixel flood stops a little short.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QTransform,
)

from circuit_editor.gui.constants import PAGE
from circuit_editor.gui.items import CircleItem, CurveItem, RectItem, SemicircleItem, WireItem

MARGIN = 8  # the image is a little larger than the paper
MIN_BLOCK_WIDTH = 2.0  # thinnest line that stops the flood (scene units)
SEED_SEARCH = 3  # click right next to a line: look for a free pixel within this radius


BLOCKING = (WireItem, CircleItem, SemicircleItem, RectItem, CurveItem)  # they close areas


class FillError(Exception):
    """The area cannot be filled; the message is for the user."""


def _blocked_rows(scene, area: QRectF):
    w, h = int(area.width()), int(area.height())
    img = QImage(w, h, QImage.Format_Grayscale8)
    img.fill(255)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, False)
    base = QTransform.fromTranslate(-area.left(), -area.top())
    for item in scene.items():
        if not isinstance(item, BLOCKING) or not item.isVisible():
            continue
        if (
            item.effectiveOpacity() < 1
        ):  # see-through previews (e.g. the symbol ghost) are not part of the drawing
            continue
        pen = QPen(QColor("black"), max(item.style.width, MIN_BLOCK_WIDTH))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.setTransform(item.sceneTransform() * base)
        if isinstance(item, WireItem):
            p.drawLine(item.line())
        elif isinstance(item, CircleItem):
            p.drawEllipse(item.center(), item.radius(), item.radius())
        elif isinstance(item, (SemicircleItem, RectItem)):
            p.drawPath(item.path())
        else:
            p.drawPath(item._path)
    p.end()
    bpl = img.bytesPerLine()
    data = bytes(img.constBits())
    table = bytes([1] * 128 + [0] * 128)  # dark = blocked (1), light = free (0)
    return w, h, [bytearray(data[y * bpl : y * bpl + w].translate(table)) for y in range(h)]


def _flood(rows, w, h, sx, sy):
    """Scanline flood. Returns a list of (y, x0, x1), or None if it touches the image edge.
    Filled pixels are marked as taken (1) in `rows`."""
    spans = []
    stack = [(sx, sy)]
    while stack:
        x, y = stack.pop()
        row = rows[y]
        if row[x]:
            continue
        right = row.find(1, x)
        right = w if right < 0 else right
        left = row.rfind(1, 0, x) + 1
        if left == 0 or right == w or y == 0 or y == h - 1:
            return None  # it touched the edge: the area is not closed
        row[left:right] = b"\x01" * (right - left)
        spans.append((y, left, right))
        for ny in (y - 1, y + 1):
            nrow = rows[ny]
            nx = left
            while True:
                nx = nrow.find(0, nx, right)
                if nx < 0:
                    break
                stack.append((nx, ny))
                nx = nrow.find(1, nx, right)
                if nx < 0:
                    break
    return spans


def _polygons(spans, origin: QPointF):
    # Neighbouring rows of the same width are joined into one rectangle (less work for Qt)
    by_key: dict[tuple[int, int], list[int]] = {}
    for y, x0, x1 in sorted(spans, key=lambda s: (s[1], s[2], s[0])):
        by_key.setdefault((x0, x1), []).append(y)
    path = QPainterPath()
    for (x0, x1), ys in by_key.items():
        start = prev = ys[0]
        for y in ys[1:] + [None]:
            if y is None or y != prev + 1:
                path.addRect(QRectF(x0, start, x1 - x0, prev + 1 - start))
                start = y
            prev = y if y is not None else prev
    path = path.simplified()
    polys = []
    for poly in path.toSubpathPolygons():
        pts = [(p.x() + origin.x(), p.y() + origin.y()) for p in poly]
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()
        pts = _drop_collinear(pts)
        if len(pts) >= 3:
            polys.append(tuple((round(x, 3), round(y, 3)) for x, y in pts))
    return polys


def _drop_collinear(pts):
    n = len(pts)
    out = []
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) != 0:
            out.append(b)
    return out


def region_at(scene, point: QPointF):
    """Polygons of the closed area around `point` (scene coordinates). Raises FillError."""
    area = PAGE.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN)
    if not area.contains(point):
        raise FillError("Click on the paper.")
    w, h, rows = _blocked_rows(scene, area)
    sx, sy = int(point.x() - area.left()), int(point.y() - area.top())
    if not rows[sy][sx]:
        spans = _flood(rows, w, h, sx, sy)
    else:
        # Click right on a line: look for free pixels on each side of it (8 directions,
        # nearest first) and fill the first one that is inside a closed area.
        seeds = []
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)):
            for r in range(1, SEED_SEARCH + 1):
                x, y = sx + dx * r, sy + dy * r
                if not (0 <= x < w and 0 <= y < h):
                    break
                if not rows[y][x]:
                    seeds.append((r * (1.4 if dx and dy else 1.0), x, y))
                    break
        if not seeds:
            raise FillError("Click inside a closed area, not on a line.")
        spans = None
        for _dist, x, y in sorted(seeds):
            spans = _flood(rows, w, h, x, y)
            if spans is not None:
                break
    if spans is None:
        raise FillError("The area is not closed (it has a gap or no border).")
    polys = _polygons(spans, area.topLeft())
    if not polys:
        raise FillError("The area is too small.")
    return polys


def _drawn_outline(item) -> QPainterPath:
    """The line of an element as it is drawn (its real width), in scene coordinates."""
    path = QPainterPath()
    if isinstance(item, WireItem):
        path.moveTo(item.line().p1())
        path.lineTo(item.line().p2())
    elif isinstance(item, CircleItem):
        path.addEllipse(item.center(), item.radius(), item.radius())
    elif isinstance(item, (SemicircleItem, RectItem)):
        path = item.path()
    else:
        path = QPainterPath(item._path)
    stroker = QPainterPathStroker()
    stroker.setWidth(max(item.style.width, MIN_BLOCK_WIDTH))
    stroker.setCapStyle(Qt.RoundCap)
    stroker.setJoinStyle(Qt.RoundJoin)
    return item.sceneTransform().map(stroker.createStroke(path))


def _part_of_drawing(item) -> bool:
    return item.isVisible() and item.effectiveOpacity() >= 1  # not a see-through preview


def shape_at(scene, point: QPointF):
    """The closed shape (circle, oval, rectangle, triangle...) whose inside is the area at
    `point`, or None. The innermost one is taken, and only if no other line, shape or
    symbol crosses or sits inside it (then the area is not the whole shape)."""
    candidates = [
        item
        # (an unfilled shape is clickable only on its line, so look by its box)
        for item in scene.items(point, Qt.IntersectsItemBoundingRect)
        if isinstance(item, (CircleItem, RectItem))
        and item.parentItem() is None
        and _part_of_drawing(item)
        and item.outline_path().contains(point)
    ]
    if not candidates:
        return None
    shape = min(candidates, key=lambda i: i.scene_bounds().width() * i.scene_bounds().height())
    inside = shape.outline_path().subtracted(_drawn_outline(shape))
    for item in scene.items(inside.boundingRect()):
        if item is shape or not isinstance(item, BLOCKING) or not _part_of_drawing(item):
            continue
        if _drawn_outline(item).intersects(inside):
            return None
    return shape
