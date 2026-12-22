"""Line thickness, line shape and line color: a section of the panel on the left.

If lines or shapes are selected, a change applies to them (with undo).
If nothing is selected, it changes the look of what is drawn next.
The two-color line shapes (stripes, dashes, dots) also show a row for the second color.
Text and filled areas only have a color, so for them only the colors are shown.
"""

import math
from dataclasses import replace
from types import SimpleNamespace

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QColorDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ohmplan.gui.commands import SPACING_TEXT, StyleCommand, TextColorCommand, TransformItemsCommand
from ohmplan.gui.constants import MM
from ohmplan.gui.icons import sample_icon, swatch_icon
from ohmplan.gui.items import STYLED, DotItem, FillItem, TextItem
from ohmplan.gui.style import DASHED, DASHED2, DOTTED, DOTTED2, SOLID, STRIPED, TWO_COLOR
from ohmplan.language import tr

PALETTE = [
    (tr("Black"), "#1a1a1a"),
    (tr("Gray"), "#5f6368"),
    (tr("Red"), "#d93025"),
    (tr("Orange"), "#e37400"),
    (tr("Yellow"), "#f7d117"),
    (tr("Green"), "#188038"),
    (tr("Blue"), "#1a73e8"),
    (tr("Purple"), "#9334e6"),
]
PALETTE_2 = [*PALETTE, (tr("White"), "#ffffff")]
WIDTHS_MM = [0.25, 0.5, 0.75, 1.0, 1.5, 2.0]
DASHES = [
    (SOLID, tr("Solid")),
    (DASHED, tr("Dashed")),
    (DOTTED, tr("Dotted")),
    (STRIPED, tr("Two-color (stripes)")),
    (DASHED2, tr("Dashed, two-color")),
    (DOTTED2, tr("Dotted, two-color")),
]
SAMPLE = QSize(64, 18)
TEXT_SIZES_MM = [2.5, 3.5, 5.0, 7.0, 10.0, 14.0]  # the usual text heights on drawings
TEXT_STEP_MM = 0.5  # the − and + buttons
TEXT_MIN_MM, TEXT_MAX_MM = 1.0, 100.0
SPACING_STEP_MM = 0.25  # the − and + buttons of the dash length and the gap
SPACING_MIN_MM, SPACING_MAX_MM = 0.25, 50.0


def heading(text: str) -> QLabel:
    label = QLabel(text)
    font = label.font()
    font.setBold(True)
    label.setFont(font)
    return label


def _checkable(tip: str, icon=None, text="") -> QToolButton:
    btn = QToolButton()
    btn.setToolTip(tip)
    btn.setCheckable(True)
    btn.setAutoRaise(True)
    if icon is not None:
        btn.setIcon(icon)
    if text:
        btn.setText(text)
    return btn


def _step_button(text: str, tip: str, slot) -> QToolButton:
    btn = QToolButton()
    btn.setText(text)
    btn.setToolTip(tip)
    btn.setAutoRaise(True)
    btn.setFixedSize(32, 28)
    font = btn.font()
    font.setPointSizeF(font.pointSizeF() * 1.3)
    font.setBold(True)
    btn.setFont(font)
    btn.clicked.connect(lambda: slot())
    return btn


class StyleControls(QWidget):
    """The line options. `mode` "line" shows all of them, "color" only the colors."""

    changed = Signal()  # the selection or the shown style changed (the panel may need updating)
    text_size_changed = Signal(float)  # new text size (scene units), for the text being typed

    def __init__(self, scene, parent=None):
        super().__init__(parent)
        self.scene = None
        self.mode = "line"
        self._color_buttons: dict[str, QToolButton] = {}
        self._color2_buttons: dict[str, QToolButton] = {}
        self._width_buttons: dict[float, QToolButton] = {}
        self._dash_buttons: dict[str, QToolButton] = {}
        self._text_size_buttons: dict[float, QToolButton] = {}
        self.editing_text_size = lambda: None  # size of the text being typed (set by the window)
        ink = QApplication.palette().color(QPalette.WindowText).name()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Thickness
        self.width_box = QWidget()
        box = QVBoxLayout(self.width_box)
        box.setContentsMargins(0, 0, 0, 6)
        box.addWidget(heading(tr("Line thickness")))
        grid = QGridLayout()
        grid.setSpacing(2)
        group = QButtonGroup(self)
        for n, mm in enumerate(WIDTHS_MM):
            units = mm * MM
            btn = _checkable(f"{mm:g} mm", sample_icon(ink, units, SOLID, SAMPLE, 1.2))
            btn.setIconSize(SAMPLE)
            btn.clicked.connect(lambda _=False, w=units: self.apply(width=w))
            group.addButton(btn)
            grid.addWidget(btn, n // 2, n % 2)
            self._width_buttons[units] = btn
        box.addLayout(grid)
        layout.addWidget(self.width_box)

        # Line shape
        self.dash_box = QWidget()
        box = QVBoxLayout(self.dash_box)
        box.setContentsMargins(0, 0, 0, 6)
        box.addWidget(heading(tr("Line shape")))
        grid = QGridLayout()
        grid.setSpacing(2)
        group = QButtonGroup(self)
        for n, (key, name) in enumerate(DASHES):
            btn = _checkable(name, sample_icon(ink, 5, key, SAMPLE, 1.0, "#8a9099"))
            btn.setIconSize(SAMPLE)
            btn.clicked.connect(lambda _=False, k=key: self.pick_dash(k))
            group.addButton(btn)
            grid.addWidget(btn, n // 2, n % 2)
            self._dash_buttons[key] = btn
        box.addLayout(grid)
        layout.addWidget(self.dash_box)

        # Spacing of dashes, dots and stripes (hidden for solid lines)
        self.spacing_box = QWidget()
        box = QVBoxLayout(self.spacing_box)
        box.setContentsMargins(0, 0, 0, 6)
        box.setSpacing(2)
        box.addWidget(heading(tr("Spacing")))
        self.spacing_rows: dict[str, SimpleNamespace] = {}
        for field in ("dash_on", "dash_off"):
            row = SimpleNamespace(
                widget=QWidget(),
                name=QLabel(),
                value=QLabel(),
                less=_step_button(
                    "−",
                    tr("Shorter ({spacing_step_mm:g} mm)", spacing_step_mm=SPACING_STEP_MM),
                    lambda f=field: self.step_spacing(f, -1),
                ),
                more=_step_button(
                    "+",
                    tr("Longer ({spacing_step_mm:g} mm)", spacing_step_mm=SPACING_STEP_MM),
                    lambda f=field: self.step_spacing(f, 1),
                ),
            )
            line = QHBoxLayout(row.widget)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(2)
            line.addWidget(row.name, 1)
            line.addWidget(row.less)
            row.value.setAlignment(Qt.AlignCenter)
            row.value.setMinimumWidth(62)
            line.addWidget(row.value)
            line.addWidget(row.more)
            for btn in (row.less, row.more):
                btn.setAutoRepeat(True)  # hold it down to go on
            box.addWidget(row.widget)
            self.spacing_rows[field] = row
        self.usual_spacing_btn = QToolButton()
        self.usual_spacing_btn.setText(tr("Usual spacing"))
        self.usual_spacing_btn.setToolTip(tr("Back to the spacing that fits the line thickness"))
        self.usual_spacing_btn.setAutoRaise(True)
        self.usual_spacing_btn.clicked.connect(lambda: self._set_spacing(None, None))
        box.addWidget(self.usual_spacing_btn)
        layout.addWidget(self.spacing_box)
        self._spacings: dict[str, tuple] = {}  # line shape -> the spacing last chosen for it

        # Text size (for the Text tool and selected text), before the color
        self.text_box = QWidget()
        box = QVBoxLayout(self.text_box)
        box.setContentsMargins(0, 0, 0, 6)
        box.addWidget(heading(tr("Text size")))
        grid = QGridLayout()
        grid.setSpacing(2)
        group = QButtonGroup(self)
        for n, mm in enumerate(TEXT_SIZES_MM):
            btn = _checkable(tr("Text {mm:g} mm high", mm=mm), text=f"{mm:g} mm")
            btn.clicked.connect(lambda _=False, s=mm * MM: self.apply_text_size(s))
            group.addButton(btn)
            grid.addWidget(btn, n // 3, n % 3)
            self._text_size_buttons[mm * MM] = btn
        box.addLayout(grid)
        row = QHBoxLayout()
        row.setSpacing(2)
        self.text_smaller_btn = _step_button(
            "−",
            tr("Smaller ({text_step_mm:g} mm)", text_step_mm=TEXT_STEP_MM),
            lambda: self.step_text_size(-1),
        )
        self.text_size_label = QLabel()
        self.text_size_label.setAlignment(Qt.AlignCenter)
        self.text_bigger_btn = _step_button(
            "+",
            tr("Bigger ({text_step_mm:g} mm)", text_step_mm=TEXT_STEP_MM),
            lambda: self.step_text_size(1),
        )
        row.addWidget(self.text_smaller_btn)
        row.addWidget(self.text_size_label, 1)
        row.addWidget(self.text_bigger_btn)
        box.addLayout(row)
        self.text_box.setVisible(False)  # the panel shows it when text is involved
        layout.addWidget(self.text_box)

        # Color
        self.color_title = heading(tr("Line color"))
        layout.addWidget(self.color_title)
        self.other_color_btn = self._swatches(layout, "color", PALETTE, self._color_buttons)

        # Second color (only for the "Two-color" line shape)
        self.color2_box = QWidget()
        box = QVBoxLayout(self.color2_box)
        box.setContentsMargins(0, 6, 0, 0)
        box.addWidget(heading(tr("Second color")))
        self.other_color2_btn = self._swatches(box, "color2", PALETTE_2, self._color2_buttons)
        layout.addWidget(self.color2_box)

        self.set_scene(scene)

    def _swatches(self, layout, field, palette, store) -> QToolButton:
        grid = QGridLayout()
        grid.setSpacing(2)
        group = QButtonGroup(self)
        for n, (name, hex_) in enumerate(palette):
            btn = _checkable(name, swatch_icon(hex_, 22))
            btn.setIconSize(QSize(22, 22))
            btn.clicked.connect(lambda _=False, c=hex_: self.apply(**{field: c}))
            group.addButton(btn)
            grid.addWidget(btn, n // 4, n % 4)
            store[hex_] = btn
        layout.addLayout(grid)
        other = QToolButton()
        other.setText(tr("Other color…"))
        other.setToolTip(tr("Pick any color"))
        other.setAutoRaise(True)
        other.clicked.connect(lambda: self._pick_custom(field))
        layout.addWidget(other)
        return other

    def set_scene(self, scene):
        """Follow another page: show and change the style of what is selected there."""
        if scene is self.scene:
            return
        if self.scene is not None:
            self.scene.selectionChanged.disconnect(self.refresh)
            self.scene.undo_stack.indexChanged.disconnect(self.refresh)
        self.scene = scene
        scene.selectionChanged.connect(self.refresh)
        scene.undo_stack.indexChanged.connect(self.refresh)
        self.refresh()

    def set_mode(self, mode: str):
        """ "line": thickness, shape and colors; "color": only the color (text, fills)."""
        self.mode = mode
        self.refresh()

    # --- what is selected ---
    def _selected_wires(self):
        return [i for i in self.scene.selectedItems() if isinstance(i, STYLED)]

    def _selected_texts(self):
        kinds = (TextItem, FillItem, DotItem)
        return [i for i in self.scene.selectedItems() if isinstance(i, kinds)]

    def _selected_text_items(self):
        return [i for i in self.scene.selectedItems() if isinstance(i, TextItem)]

    def has_selected_text(self) -> bool:
        return bool(self._selected_text_items())

    def current_text_size(self) -> float:
        """Size of the first selected text, else of the text being typed, else of new text
        (scene units)."""
        texts = self._selected_text_items()
        if texts:
            return texts[0].geometry().size
        typing = self.editing_text_size()
        return typing if typing is not None else self.scene.text_size

    def apply_text_size(self, size: float):
        """Selected text gets this size (with undo); with no text selected, the text being
        typed and new text do."""
        size = round(min(TEXT_MAX_MM * MM, max(TEXT_MIN_MM * MM, size)), 3)
        texts = self._selected_text_items()
        if texts:
            old = [t.geometry() for t in texts]
            new = [replace(g, size=size) for g in old]
            if new != old:
                self.scene.undo_stack.push(TransformItemsCommand(texts, old, new, tr("Text size")))
        else:
            self.scene.text_size = size
            self.text_size_changed.emit(size)
        self.refresh()

    def step_text_size(self, direction: int):
        """− / +: half a millimeter smaller or bigger (on the half-millimeter steps)."""
        mm = self.current_text_size() / MM
        steps = mm / TEXT_STEP_MM
        steps = math.floor(steps + 1e-6) + 1 if direction > 0 else math.ceil(steps - 1e-6) - 1
        self.apply_text_size(steps * TEXT_STEP_MM * MM)

    def selection_kind(self) -> str | None:
        """ "line" if lines or shapes are selected, "color" if only text, fills or dots,
        else None."""
        if self._selected_wires():
            return "line"
        if self._selected_texts():
            return "color"
        return None

    def current(self):
        """The style shown: of the first selected line, otherwise of new lines."""
        wires = self._selected_wires()
        if wires:
            return wires[0].style
        texts = self._selected_texts()
        if texts:
            return replace(self.scene.pen_style, color=texts[0].color)
        return self.scene.pen_style

    def apply(self, **changes):
        """Selected elements are changed (with undo); with nothing selected, new lines are.
        Text and filled areas only have a color: width, type and second color do not apply."""
        wires, texts = self._selected_wires(), self._selected_texts()
        if not wires and not texts:
            self.scene.pen_style = replace(self.scene.pen_style, **changes)
            self.refresh()
            return
        commands = []
        if wires:
            old = [w.style for w in wires]
            new = [replace(s, **changes) for s in old]
            if set(changes) == {"dash_on", "dash_off"}:  # solid lines have no spacing
                new = [s if s.dash == SOLID else n for s, n in zip(old, new)]
            if new != old:
                text = (
                    SPACING_TEXT if set(changes) == {"dash_on", "dash_off"} else tr("Change style")
                )
                commands.append(StyleCommand(wires, old, new, text))
        if texts and "color" in changes:
            old = [t.color for t in texts]
            new = [changes["color"]] * len(texts)
            if new != old:
                commands.append(TextColorCommand(texts, old, new))
        stack = self.scene.undo_stack
        if len(commands) > 1:
            stack.beginMacro(tr("Change style"))
        for command in commands:
            stack.push(command)
        if len(commands) > 1:
            stack.endMacro()
        self.refresh()

    # --- line shape and spacing ---
    def pick_dash(self, dash: str):
        """Another line shape, with the spacing last chosen for it (else the usual one)."""
        shown = [w.style for w in self._selected_wires()] or [self.current()]
        if all(st.dash == dash for st in shown):
            self.refresh()  # already so: it keeps its own spacing
            return
        on, off = self._spacings.get(dash, (None, None))
        self.apply(dash=dash, dash_on=on, dash_off=off)

    def step_spacing(self, field: str, direction: int):
        """− / +: a quarter of a millimeter shorter or longer, on the quarter steps."""
        st = self.current()
        on, off = st.spacing()
        steps = (on if field == "dash_on" else off) / MM / SPACING_STEP_MM
        steps = math.floor(steps + 1e-6) + 1 if direction > 0 else math.ceil(steps - 1e-6) - 1
        mm = min(SPACING_MAX_MM, max(SPACING_MIN_MM, steps * SPACING_STEP_MM))
        chosen = {"dash_on": st.dash_on, "dash_off": st.dash_off, field: mm * MM}
        self._set_spacing(chosen["dash_on"], chosen["dash_off"])

    def _set_spacing(self, on: float | None, off: float | None):
        self._spacings[self.current().dash] = (on, off)
        self.apply(dash_on=on, dash_off=off)

    def _pick_custom(self, field):
        button = self.other_color2_btn if field == "color2" else self.other_color_btn
        color = QColorDialog.getColor(QColor(getattr(self.current(), field)), button, tr("Color"))
        if color.isValid():
            self.apply(**{field: color.name()})

    def refresh(self, *_):
        try:
            self._refresh()
        except RuntimeError:  # Qt objects are already destroyed (window closing)
            return
        self.changed.emit()

    def _refresh(self):
        st = self.current()
        line = self.mode == "line"
        self.width_box.setVisible(line)
        self.dash_box.setVisible(line)
        self.spacing_box.setVisible(line and st.dash != SOLID)
        dots = st.dash in (DOTTED, DOTTED2)
        self.spacing_rows["dash_on"].widget.setVisible(not dots)
        self.spacing_rows["dash_on"].name.setText(
            tr("Stripe") if st.dash == STRIPED else tr("Dash")
        )
        self.spacing_rows["dash_off"].name.setText(tr("Dot to dot") if dots else tr("Gap"))
        for row, value in zip(self.spacing_rows.values(), st.spacing()):
            row.value.setText(f"{value / MM:.4g} mm")
            row.less.setEnabled(value / MM > SPACING_MIN_MM + 1e-6)
            row.more.setEnabled(value / MM < SPACING_MAX_MM - 1e-6)
        self.usual_spacing_btn.setEnabled((st.dash_on, st.dash_off) != (None, None))
        self.color_title.setText(tr("Line color") if line else tr("Color"))
        self.color2_box.setVisible(line and st.dash in TWO_COLOR)
        for buttons, value in (
            (self._color_buttons, st.color.lower()),
            (self._color2_buttons, st.color2.lower()),
        ):
            for hex_, btn in buttons.items():
                self._check(btn, hex_.lower() == value)
        for units, btn in self._width_buttons.items():
            self._check(btn, abs(units - st.width) < 1e-6)
        for key, btn in self._dash_buttons.items():
            self._check(btn, key == st.dash)
        size = self.current_text_size()
        for units, btn in self._text_size_buttons.items():
            self._check(btn, abs(units - size) < 1e-6)
        self.text_size_label.setText(f"{size / MM:g} mm")
        self.text_smaller_btn.setEnabled(size / MM > TEXT_MIN_MM + 1e-6)
        self.text_bigger_btn.setEnabled(size / MM < TEXT_MAX_MM - 1e-6)

    @staticmethod
    def _check(btn: QToolButton, on: bool):
        """Checks or unchecks one button of an exclusive group (unchecking all is allowed)."""
        group = btn.group()
        if group is not None and not on and btn.isChecked():
            group.setExclusive(False)
            btn.setChecked(False)
            group.setExclusive(True)
        else:
            btn.setChecked(on)
