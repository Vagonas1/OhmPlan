"""File → Parts list: what is needed to build the drawing, counted from its symbols.

Symbols that are the same and have the same values are one line: 3 × LS-Schalter, B 16 A. The
coil and the contacts of a relay (all named K1) are one part. Earth, a wire going up and other
symbols without a letter, name and values are not parts.
"""

import csv
import io
import re
from collections import defaultdict
from dataclasses import dataclass, field

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ohmplan.gui.links import is_coil
from ohmplan.gui.naming import name_key
from ohmplan.gui.title_block import date_locale
from ohmplan.language import tr


@dataclass
class Part:
    name: str  # of the symbol, e.g. "Leitungsschutzschalter (LS)"
    values: str  # "B, 16 A"
    count: int = 0
    refs: list[str] = field(default_factory=list)  # F1, F2…


def _natural(text: str) -> list:
    """Sorts F2 before F10."""
    return [
        (0, int(t), "") if t.isdecimal() else (1, 0, t)
        for t in re.split(r"(\d+)", text.casefold().lstrip("-"))
        if t
    ]


def _devices(symbols) -> list:
    """One symbol for each device: the coil and its contacts, all named K1, are one."""
    named, out = defaultdict(list), []
    for item in symbols:
        if item.ref():
            named[name_key(item.ref())].append(item)
        else:
            out.append(item)
    for parts in named.values():
        out += _parts_of_one_name(parts)
    return out


def _parts_of_one_name(items) -> list:
    """What symbols with the same name count as. Different ones (or contacts) are pieces of one
    device: its coil stands for it, or else the piece drawn most often that is not a contact.
    Equal ones, e.g. three fuses named F1, are all needed."""
    coil = next((i for i in items if is_coil(i)), None)
    if coil is not None:
        return [coil]
    names = [i.definition.name for i in items]
    if len(set(names)) == 1 and not items[0].definition.contact:
        return items
    return [min(items, key=lambda i: (bool(i.definition.contact), -names.count(i.definition.name)))]


def parts_list(scenes) -> tuple[list[Part], int]:
    """The parts on these pages, sorted by their names, and how many symbols were left out."""
    symbols = [
        i
        for scene in scenes
        for i in sorted(scene.symbols(), key=lambda i: (round(i.y()), round(i.x())))
    ]
    parts: dict[tuple, Part] = {}
    left_out = 0
    for item in _devices(symbols):
        values = ", ".join(f.value for f in item.fields() if f.value)
        if not (item.ref() or values or item.definition.letter):
            left_out += 1
            continue
        name = item.definition.name
        part = parts.setdefault((name.casefold(), values.casefold()), Part(name, values))
        part.count += 1
        if item.ref() and item.ref() not in part.refs:
            part.refs.append(item.ref())
    for part in parts.values():
        part.refs.sort(key=_natural)
    order = sorted(
        parts.values(),
        key=lambda p: (not p.refs, _natural(p.refs[0]) if p.refs else [], p.name, p.values),
    )
    return order, left_out


def headers() -> list[str]:
    return [tr("Quantity"), tr("Part"), tr("Values"), tr("Names")]


def table_text(parts: list[Part], separator: str) -> str:
    """The list for a spreadsheet. (Names without their minus: "-F1" would be a formula.)"""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=separator, lineterminator="\n")
    writer.writerow(headers())
    for p in parts:
        writer.writerow([p.count, p.name, p.values, ", ".join(r.lstrip("-") for r in p.refs)])
    return out.getvalue()


def save_csv(path, parts: list[Part]):
    """For Excel and LibreOffice: where numbers have a decimal comma they expect semicolons.
    Raises OSError."""
    separator = ";" if QLocale(date_locale()).decimalPoint() == "," else ","
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(table_text(parts, separator).replace("\n", "\r\n"))


class PartsDialog(QDialog):
    def __init__(self, parent, parts: list[Part], left_out: int, save):
        """`save`: called for the button "Save as table"."""
        super().__init__(parent)
        self.setWindowTitle(tr("Parts list"))
        self.parts = parts
        layout = QVBoxLayout(self)
        if not parts:
            layout.addWidget(QLabel(tr("There are no parts in this project yet.")))
        self.table = QTableWidget(len(parts), 4)
        self.table.setHorizontalHeaderLabels(headers())
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(True)
        for row, p in enumerate(parts):
            for column, text in enumerate((str(p.count), p.name, p.values, ", ".join(p.refs))):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                if column == 0:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, column, cell)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setVisible(bool(parts))
        layout.addWidget(self.table, 1)
        hint = tr("Values such as 16 A come from the fields of a symbol (panel on the right).")
        hint += "\n" + tr("Different symbols with the same name (K1) are one part.")
        if left_out:
            hint += "\n" + tr(
                "Not counted: {count} without a letter, a name or values, e.g. earth.",
                count=left_out,
            )
        note = QLabel(hint)
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        self.copy_btn = buttons.addButton(tr("Copy"), QDialogButtonBox.ActionRole)
        self.copy_btn.setToolTip(tr("To paste it into a spreadsheet or a text"))
        self.copy_btn.clicked.connect(self.copy)
        self.save_btn = buttons.addButton(tr("Save as table…"), QDialogButtonBox.ActionRole)
        self.save_btn.clicked.connect(save)
        for button in (self.copy_btn, self.save_btn):
            button.setEnabled(bool(parts))
            button.setAutoDefault(False)
        layout.addWidget(buttons)
        self.resize(760, 420 if parts else 140)

    def copy(self):
        QGuiApplication.clipboard().setText(table_text(self.parts, "\t"))
