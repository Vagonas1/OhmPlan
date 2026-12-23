"""The hint bar at the bottom of the window: which keys and clicks do something right now.

Every tool says what is possible in its `hints`: a list of (keys, what they do), the most
important first. A key that is held lights up, so one sees that it does something.
"""

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPalette, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ohmplan.language import tr

# How keys and mouse actions are written on the drawn keys
CLICK, RIGHT, DRAG = tr("Click"), tr("Right click"), tr("Drag")
SHIFT, CTRL, SPACE = tr("Shift"), tr("Ctrl"), tr("Space")
WHEEL, ENTER, DELETE = tr("Wheel"), tr("Enter"), tr("Del")
HELD = {Qt.ShiftModifier: SHIFT, Qt.ControlModifier: CTRL}
MOST = 6  # more hints than this are not read

Hint = tuple[tuple[str, ...], str]


def hint(text: str, *keys: str) -> Hint:
    """`keys` are pressed together, e.g. hint("...", CTRL, DRAG)."""
    return keys, text


class HintBar(QWidget):
    """Draws the hints in one row, in the middle under the drawing. What does not fit is left out, from the end."""

    GAP, INNER, SPACE = 20, 7, 6  # between hints; inside a key; between a key and its text
    ACTIVE = QColor("#1a73e8")

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.hints: list[Hint] = []
        self.held: frozenset[str] = frozenset()
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        view.activity.connect(self.refresh)
        view.installEventFilter(self)  # the middle moves when the Symbols panel opens
        self.refresh()

    def refresh(self):
        """Something happened on the drawing: other hints may be right now."""
        hints = self.view.hints()[:MOST]
        held = frozenset(name for key, name in HELD.items() if self.view.modifiers & key)
        if (hints, held) != (self.hints, self.held):
            self.hints, self.held = hints, held
            self.setAccessibleName(" · ".join(f"{'+'.join(k)}: {t}" for k, t in hints))
            self.update()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Resize, QEvent.Move):
            self.update()
        return super().eventFilter(obj, event)

    def sizeHint(self):
        return QSize(100, self.fontMetrics().height() + 10)

    def minimumSizeHint(self):
        return QSize(0, self.sizeHint().height())

    def _width(self, keys, text) -> float:
        fm = QFontMetricsF(self.font())
        caps = sum(fm.horizontalAdvance(k) + 2 * self.INNER for k in keys)
        plus = (len(keys) - 1) * (fm.horizontalAdvance("+") + 6)
        return caps + plus + self.SPACE + fm.horizontalAdvance(text)

    def shown(self) -> list[Hint]:
        """The hints there is room for."""
        x, out = 8.0, []
        for keys, text in self.hints:
            x += self._width(keys, text)
            if x > self.width():
                break
            out.append((keys, text))
            x += self.GAP
        return out

    def left(self) -> float:
        """Where the first hint starts, so that all of them are in the middle."""
        shown = self.shown()
        width = sum(self._width(*h) for h in shown) + self.GAP * max(0, len(shown) - 1)
        middle = self.mapFromGlobal(self.view.mapToGlobal(QPoint(self.view.width() // 2, 0))).x()
        return max(8.0, min(middle - width / 2, self.width() - 8 - width))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        fm = QFontMetricsF(self.font())
        ink = self.palette().color(QPalette.WindowText)
        line = QColor(ink)
        line.setAlpha(120)
        face = self.palette().color(QPalette.Base)
        x, h = self.left(), self.height()
        cap = fm.height() + 4
        for keys, text in self.shown():
            for n, key in enumerate(keys):
                if n:
                    w = fm.horizontalAdvance("+") + 6
                    painter.setPen(ink)
                    painter.drawText(QRectF(x, 0, w, h), Qt.AlignCenter, "+")
                    x += w
                w = fm.horizontalAdvance(key) + 2 * self.INNER
                box = QRectF(x + 0.5, (h - cap) / 2, w - 1, cap)
                on = key in self.held
                painter.setPen(QPen(self.ACTIVE if on else line, 1))
                painter.setBrush(self.ACTIVE if on else face)
                painter.drawRoundedRect(box, 4, 4)
                painter.setPen(QColor("#ffffff") if on else ink)
                painter.drawText(box, Qt.AlignCenter, key)
                x += w
            x += self.SPACE
            w = fm.horizontalAdvance(text)
            painter.setPen(ink)
            painter.drawText(QRectF(x, 0, w + 2, h), Qt.AlignLeft | Qt.AlignVCenter, text)
            x += w + self.GAP
        painter.end()
