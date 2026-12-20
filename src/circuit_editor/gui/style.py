"""Line style: color, width, type (solid, dashed, dotted, and their two-color variants).

Every line is drawn as a base pen (`pen()`) and, for the two-color types, a second pen over it
(`stripe_pen()`). Lines and all shapes are painted this way, so every type works everywhere.
"""

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPen

SOLID, DASHED, DOTTED, STRIPED = "solid", "dashed", "dotted", "striped"
DASHED2, DOTTED2 = "dashed2", "dotted2"  # dashes / dots, with the gaps in the second color
TWO_COLOR = (STRIPED, DASHED2, DOTTED2)  # types that use the second color


@dataclass(frozen=True)
class LineStyle:
    color: str = "#1a1a1a"
    width: float = 1.0  # scene units (1 = 0.25 mm)
    dash: str = SOLID
    color2: str = "#f7d117"  # second color, used only by the two-color types

    def _pattern(self, pen: QPen, dash: str):
        """Dashes or dots on `pen` (Qt counts the pattern in pen widths)."""
        w = self.width
        if dash == DASHED:
            # dash 3 mm, gap 2 mm (proportionally longer for thick lines)
            on, off = max(12.0, 4 * w), max(8.0, 2.5 * w)
            pen.setCapStyle(Qt.FlatCap)
            pen.setDashPattern([on / w, off / w])
        else:
            gap = max(8.0, 2.5 * w)
            pen.setCapStyle(Qt.RoundCap)
            pen.setDashPattern([0.01, gap / w])  # almost zero length + round cap = a dot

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
            length = max(8.0, 3 * self.width)  # stripes of the second color every ~2 mm
            pen = QPen(QColor(self.color2), self.width)
            pen.setCapStyle(Qt.FlatCap)
            pen.setDashPattern([length / self.width, length / self.width])
            return pen
        if self.dash in (DASHED2, DOTTED2):
            pen = QPen(QColor(self.color), self.width)
            self._pattern(pen, DASHED if self.dash == DASHED2 else DOTTED)
            return pen
        return None
