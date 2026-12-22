"""The panel on the right of the drawing.

It shows the shapes (when the Shapes button is used), a selected symbol's name and fields,
and the line options: thickness, shape and color (while drawing, or when lines and shapes
are selected), and hides when none applies. It floats over the drawing's right edge, its full height, so the drawing never moves
when it opens.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ohmplan.gui.style_controls import StyleControls, heading
from ohmplan.gui.symbol_props import SymbolProps

# tools listed under Shapes, in this order
SHAPE_TOOLS = (
    "circle",
    "ellipse",
    "semicircle",
    "halfellipse",
    "arc",
    "rect",
    "triangle",
    "diamond",
    "hexagon",
    "cross",
    "curve",
    "arrow",
)
# tools that draw lines: they show all line options
LINE_TOOLS = ("pen", *SHAPE_TOOLS)
# tools that only use a color
COLOR_TOOLS = ("bucket", "text", "dot")
WIDTH = 230


class SidePanel(QFrame):
    def __init__(self, scene, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setFixedWidth(WIDTH)
        self.setAutoFillBackground(True)  # not see-through: it lies over the drawing

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        self.shapes_box = QWidget()
        box = QVBoxLayout(self.shapes_box)
        box.setContentsMargins(0, 0, 0, 10)
        box.addWidget(heading("Shapes"))
        self._shape_grid = QGridLayout()
        self._shape_grid.setSpacing(2)
        box.addLayout(self._shape_grid)
        self.shape_buttons: dict[str, QToolButton] = {}
        layout.addWidget(self.shapes_box)

        self.symbol = SymbolProps(scene)
        layout.addWidget(self.symbol)

        self.style = StyleControls(scene)
        layout.addWidget(self.style)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    def add_shape(self, key: str, action):
        """A button for a shape tool; it follows the tool's action (checked = in use)."""
        btn = QToolButton()
        btn.setDefaultAction(action)
        btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        btn.setIconSize(QSize(22, 22))
        btn.setAutoRaise(True)
        btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        n = len(self.shape_buttons)
        self._shape_grid.addWidget(btn, n // 2, n % 2)
        self.shape_buttons[key] = btn

    def update_for(self, tool_key: str) -> bool:
        """Shows what fits the tool in use and the selection. Returns whether anything shows."""
        shapes = tool_key in SHAPE_TOOLS
        mode = self.style.selection_kind()
        if mode is None:
            if tool_key in LINE_TOOLS:
                mode = "line"
            elif tool_key in COLOR_TOOLS:
                mode = "color"
        self.shapes_box.setVisible(shapes)
        symbol = self.symbol.item is not None
        self.symbol.setVisible(symbol)
        text = tool_key == "text" or self.style.has_selected_text()
        self.style.text_box.setVisible(text)
        self.style.setVisible(mode is not None)
        if mode is not None and mode != self.style.mode:
            self.style.set_mode(mode)
        return shapes or symbol or mode is not None
