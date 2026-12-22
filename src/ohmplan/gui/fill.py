"""Fill tool: finds the closed area around a point and returns its polygons.

How: lines, circles, half circles, rectangles and curves are drawn (solid, no antialiasing) onto an image
where one pixel is one scene unit (0.25 mm). From the clicked point the area is flooded
(4-neighbour, row by row). If the flood reaches the edge of the image, the area is not
closed. Otherwise the rows are joined into polygons (outer edge and holes).

A click inside a closed shape (rectangle, oval, triangle...) with nothing else inside it
fills the shape itself instead (see shape_at): that fill is exact, also in sharp corners,
where the pixel flood stops a little short.

One pixel per unit is coarse: with thin lines the edge was a visible staircase that poked
out past the line here and left white slivers there. So the area found that way is traced
again, finer (up to FINE_SCALE pixels per unit), inside a slightly grown copy of itself,
with the lines at their real width (so an area that looks closed is closed, even where thick
lines only overlap). Then the area is extended into the lines around it, up to their middle
and no further ("centered"): the line always hides that edge, also after the drawing is
made bigger or smaller (the line keeps its width, the fill grows with the drawing).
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
    QPolygonF,
    QTransform,
)

from ohmplan.gui.constants import PAGE
from ohmplan.gui.items import (
    CircleItem,
    CurveItem,
    RectItem,
    SemicircleItem,
    WireItem,
)
from ohmplan.language import tr

MARGIN = 8  # the image is a little larger than the paper
MIN_BLOCK_WIDTH = 2.0  # thinnest line that stops the flood (scene units)
SEED_SEARCH = 3  # click right next to a line: look for a free pixel within this radius
FINE_SCALE = 16  # pixels per unit for the second, fine tracing
FINE_MAX_PIXELS = 4_000_000  # large areas are traced less finely, to stay quick
MIN_PIECE = 0.5  # crumbs left by joining the pieces (square units, under a line) are dropped
FINE_ROOM = 3.0  # the fine tracing may grow the coarse area by this much past the lines


class Region(list):
    """The polygons of a filled area. `centered`: the edge lies on the middle of the lines
    (see the top of this file); otherwise it lies a little inside them."""

    centered = False


BLOCKING = (WireItem, CircleItem, SemicircleItem, RectItem, CurveItem)  # they close areas


class FillError(Exception):
    """The area cannot be filled; the message is for the user."""


def _blocked_rows(
    scene,
    area: QRectF,
    scale: float = 1.0,
    allowed: QPainterPath | None = None,
    hair=False,
    thin=False,
):
    """The area as rows of pixels (`scale` per unit): 1 = blocked by a line, 0 = free.
    With `allowed`, everything outside that path is blocked too. `hair`: every line 2 pixels
    thin (just its middle). `thin`: every line 1 pixel thin (the coarse pass that keeps
    narrow gaps between lines open, see region_at)."""
    w, h = int(area.width() * scale), int(area.height() * scale)
    img = QImage(w, h, QImage.Format_Grayscale8)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, False)
    base = QTransform.fromTranslate(-area.left(), -area.top()) * QTransform.fromScale(scale, scale)
    if allowed is None:
        img.fill(255)
    else:
        img.fill(0)
        p.setTransform(base)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white"))
        p.drawPath(allowed)
    for item in scene.items():
        if not isinstance(item, BLOCKING) or not item.isVisible():
            continue
        if (
            item.effectiveOpacity() < 1
        ):  # see-through previews (e.g. the symbol ghost) are not part of the drawing
            continue
        if thin:
            width = 0  # cosmetic: exactly 1 pixel, unbroken (a 4-neighbour flood cannot cross)
        elif scale == 1.0:
            width = max(item.style.width, MIN_BLOCK_WIDTH)
        else:
            # the real width, at least 2 pixels (in the item's own units: a symbol may be scaled)
            grow = abs(item.sceneTransform().determinant()) ** 0.5 or 1.0
            hairline = 2 / (scale * grow)
            width = hairline if hair else max(item.style.width, hairline)
        pen = QPen(QColor("black"), width)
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


def _polygons(spans, origin: QPointF, scale: float = 1.0):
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
        pts = [(p.x() / scale + origin.x(), p.y() / scale + origin.y()) for p in poly]
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()
        pts = _drop_collinear(pts)
        if scale > 1:  # the fine staircase becomes straight pieces (far fewer points)
            pts = _simplify_ring(pts, 1 / scale)
        if len(pts) >= 3:
            polys.append(tuple((round(x, 3), round(y, 3)) for x, y in pts))
    return polys


def _spans_path(spans) -> QPainterPath:
    path = QPainterPath()
    for y, x0, x1 in spans:
        path.addRect(QRectF(x0, y, x1 - x0, 1))
    return path


def _line_distance(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = (dx * dx + dy * dy) ** 0.5
    if length == 0:
        return ((p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2) ** 0.5
    return abs(dx * (a[1] - p[1]) - dy * (a[0] - p[0])) / length


def _simplify(pts, tolerance):
    """Douglas-Peucker for an open run of points (both ends are kept)."""
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        best, far = 0.0, -1
        for k in range(i + 1, j):
            d = _line_distance(pts[k], pts[i], pts[j])
            if d > best:
                best, far = d, k
        if far >= 0 and best > tolerance:
            keep[far] = True
            stack += [(i, far), (far, j)]
    return [p for p, k in zip(pts, keep) if k]


def _simplify_ring(pts, tolerance):
    if len(pts) < 5:
        return pts
    a = pts[0]
    far = max(range(len(pts)), key=lambda k: (pts[k][0] - a[0]) ** 2 + (pts[k][1] - a[1]) ** 2)
    out = _simplify(pts[: far + 1], tolerance)[:-1] + _simplify([*pts[far:], a], tolerance)[:-1]
    return out if len(out) >= 3 else pts


def _refine(scene, spans, area: QRectF, seed: QPointF):
    """The coarse area (spans, 1 px = 1 unit) traced again finely. None if that fails."""
    coarse = _spans_path(spans).translated(area.topLeft())
    # Room past the coarse edge, enough to reach the middle of the thickest line near it,
    # also where two lines cross (the real-width lines keep the fine area itself closed)
    near = coarse.boundingRect().adjusted(-50, -50, 50, 50)
    widest = max(
        (
            i.style.width * (abs(i.sceneTransform().determinant()) ** 0.5)
            for i in scene.items()
            if isinstance(i, BLOCKING) and i.sceneBoundingRect().intersects(near)
        ),
        default=0.0,
    )
    room = FINE_ROOM + 1.5 * widest
    box = coarse.boundingRect().adjusted(-room - 1, -room - 1, room + 1, room + 1)
    scale = min(FINE_SCALE, (FINE_MAX_PIXELS / max(box.width() * box.height(), 1)) ** 0.5)
    if scale < 2:
        return None  # a very large area: the coarse tracing is fine at that size
    stroker = QPainterPathStroker()
    stroker.setWidth(2 * room)
    allowed = coarse.united(stroker.createStroke(coarse.simplified()))
    w, h, rows = _blocked_rows(scene, box, scale, allowed)
    sx, sy = int((seed.x() - box.left()) * scale), int((seed.y() - box.top()) * scale)
    if not (0 <= sx < w and 0 <= sy < h) or rows[sy][sx]:
        return None
    fine = _flood(rows, w, h, sx, sy)
    if not fine:
        return None
    traced = QPainterPath()
    traced.setFillRule(Qt.OddEvenFill)
    for poly in _polygons(fine, box.topLeft(), scale):
        traced.addPolygon(QPolygonF([QPointF(x, y) for x, y in poly]))
        traced.closeSubpath()
    if traced.isEmpty():
        return None
    # The area up to the middle of the lines, traced with hair-thin lines: it keeps the
    # extended corners from poking past a line's middle. (Where the middles of two lines do
    # not meet, it runs on past them; then it limits nothing, and the half width rule holds.)
    middle = None
    w, h, hair_rows = _blocked_rows(scene, box, scale, allowed, hair=True)
    if not hair_rows[sy][sx]:
        hair = _flood(hair_rows, w, h, sx, sy)
        if hair:
            middle = QPainterPath()
            middle.setFillRule(Qt.OddEvenFill)
            for poly in _polygons(hair, box.topLeft(), scale):
                middle.addPolygon(QPolygonF([QPointF(x, y) for x, y in poly]))
                middle.closeSubpath()
            edge = QPainterPathStroker()
            edge.setWidth(3 / scale)  # the hair line's own half width, and a bit
            middle = middle.united(edge.createStroke(middle))
    grown = _into_lines(scene, traced.simplified(), 1 / scale, middle)
    region = Region()
    # one clean outline (holes by odd-even, as the fill draws them; no overlapping copies)
    for poly in grown.simplified().toSubpathPolygons():
        pts = [(p.x(), p.y()) for p in poly]
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()
        pts = _simplify_ring(_drop_collinear(pts), 0.05)
        if len(pts) >= 3 and abs(_area(pts)) >= MIN_PIECE:
            region.append(tuple((round(x, 3), round(y, 3)) for x, y in pts))
    region.centered = True
    return region or None


def _into_lines(scene, area: QPainterPath, slack: float, middle=None) -> QPainterPath:
    """`area` (which stops at the edge of the lines around it) extended into those lines up
    to their middle: by half of each line's width, and only where the line is. So the line
    covers the new edge, and nothing reaches past a line into the next area. Corners are
    extended sharp (mitered), so a corner's tip lands where the two lines' middles meet;
    `middle` (when given) is the farthest the result may reach."""
    near = area.boundingRect()
    by_width: dict[float, QPainterPath] = {}  # the lines, by drawn width (scene units)
    for item in scene.items():
        if not isinstance(item, BLOCKING) or not _part_of_drawing(item):
            continue
        width = item.style.width * (abs(item.sceneTransform().determinant()) ** 0.5)
        if not item.sceneBoundingRect().adjusted(-width, -width, width, width).intersects(near):
            continue
        key = round(width, 3)
        outline = _drawn_outline(item, exact=True)
        # merged, not just added: where two lines overlap, added outlines cancel out
        by_width[key] = by_width[key].united(outline) if key in by_width else outline
    # The area a hair bigger (it is bordered by lines only, so it grows just under them):
    # it then overlaps the pieces in the lines, and they join without a seam.
    seam = QPainterPathStroker()
    seam.setWidth(2 * slack)
    result = area.united(seam.createStroke(area))
    for width, lines in by_width.items():
        stroker = QPainterPathStroker()
        stroker.setJoinStyle(Qt.MiterJoin)
        stroker.setMiterLimit(2)  # square-ish corners reach their tip; no long spikes
        stroker.setWidth(width + 2 * slack)  # reaches the middle (plus the tracing's slack)
        reach = area.united(stroker.createStroke(area))
        if middle is not None:
            reach = reach.intersected(middle)
        result = result.united(reach.intersected(lines))
    return result


def _area(pts) -> float:
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1])) / 2


def _drop_collinear(pts):
    n = len(pts)
    out = []
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) != 0:
            out.append(b)
    return out


def region_at(scene, point: QPointF):
    """Polygons of the closed area around `point` (scene coordinates). Raises FillError.

    The coarse pass is first made with 1 pixel thin lines: with lines drawn at least 2 pixels
    wide, a gap narrower than about 2 units (0.5 mm) between two lines was closed, and the
    strip behind it was left out of the area. The fine pass then traces the area with the
    lines at their real width. Only when the thin lines leave the area open (it is closed just
    by thick lines overlapping) or the fine pass fails, the coarse pass with wide lines is used."""
    area = PAGE.adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN)
    if not area.contains(point):
        raise FillError(tr("Click on the paper."))
    try:
        spans, seed = _coarse(scene, area, point, thin=True)
        polys = _refine(scene, spans, area, seed + area.topLeft())
        if polys:
            return polys
    except FillError:
        pass
    spans, seed = _coarse(scene, area, point, thin=False)
    polys = _refine(scene, spans, area, seed + area.topLeft()) or Region(
        _polygons(spans, area.topLeft())
    )
    if not polys:
        raise FillError(tr("The area is too small."))
    return polys


def _coarse(scene, area: QRectF, point: QPointF, thin: bool):
    """The coarse area around `point` (1 pixel per unit): its spans and the seed pixel's
    middle (image coordinates). Raises FillError."""
    w, h, rows = _blocked_rows(scene, area, thin=thin)
    sx, sy = int(point.x() - area.left()), int(point.y() - area.top())
    seed = QPointF(sx + 0.5, sy + 0.5)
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
            raise FillError(tr("Click inside a closed area, not on a line."))
        spans = None
        for _dist, x, y in sorted(seeds):
            spans = _flood(rows, w, h, x, y)
            if spans is not None:
                seed = QPointF(x + 0.5, y + 0.5)
                break
    if spans is None:
        raise FillError(tr("The area is not closed (it has a gap or no border)."))
    return spans, seed


def _drawn_outline(item, exact: bool = False, extra: float = 0.0) -> QPainterPath:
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
    width = item.style.width if exact else max(item.style.width, MIN_BLOCK_WIDTH)
    stroker.setWidth(width + extra)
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
        and not item.outline_path().isEmpty()  # an X has no inside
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
