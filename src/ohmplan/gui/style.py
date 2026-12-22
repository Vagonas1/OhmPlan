"""Line style: color, width, type (solid, dashed, dotted, and their two-color variants).

Every line is drawn as a base pen (`pen()`) and, for the two-color types, a second pen over it
(`stripe_pen()`). Lines and all shapes are painted this way, so every type works everywhere.

Dashes, dots and stripes are fitted to what they are drawn along (`line_strokes`,
`path_strokes`): a line starts and ends with a whole dash, every side of a shape too (so its
corners are closed), and a circle has a whole number of them.
"""

import math
from dataclasses import dataclass
from itertools import pairwise

from PySide6.QtCore import QLineF, QPointF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QTransform

SOLID, DASHED, DOTTED, STRIPED = "solid", "dashed", "dotted", "striped"
DASHED2, DOTTED2 = "dashed2", "dotted2"  # dashes / dots, with the gaps in the second color
TWO_COLOR = (STRIPED, DASHED2, DOTTED2)  # types that use the second color


DOT = 0.01  # length of a dot's dash, in line widths: almost nothing, its round ends show


def _fit(on: float, off: float, length: float, closed: bool = False) -> tuple[float, float]:
    """The dash and the gap, stretched or shrunk together so that a whole number of them fits
    on `length`: a dash at both ends (at least two dashes), or going round (`closed`)."""
    if closed:
        count = max(2, round(length / (on + off)))
        scale = length / (count * (on + off))
    else:
        count = max(2, round((length + off) / (on + off)))
        scale = length / (count * on + (count - 1) * off)
    return on * scale, off * scale


def _subpaths(path: QPainterPath) -> list[tuple[QPainterPath, list | None]]:
    """The separate pieces of a path, each with its corner points (None if it is curved)."""
    pieces = []
    i, n = 0, path.elementCount()
    while i < n:
        e = path.elementAt(i)
        if e.isMoveTo():
            pieces.append((QPainterPath(QPointF(e.x, e.y)), [QPointF(e.x, e.y)], [True]))
        elif e.isLineTo():
            pieces[-1][0].lineTo(e.x, e.y)
            pieces[-1][1].append(QPointF(e.x, e.y))
        else:  # a curve: two control points and its end
            b, c = path.elementAt(i + 1), path.elementAt(i + 2)
            pieces[-1][0].cubicTo(e.x, e.y, b.x, b.y, c.x, c.y)
            pieces[-1][1].append(QPointF(c.x, c.y))
            pieces[-1][2][0] = False
            i += 2
        i += 1
    return [(p, points if straight[0] else None) for p, points, straight in pieces]


def _flattened(path: QPainterPath) -> QPainterPath:
    """A curve as many short straight lines: their length is exact, a curve's is not."""
    fine = 20.0  # Qt flattens to about half a unit: done on a much larger copy
    out = QPainterPath()
    for polygon in path.toSubpathPolygons(QTransform.fromScale(fine, fine)):
        out.addPolygon(QTransform.fromScale(1 / fine, 1 / fine).map(polygon))
    return out


@dataclass(frozen=True)
class LineStyle:
    color: str = "#1a1a1a"
    width: float = 1.0  # scene units (1 = 0.25 mm)
    dash: str = SOLID
    color2: str = "#f7d117"  # second color, used only by the two-color types
    # A chosen spacing in scene units; None = the usual one, which grows with thick lines.
    dash_on: float | None = None  # length of a dash or stripe (dots have none)
    dash_off: float | None = None  # gap between dashes or stripes; from dot to dot

    def spacing(self) -> tuple[float, float]:
        """The dash and the gap in scene units, before they are fitted to a line."""
        w = self.width
        if self.dash == STRIPED:
            on = off = max(8.0, 3 * w)  # stripes of the second color every ~2 mm
        else:  # dash 3 mm, gap 2 mm (proportionally longer for thick lines)
            on, off = max(12.0, 4 * w), max(8.0, 2.5 * w)
        return (
            on if self.dash_on is None else self.dash_on,
            off if self.dash_off is None else self.dash_off,
        )

    def _pattern(self, pen: QPen, dash: str):
        """Dashes or dots on `pen` (Qt counts the pattern in pen widths)."""
        w = self.width
        on, off = self.spacing()
        if dash == DASHED:
            pen.setCapStyle(Qt.FlatCap)
            pen.setDashPattern([on / w, off / w])
        else:
            pen.setCapStyle(Qt.RoundCap)
            pen.setDashPattern([DOT, off / w])  # almost zero length + round cap = a dot

    def pen(self, alpha: int = 255) -> QPen:
        """The base pen. For dashes/dots with a second color it is a solid line in that
        color: the dashes or dots in the main color go over it (see stripe_pen)."""
        base = self.color2 if self.dash in (DASHED2, DOTTED2) else self.color
        color = QColor(base)
        color.setAlpha(alpha)
        pen = QPen(color, self.width)
        if self.dash in (DASHED, DOTTED):
            self._pattern(pen, self.dash)
        elif self.dash in TWO_COLOR:
            pen.setCapStyle(Qt.FlatCap)  # a solid base; the second pen goes over it
        else:
            pen.setCapStyle(Qt.RoundCap)
        return pen

    def stripe_pen(self) -> QPen | None:
        """The pen drawn over the base (None if the line is not two-color)."""
        if self.dash == STRIPED:
            on, off = self.spacing()
            pen = QPen(QColor(self.color2), self.width)
            pen.setCapStyle(Qt.FlatCap)
            pen.setDashPattern([on / self.width, off / self.width])
            return pen
        if self.dash in (DASHED2, DOTTED2):
            pen = QPen(QColor(self.color), self.width)
            self._pattern(pen, DASHED if self.dash == DASHED2 else DOTTED)
            return pen
        return None

    # --- drawing: (pen, line or path) to draw one after the other ---
    def line_strokes(self, line: QLineF) -> list[tuple[QPen, QLineF]]:
        """How to draw a straight line. Dashed and striped lines reach half their width past
        their ends, as solid ones do, so that two of them meeting make a closed corner."""
        base, over = self.pen(), self.stripe_pen()
        length = line.length()
        if self.dash == SOLID or length < 1e-6:
            return [(base, line)]
        more = (line.p2() - line.p1()) * (self.width / 2 / length)
        long = QLineF(line.p1() - more, line.p2() + more)
        dotted = self.dash in (DOTTED, DOTTED2)
        along = line if dotted else long
        pen = self._fitted(over or base, along.length())
        return [(base, long), (pen, along)] if over is not None else [(pen, along)]

    def path_strokes(self, path: QPainterPath) -> list[tuple[QPen, QPainterPath]]:
        """How to draw a path (a shape, an arc, a wave...)."""
        base, over = self.pen(), self.stripe_pen()
        if self.dash == SOLID:
            return [(base, path)]
        strokes = [(base, path)] if over is not None else []
        for piece, points in _subpaths(path):
            if points is None and self.dash in (DOTTED, DOTTED2):
                piece = _flattened(piece)  # measured exactly, or the last dot could be lost
            length = piece.length()
            if length < 1e-6:
                continue
            first, last = piece.elementAt(0), piece.currentPosition()
            closed = math.hypot(first.x - last.x(), first.y - last.y()) < 1e-3
            if points is not None and closed:
                strokes.append(self._around_corners(over or base, points))
            else:
                strokes.append((self._fitted(over or base, length, closed), piece))
        return strokes

    def _fitted(self, pen: QPen, length: float, closed: bool = False) -> QPen:
        """The pen with its pattern fitted to a line or curve of this length."""
        w = self.width
        on, off = (v * w for v in pen.dashPattern())
        if pen.capStyle() == Qt.RoundCap:  # dots: at both ends, not half cut off
            count = max(2 if closed else 1, round(length / (on + off)))
            # (a hair shorter, so the last dot is not lost to rounding)
            step = length / count if closed else (length * 0.9995 - on) / count
            off = max(step - on, on)
        else:
            on, off = _fit(on, off, length, closed)
        pen = QPen(pen)
        pen.setDashPattern([on / w, off / w])
        return pen

    def _around_corners(self, pen: QPen, points: list) -> tuple[QPen, QPainterPath]:
        """A closed shape with straight sides: every side is fitted on its own, with a dash
        around each corner (or a dot on it). The dashes are separate pieces of the path (Qt
        loses its place in a dash pattern as long as a whole shape's)."""
        on, off = (v * self.width for v in pen.dashPattern())
        dots = pen.capStyle() == Qt.RoundCap
        sides = [QLineF(a, b) for a, b in pairwise(points)]
        sides = [s for s in sides if s.length() > 1e-6]
        path = QPainterPath()
        fitted = []  # per side: length, dash and gap
        for side in sides:
            length = side.length()
            if dots:
                count = max(1, round(length / (on + off)))
                fitted.append((length, on, length / count - on))
            else:
                fitted.append((length, *_fit(on, off, length)))
        for i, (side, (length, a, b)) in enumerate(zip(sides, fitted)):
            count = round((length + (0 if dots else b)) / (a + b))
            for k in range(0 if dots else 1, count if dots else count - 1):
                start = k * (a + b)
                path.moveTo(side.pointAt(start / length))
                path.lineTo(side.pointAt((start + a) / length))
            if not dots:  # the dash around the corner at this side's start
                before, (its_length, its_dash, _gap) = sides[i - 1], fitted[i - 1]
                path.moveTo(before.pointAt(1 - its_dash / its_length))
                path.lineTo(side.p1())
                path.lineTo(side.pointAt(a / length))
        pen = QPen(pen)
        pen.setStyle(Qt.SolidLine)
        return pen, path
