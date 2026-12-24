"""The options window: a few tabs, each with a "Back to usual" button."""

from dataclasses import fields, replace

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ohmplan.gui.style_controls import PALETTE
from ohmplan.io.options import (
    AUTOSAVE_MINUTES,
    MAX_TEXT,
    TEXT_SIZES_MM,
    WHEEL_SPEEDS,
    WIDTHS_MM,
    Options,
)
from ohmplan.language import LANGUAGES, tr

SPEED_NAMES = {0.5: tr("Slow"), 1.0: tr("Usual"), 1.5: tr("Fast"), 2.0: tr("Very fast")}
OTHER = "other"  # the last entry of the color list


def _color_icon(color: str) -> QIcon:
    pixmap = QPixmap(QSize(32, 16))
    pixmap.fill(QColor(color))
    return QIcon(pixmap)


class _ColorBox(QComboBox):
    """The usual colors, and "Other…" for any color."""

    def __init__(self):
        super().__init__()
        self.setIconSize(QSize(32, 16))
        for name, color in PALETTE:
            self.addItem(_color_icon(color), name, color)
        self.addItem(tr("Other…"), OTHER)
        self._last = PALETTE[0][1]
        self.activated.connect(self._picked)

    def set_color(self, color: str):
        if self.findData(color) < 0:
            self.insertItem(self.count() - 1, _color_icon(color), color, color)
        self.setCurrentIndex(self.findData(color))
        self._last = color

    def color(self) -> str:
        return self._last

    def _picked(self, _index):
        if self.currentData() != OTHER:
            self._last = self.currentData()
            return
        color = QColorDialog.getColor(QColor(self._last), self, tr("Line color"))
        self.set_color(color.name() if color.isValid() else self._last)


def _choice(entries) -> QComboBox:
    """A list of (text, value)."""
    box = QComboBox()
    for text, value in entries:
        box.addItem(text, value)
    return box


class OptionsDialog(QDialog):
    def __init__(self, parent, options: Options):
        super().__init__(parent)
        self.setWindowTitle(tr("Options"))
        self._options = options
        self.widgets: dict[str, QWidget] = {}  # by the name of the option
        self.reset_buttons: dict[str, QPushButton] = {}
        self.tabs = QTabWidget()

        languages = [(tr("Like the system"), "auto"), *((n, k) for k, n in LANGUAGES.items())]
        self._tab(
            tr("General"),
            tr("Another language is used after OhmPlan is started again."),
            [(tr("Language:"), "language", _choice(languages))],
        )
        self._tab(
            tr("Drawing"),
            "",
            [
                (tr("Thickness of new lines:"), "line_width_mm", _choice(self._mm(WIDTHS_MM))),
                (tr("Color of new lines:"), "line_color", _ColorBox()),
                (tr("Size of new text:"), "text_mm", _choice(self._mm(TEXT_SIZES_MM))),
                (
                    tr("Grid:"),
                    "grid",
                    _choice([(tr("Dots"), "dots"), (tr("Lines"), "lines"), (tr("Hidden"), "none")]),
                ),
                (
                    tr("Grid strength:"),
                    "grid_strength",
                    _choice(
                        [(tr("Light"), "light"), (tr("Usual"), "normal"), (tr("Strong"), "strong")]
                    ),
                ),
                (
                    tr("Names of new symbols:"),
                    "names",
                    _choice(
                        [("E1, E2, E3…", "plain"), ("-E1, -E2, -E3…", "minus"), (tr("None"), "off")]
                    ),
                ),
                ("", "terminals", QCheckBox(tr("Contact numbers on new symbols (13/14, A1/A2)"))),
                ("", "links", QCheckBox(tr("Show next to a coil where its contacts are"))),
                ("", "hints", QCheckBox(tr("Show at the bottom which keys work"))),
                ("", "crosshair", QCheckBox(tr("Big crosshair while drawing with the pen"))),
                ("", "guides", QCheckBox(tr("Show distances and snap to equal spacing"))),
                ("", "connect", QCheckBox(tr("Snap the ends of symbols and wires together"))),
                ("", "follow", QCheckBox(tr("Wires follow a symbol when it is moved"))),
            ],
        )
        self._tab(
            tr("Mouse"),
            "",
            [
                (
                    tr("Turn the wheel forward to:"),
                    "wheel_reversed",
                    _choice([(tr("Zoom in"), False), (tr("Zoom out"), True)]),
                ),
                (
                    tr("Zoom speed:"),
                    "wheel_speed",
                    _choice([(SPEED_NAMES[s], s) for s in WHEEL_SPEEDS]),
                ),
            ],
        )
        company, drawn_by = QLineEdit(), QLineEdit()
        company.setPlaceholderText(tr("e.g. your company or school"))
        drawn_by.setPlaceholderText(tr("your name"))
        for edit in (company, drawn_by):
            edit.setMaxLength(MAX_TEXT)
        self._tab(
            tr("Title block"),
            tr("Every new project starts with these. Projects you already have stay as they are."),
            [(tr("Company:"), "company", company), (tr("Drawn by:"), "drawn_by", drawn_by)],
        )
        minutes = [
            (
                tr("Never")
                if m == 0
                else tr("Every {m} minutes", m=m)
                if m > 1
                else tr("Every minute"),
                m,
            )
            for m in AUTOSAVE_MINUTES
        ]
        self._tab(
            tr("Autosave"),
            tr(
                "OhmPlan keeps a safety copy of unsaved work and offers it after a crash. "
                "Your own file only changes when you save."
            ),
            [(tr("Make a safety copy:"), "autosave_minutes", _choice(minutes))],
        )

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        layout.addWidget(buttons)
        self.setMinimumWidth(480)
        self._show(options, self.widgets)
        self.widgets["grid"].currentIndexChanged.connect(self._update_enabled)
        self._update_enabled()

    @staticmethod
    def _mm(values):
        return [(f"{v:g} mm", v) for v in values]

    def _tab(self, title: str, note: str, rows):
        page = QWidget()
        layout = QVBoxLayout(page)
        if note:
            label = QLabel(note)
            label.setWordWrap(True)
            layout.addWidget(label)
        form = QFormLayout()
        layout.addLayout(form)
        for text, name, widget in rows:
            self.widgets[name] = widget
            form.addRow(text, widget)
        layout.addStretch(1)
        reset = QPushButton(tr("Back to usual"))
        reset.setToolTip(tr('Sets everything under "{title}" back', title=title))
        reset.setAutoDefault(False)
        names = [name for _text, name, _widget in rows]
        reset.clicked.connect(lambda: self._show(Options(), names))
        self.reset_buttons[title] = reset
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(reset)
        layout.addLayout(row)
        self.tabs.addTab(page, title)

    def _update_enabled(self, *_):
        self.widgets["grid_strength"].setEnabled(self.widgets["grid"].currentData() != "none")

    def _show(self, options: Options, names):
        for name in names:
            widget, value = self.widgets[name], getattr(options, name)
            if isinstance(widget, _ColorBox):
                widget.set_color(value)
            elif isinstance(widget, QComboBox):
                widget.setCurrentIndex(widget.findData(value))
            elif isinstance(widget, QCheckBox):
                widget.setChecked(value)
            else:
                widget.setText(value)

    def value(self) -> Options:
        out = {}
        for f in fields(Options):
            widget = self.widgets[f.name]
            if isinstance(widget, _ColorBox):
                out[f.name] = widget.color()
            elif isinstance(widget, QComboBox):
                out[f.name] = widget.currentData()
            elif isinstance(widget, QCheckBox):
                out[f.name] = widget.isChecked()
            else:
                out[f.name] = widget.text().strip()
        return replace(self._options, **out)
