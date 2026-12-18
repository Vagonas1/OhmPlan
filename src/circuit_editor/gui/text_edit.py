"""A small text editor that appears right on the canvas."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QFrame, QPlainTextEdit


class TextEditor(QPlainTextEdit):
    """Enter = done, Shift+Enter = new line, Esc = cancel. Clicking outside = done."""

    committed = Signal()
    cancelled = Signal()

    def __init__(self, parent, text: str, color: str, pixel_size: float):
        super().__init__(parent)
        self._done = False
        font = QFont()
        font.setPixelSize(max(12, int(pixel_size)))
        self.setFont(font)
        self.setFrameShape(QFrame.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(3)
        # Light text gets a dark background so it stays readable
        bg = "rgba(40,40,40,235)" if QColor(color).lightness() > 200 else "rgba(255,255,255,235)"
        self.setStyleSheet(
            f"QPlainTextEdit {{ background: {bg}; color: {color}; border: 1px solid #1a73e8; }}"
        )
        self.setPlainText(text)
        self.moveCursor(self.textCursor().MoveOperation.End)
        self.document().contentsChanged.connect(self._fit)
        self._fit()

    def set_pixel_size(self, pixel_size: float):
        font = self.font()
        font.setPixelSize(max(12, int(pixel_size)))
        self.setFont(font)
        self._fit()

    def _fit(self):
        # (QPlainTextEdit gives the document height in lines, so it is measured by the font)
        fm = self.fontMetrics()
        lines = self.toPlainText().split("\n")
        width = max(fm.horizontalAdvance(line) for line in lines) + 6 + 12
        height = fm.lineSpacing() * len(lines) + 6 + 4
        self.resize(max(48, width), height)

    def finish(self):
        """Mark it as done, so losing focus does not report it a second time."""
        self._done = True

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier):
                self.insertPlainText("\n")
            elif not self._done:
                self.committed.emit()
            return
        if event.key() == Qt.Key_Escape:
            if not self._done:
                self.cancelled.emit()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if not self._done:
            self.committed.emit()
