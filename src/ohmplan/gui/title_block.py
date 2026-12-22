"""Title block: a frame around the paper and a box in its lower right corner with the
company, project, who drew it, the date and the page number ("2 / 5").

Along the top of the frame run letters (A to H), down its left side numbers (1 to 8):
"Look at D6" means column D, row 6.

It belongs to the project (the same on every page); the page number follows the order of
the page tabs and changes by itself. It is drawn over the drawing, on screen and on paper,
and is not part of the drawing (it cannot be selected or moved). Edit it with the
Title block button in the menu bar or by double-clicking it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from PySide6.QtCore import QDate, QLocale, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ohmplan import language
from ohmplan.gui.constants import MM, PAGE
from ohmplan.language import tr

MAX_TEXT = 120  # longest text in a field

# Layout (scene units, 1 mm = 4): the outer frame line hugs the paper edge (printing scales
# the whole sheet into the printer's printable area, so nothing is cut off), then the
# coordinate band, then the inner frame line around the drawing area; the box sits in the
# drawing area's lower right corner
EDGE = 2 * MM
OUTER = PAGE.adjusted(EDGE, EDGE, -EDGE, -EDGE)
BAND = 5 * MM
FRAME = OUTER.adjusted(BAND, BAND, 0, 0)  # the band runs along the top and the left only
COLUMNS = "ABCDEFGH"  # across
ROWS = 8  # down: 1 to 8
ZONE_SIZE = 3 * MM  # height of the coordinate letters and numbers
BOX_W, ROW1, ROW3 = 130 * MM, 10 * MM, 7 * MM  # width; height of the top and the other rows
PER_ROW = 3  # cells in each of the lower rows

INK = QColor("#1a1a1a")
CAPTION = QColor("#6b7280")
CAPTION_SIZE = 1.6 * MM
PAD = 1.0 * MM
MAX_FIELDS = 12  # your own fields

# The fields every title block has: key, caption (each can be switched off)
BUILT_IN = (
    ("company", tr("Company")),
    ("project", tr("Project")),
    ("drawn_by", tr("Drawn by")),
    ("date", tr("Date")),
    ("page", tr("Page")),
)


@dataclass(frozen=True)
class TitleBlock:
    show: bool = True
    company: str = ""
    drawn_by: str = ""
    date: str = ""
    project: str = ""  # empty: the project's file name
    hidden: tuple = ()  # keys of built-in fields switched off
    fields: tuple = ()  # your own fields: (caption, text, shown)


FIELDS = ("company", "drawn_by", "date", "project")


def date_locale() -> QLocale:
    """How dates are written: as the system does, but the German way in the German program."""
    system = QLocale.system()
    if language.current == "de" and system.language() != QLocale.German:
        return QLocale(QLocale.German, QLocale.Germany)
    return system


def today() -> str:
    return date_locale().toString(QDate.currentDate(), QLocale.ShortFormat)


def new_title_block(previous: TitleBlock | None = None) -> TitleBlock:
    """For a new project: shown, dated today; company, name and your own fields (with
    their texts) stay from the last project."""
    if previous is None:
        return TitleBlock(date=today())
    return replace(previous, show=True, date=today(), project="")


def _layout(block: TitleBlock):
    """(caption, key, rect, text size, bold) of every cell shown. The company and project
    share the tall top row; the other fields follow in rows of PER_ROW, the page number
    last. The box stands on the frame's lower right corner and grows upward."""
    top = [
        (caption, key, size, bold)
        for key, caption, size, bold in (
            ("company", tr("Company"), 4.0 * MM, True),
            ("project", tr("Project"), 3.5 * MM, False),
        )
        if key not in block.hidden
    ]
    rest = [(c, k, 2.8 * MM, False) for k, c in BUILT_IN[2:4] if k not in block.hidden]
    rest += [(c, f"field{i}", 2.8 * MM, False) for i, (c, _t, on) in enumerate(block.fields) if on]
    if "page" not in block.hidden:
        rest.append((tr("Page"), "page", 2.8 * MM, False))
    rows = ([(top, ROW1)] if top else []) + [
        (rest[i : i + PER_ROW], ROW3) for i in range(0, len(rest), PER_ROW)
    ]
    height = sum(h for _cells, h in rows)
    x0, y = FRAME.right() - BOX_W, FRAME.bottom() - height
    out = []
    for cells, h in rows:
        w = BOX_W / len(cells)
        for n, (caption, key, size, bold) in enumerate(cells):
            out.append((caption, key, QRectF(x0 + n * w, y, w, h), size, bold))
        y += h
    return out


def box_rect(block: TitleBlock) -> QRectF:
    """Where the box is (empty when every field is switched off)."""
    cells = _layout(block)
    if not cells:
        return QRectF()
    rect = QRectF(cells[0][2])
    for _c, _k, r, _s, _b in cells[1:]:
        rect = rect.united(r)
    return rect


def _text(painter, rect: QRectF, text: str, size: float, bold=False, color=INK, top=False):
    """Text of height `size` (scene units) in `rect`: at its top, or at its bottom; cut off
    with "…" when too long. (Fonts take whole pixel sizes, so the text is drawn large and
    scaled down: sharp at every zoom.)"""
    if not text:
        return
    big = 100.0
    k = size / big
    font = QFont()
    font.setPixelSize(int(big))
    font.setBold(bold)
    metrics = QFontMetricsF(font)
    width = (rect.width() - 2 * PAD) / k
    shown = metrics.elidedText(text, Qt.ElideRight, width)
    painter.save()
    painter.setFont(font)
    painter.setPen(color)
    if top:
        at = QPointF(rect.left() + PAD, rect.top() + PAD * 0.6)
    else:
        at = QPointF(rect.left() + PAD, rect.bottom() - PAD * 0.8 - size * 1.15)
    painter.translate(at)
    painter.scale(k, k)
    painter.drawText(QPointF(0, metrics.ascent()), shown)
    painter.restore()


def _draw_zones(painter, thin: QPen):
    """The band between the two frame lines: dividing ticks and the coordinates."""
    col_w, row_h = FRAME.width() / len(COLUMNS), FRAME.height() / ROWS
    painter.setPen(thin)
    for i in range(1, len(COLUMNS)):
        x = FRAME.left() + i * col_w
        painter.drawLine(QPointF(x, OUTER.top()), QPointF(x, FRAME.top()))
    for i in range(1, ROWS):
        y = FRAME.top() + i * row_h
        painter.drawLine(QPointF(OUTER.left(), y), QPointF(FRAME.left(), y))
    labels = []
    for i, letter in enumerate(COLUMNS):
        x = FRAME.left() + i * col_w
        labels.append((QRectF(x, OUTER.top(), col_w, BAND), letter))
    for i in range(ROWS):
        y = FRAME.top() + i * row_h
        labels.append((QRectF(OUTER.left(), y, BAND, row_h), str(i + 1)))
    big = 100.0
    k = ZONE_SIZE / big
    font = QFont()
    font.setPixelSize(int(big))
    painter.setFont(font)
    painter.setPen(INK)
    for rect, text in labels:
        painter.save()
        painter.translate(rect.center())
        painter.scale(k, k)
        painter.drawText(QRectF(-big, -big, 2 * big, 2 * big), Qt.AlignCenter, text)
        painter.restore()


def draw_title_block(painter, block: TitleBlock, values: dict):
    """Draws the frame and the box. `values`: the text of each cell by key (company,
    project, drawn_by, date, page, field0, field1...)."""
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing, True)
    frame_pen = QPen(INK, 0.5 * MM)
    frame_pen.setJoinStyle(Qt.MiterJoin)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(INK, 0.35 * MM))
    painter.drawRect(OUTER)
    painter.setPen(frame_pen)
    painter.drawRect(FRAME)
    _draw_zones(painter, QPen(INK, 0.25 * MM))
    box = box_rect(block)
    if box.isEmpty():
        painter.restore()
        return
    # the box covers the drawing below it
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#ffffff"))
    painter.drawRect(box)
    thin = QPen(INK, 0.25 * MM)
    painter.setBrush(Qt.NoBrush)
    for caption, key, rect, size, bold in _layout(block):
        painter.setPen(thin)
        painter.drawRect(rect)
        _text(painter, rect, caption, CAPTION_SIZE, color=CAPTION, top=True)
        _text(painter, rect, values.get(key, ""), size, bold)
    painter.setPen(frame_pen)
    painter.drawRect(box)
    painter.restore()


class TitleBlockDialog(QDialog):
    """Every field of the title block in one list: tick it to show it, type its text. Add
    fields of your own (e.g. Checked by, Revision) with "Add field"."""

    def __init__(self, parent, block: TitleBlock, project_title: str):
        super().__init__(parent)
        self.setWindowTitle(tr("Title block"))
        outer = QVBoxLayout(self)
        self.show_box = QCheckBox(tr("Show the frame and title block on every page"))
        self.show_box.setChecked(block.show)
        outer.addWidget(self.show_box)

        self._fields_box = QWidget()
        self._grid = QGridLayout(self._fields_box)
        self._grid.setContentsMargins(0, 6, 0, 0)
        self._grid.setColumnStretch(2, 1)
        head = QLabel(tr("Show"))
        head.setStyleSheet("color: #6b7280;")
        self._grid.addWidget(head, 0, 0)
        outer.addWidget(self._fields_box)

        self.checks: dict[str, QCheckBox] = {}
        self.edits: dict[str, QLineEdit] = {}
        hints = {
            "company": tr("e.g. your company's name"),
            "project": project_title,
            "drawn_by": tr("your name"),
            "date": today(),
        }
        for row, (key, caption) in enumerate(BUILT_IN, start=1):
            check = QCheckBox()
            check.setChecked(key not in block.hidden)
            check.setToolTip(tr("Show {caption} in the title block", caption=caption))
            self.checks[key] = check
            self._grid.addWidget(check, row, 0)
            self._grid.addWidget(QLabel(caption + ":"), row, 1)
            if key == "page":
                auto = QLabel(tr("1 / 3 … (counts by itself, in the order of the page tabs)"))
                auto.setStyleSheet("color: #6b7280;")
                self._grid.addWidget(auto, row, 2, 1, 2)
                continue
            edit = QLineEdit(getattr(block, key))
            edit.setMaxLength(MAX_TEXT)
            edit.setPlaceholderText(hints[key])
            self.edits[key] = edit
            self._grid.addWidget(edit, row, 2)
            if key == "date":
                today_button = QPushButton(tr("Today"))
                today_button.clicked.connect(lambda: self.edits["date"].setText(today()))
                self._grid.addWidget(today_button, row, 3)
        self._next_row = len(BUILT_IN) + 1
        self.extra: list[tuple[QCheckBox, QLineEdit, QLineEdit, QPushButton]] = []
        for caption, text, shown in block.fields:
            self.add_field(caption, text, shown)

        self.add_button = QPushButton(tr("+ Add field"))
        self.add_button.setToolTip(tr("A field of your own, e.g. Checked by, Revision, Customer"))
        self.add_button.clicked.connect(lambda: self.add_field(focus=True))
        add_row = QHBoxLayout()
        add_row.addWidget(self.add_button)
        add_row.addStretch(1)
        outer.addLayout(add_row)
        self._update_add_button()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.show_box.toggled.connect(self._fields_box.setEnabled)
        self.show_box.toggled.connect(lambda _on: self._update_add_button())
        self._fields_box.setEnabled(block.show)
        self.edits["company"].setFocus()
        self.setMinimumWidth(520)

    def add_field(self, caption: str = "", text: str = "", shown: bool = True, focus=False):
        """A row for a field of your own: show it, its name, its text, and ✕ to remove it."""
        if len(self.extra) >= MAX_FIELDS:
            return
        check = QCheckBox()
        check.setChecked(shown)
        name = QLineEdit(caption)
        name.setMaxLength(40)
        name.setPlaceholderText(tr("Name, e.g. Checked by"))
        value = QLineEdit(text)
        value.setMaxLength(MAX_TEXT)
        remove = QPushButton("✕")
        remove.setToolTip(tr("Remove this field"))
        remove.setFixedWidth(32)
        row = self._next_row
        self._next_row += 1
        for col, widget in enumerate((check, name, value, remove)):
            self._grid.addWidget(widget, row, col)
        entry = (check, name, value, remove)
        self.extra.append(entry)
        remove.clicked.connect(lambda: self.remove_field(entry))
        self._update_add_button()
        if focus:
            name.setFocus()

    def remove_field(self, entry):
        self.extra.remove(entry)
        for widget in entry:
            self._grid.removeWidget(widget)
            widget.deleteLater()
        self._update_add_button()

    def _update_add_button(self):
        if hasattr(self, "add_button"):
            self.add_button.setEnabled(self.show_box.isChecked() and len(self.extra) < MAX_FIELDS)

    def value(self) -> TitleBlock:
        texts = {k: e.text().strip() for k, e in self.edits.items()}
        hidden = tuple(k for k, check in self.checks.items() if not check.isChecked())
        fields = tuple(
            (name.text().strip() or tr("Field"), value.text().strip(), check.isChecked())
            for check, name, value, _remove in self.extra
            if name.text().strip() or value.text().strip()  # empty rows are dropped
        )
        return TitleBlock(show=self.show_box.isChecked(), hidden=hidden, fields=fields, **texts)
