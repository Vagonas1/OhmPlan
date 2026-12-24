"""The symbol part of the panel on the right: shown when exactly one placed symbol is selected.

Its name (E1) and its fields (Nennstrom 16 A, Bemessungsfehlerstrom 30 mA...) can be changed
here; each change is one undo step. The texts themselves are moved by dragging them on the
drawing; "Reset text positions" puts them back next to the symbol.
"""

from dataclasses import replace

import shiboken6
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ohmplan.gui.commands import SymbolTextsCommand
from ohmplan.gui.connect import terminal_ends
from ohmplan.gui.items import MAX_FIELDS, SymbolField, SymbolItem
from ohmplan.gui.naming import name_key, renumbered, symbols_named
from ohmplan.gui.style_controls import heading
from ohmplan.io.symbol_library import MAX_FIELD_TEXT, MAX_TERMINAL_TEXT, MAX_TERMINALS
from ohmplan.language import tr

ROW_APART = 10.0  # ends this far apart (in height) are in different rows of numbers
MIN_TEXT_PERCENT, MAX_TEXT_PERCENT = 20, 500


class SymbolProps(QWidget):
    changed = Signal()  # another symbol (or none) is shown: the panel may open or close

    def __init__(self, scene, parent=None):
        super().__init__(parent)
        self.scene = None
        self.item: SymbolItem | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 10)
        layout.setSpacing(4)
        layout.addWidget(heading(tr("Symbol")))
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-style: italic;")
        layout.addWidget(self.title)

        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Name")))
        self.name = QLineEdit()
        self.name.setMaxLength(40)
        self.name.setPlaceholderText(tr("e.g. E1"))
        self.name.setToolTip(tr("The name shown next to the symbol (Betriebsmittelkennzeichen)"))
        self.name.editingFinished.connect(self._apply)
        row.addWidget(self.name, 1)
        layout.addLayout(row)

        # the size of the name and values (they also grow with the symbol)
        srow = QHBoxLayout()
        srow.addWidget(QLabel(tr("Text size")))
        self.text_size = QSpinBox()
        self.text_size.setRange(MIN_TEXT_PERCENT, MAX_TEXT_PERCENT)
        self.text_size.setSingleStep(10)
        self.text_size.setSuffix(" %")
        self.text_size.setKeyboardTracking(False)  # typed: taken when done, not per digit
        self.text_size.setToolTip(
            tr("Size of the name and values. They also grow and shrink\nwhen the symbol is scaled.")
        )
        self.text_size.valueChanged.connect(lambda _v: self._apply())
        srow.addWidget(self.text_size, 1)
        layout.addLayout(srow)

        # the numbers at its ends, laid out like the ends themselves
        self.numbers_heading = heading(tr("Contact numbers"))
        layout.addWidget(self.numbers_heading)
        self.numbers_grid = QGridLayout()
        self.numbers_grid.setSpacing(3)
        layout.addLayout(self.numbers_grid)
        self.numbers: list[QLineEdit] = []

        layout.addWidget(heading(tr("Fields")))
        hint = QLabel(tr("The ticked values are shown next to the symbol."))
        hint.setWordWrap(True)
        hint.setStyleSheet("font-size: 11px;")
        layout.addWidget(hint)
        self.grid = QGridLayout()
        self.grid.setSpacing(3)
        self.grid.setColumnStretch(0, 1)
        layout.addLayout(self.grid)
        self.rows: list[tuple[QLineEdit, QLineEdit, QCheckBox, QToolButton]] = []

        self.add_btn = QPushButton(tr("Add field"))
        self.add_btn.setToolTip(tr("A value shown next to the symbol, e.g. Nennstrom 16 A"))
        self.add_btn.clicked.connect(lambda: self.add_field())  # not its checked state
        layout.addWidget(self.add_btn)
        self.reset_btn = QPushButton(tr("Reset text positions"))
        self.reset_btn.setToolTip(tr("Puts the name and values back next to the symbol"))
        self.reset_btn.clicked.connect(self.reset_positions)
        layout.addWidget(self.reset_btn)
        drag = QLabel(tr("Drag a name or value on the drawing to move it."))
        drag.setWordWrap(True)
        drag.setStyleSheet("font-size: 11px;")
        layout.addWidget(drag)
        self.set_scene(scene)

    # --- following the selection ---
    def set_scene(self, scene):
        if self.scene is not None and shiboken6.isValid(self.scene):
            self.finish()  # (another page: what is typed belongs to the old one)
            self.scene.selectionChanged.disconnect(self.refresh)
            self.scene.undo_stack.indexChanged.disconnect(self.refresh)
        self.scene = scene
        scene.selectionChanged.connect(self.refresh)
        scene.undo_stack.indexChanged.connect(self.refresh)
        self.refresh()

    def _selected_symbol(self):
        if not shiboken6.isValid(self.scene):
            return None  # the page is being closed (a project was opened)
        items = [i for i in self.scene.selectedItems() if i.parentItem() is None]
        if len(items) == 1 and isinstance(items[0], SymbolItem):
            return items[0]
        return None

    def refresh(self, *_):
        item = self._selected_symbol()
        changed = item is not self.item
        self.item = item
        if item is None:
            if changed:
                self.changed.emit()
            return
        texts = item.texts()
        self.title.setText(item.definition.name)

        def show_text(edit, text):  # what is being typed right now stays
            if changed or not (edit.hasFocus() and edit.isModified()):
                edit.setText(text)

        show_text(self.name, texts.ref)
        self.text_size.blockSignals(True)
        self.text_size.setValue(round(texts.size * 100))
        self.text_size.blockSignals(False)
        if len(self.rows) != len(texts.fields) or changed:
            self._build_rows(texts.fields)
        if changed or len(self.numbers) != self._end_count():
            self._build_numbers()
        for n, edit in enumerate(self.numbers):
            show_text(edit, texts.terminals[n] if n < len(texts.terminals) else "")
        if len(self.rows) == len(texts.fields):
            for (label, value, show, _rm), f in zip(self.rows, texts.fields):
                show_text(label, f.label)
                show_text(value, f.value)
                show.blockSignals(True)
                show.setChecked(f.show)
                show.blockSignals(False)
        self.add_btn.setEnabled(len(texts.fields) < MAX_FIELDS)
        self.reset_btn.setEnabled(texts.reset_positions() != texts)
        if changed:
            self.changed.emit()

    def _end_count(self) -> int:
        """How many numbers the symbol can have."""
        ends = len(terminal_ends(self.item))
        return min(max(ends, len(self.item.texts().terminals)), MAX_TERMINALS)

    def _build_numbers(self):
        for edit in self.numbers:
            self.numbers_grid.removeWidget(edit)
            edit.deleteLater()
        self.numbers = []
        ys = [p.y() for p in terminal_ends(self.item)]
        row = column = 0
        for n in range(self._end_count()):
            if 0 < n < len(ys) and ys[n] - ys[n - 1] > ROW_APART:
                row, column = row + 1, 0
            edit = QLineEdit()
            edit.setMaxLength(MAX_TERMINAL_TEXT)
            edit.setMinimumWidth(24)
            edit.setAlignment(Qt.AlignCenter)
            edit.setToolTip(tr("The number at this end, e.g. 13 or A1. Empty: none."))
            edit.editingFinished.connect(self._apply)
            self.numbers_grid.addWidget(edit, row, column)
            self.numbers.append(edit)
            column += 1
        self.numbers_heading.setVisible(bool(self.numbers))

    def _build_rows(self, fields):
        for widgets in self.rows:
            for w in widgets:
                self.grid.removeWidget(w)
                w.deleteLater()
        for row in range(self.grid.rowCount()):
            self.grid.setRowMinimumHeight(row, 0)
        self.rows = []
        for n, f in enumerate(fields):
            label = QLineEdit(f.label)
            label.setPlaceholderText(tr("Name"))
            label.setMaxLength(MAX_FIELD_TEXT)
            label.setToolTip(tr("What the value is, e.g. Nennstrom (not shown on the drawing)"))
            value = QLineEdit(f.value)
            value.setPlaceholderText(tr("Value"))
            value.setMaxLength(MAX_FIELD_TEXT)
            value.setToolTip(tr("Shown next to the symbol, e.g. 16 A"))
            show = QCheckBox()
            show.setChecked(f.show)
            show.setToolTip(tr("Show the value on the drawing"))
            remove = QToolButton()
            remove.setText("×")
            remove.setAutoRaise(True)
            remove.setToolTip(tr("Remove this field"))
            label.editingFinished.connect(self._apply)
            value.editingFinished.connect(self._apply)
            show.toggled.connect(lambda _on: self._apply())
            remove.clicked.connect(lambda _=False, i=n: self.remove_field(i))
            # the field's name on top (long names fit), its value under it
            top = 3 * n
            if n:
                self.grid.setRowMinimumHeight(top - 1, 6)
            self.grid.addWidget(label, top, 0)
            self.grid.addWidget(show, top, 1)
            self.grid.addWidget(remove, top, 2)
            self.grid.addWidget(value, top + 1, 0, 1, 3)
            self.rows.append((label, value, show, remove))

    # --- changes (one undo step each) ---
    def _push(self, new, text=tr("Change symbol")):
        item = self.item
        if item is None or new == item.texts():
            return
        self.scene.undo_stack.push(SymbolTextsCommand(item, item.texts(), new, text))

    def _apply(self):
        """Takes what is typed in the panel."""
        item = self.item
        if item is None:
            return
        old = item.texts()
        for edit in (self.name, *self.numbers, *(e for row in self.rows for e in row[:2])):
            edit.setModified(False)  # taken now, no longer being typed
        fields = []
        for (label, value, show, _rm), f in zip(self.rows, old.fields):
            fields.append(
                replace(
                    f,
                    label=" ".join(label.text().split()),
                    value=" ".join(value.text().split()),
                    show=show.isChecked(),
                )
            )
        ref = " ".join(self.name.text().split())
        new = replace(old, ref=ref, fields=tuple(fields), terminals=self._typed_numbers())
        if name_key(ref) != name_key(old.ref) and new.terminals == old.terminals:
            # now a contact of this device: numbers that its other contacts do not have
            same = [i for i in symbols_named(self.scene.pages(), ref) if i is not item]
            new = renumbered(new, same)
        size = self.text_size.value() / 100
        if abs(size - old.size) > 1e-9:
            new = replace(new, size=size)
        self._push(new)

    def finish(self):
        """Takes what is typed but not finished with Enter, e.g. before saving."""
        if self.item is not None and self.scene.has(self.item):
            self.text_size.interpretText()
            self._apply()

    def _typed_numbers(self) -> tuple[str, ...]:
        def without_empty_end(numbers):
            numbers = list(numbers)
            while numbers and not numbers[-1]:
                numbers.pop()
            return tuple(numbers)

        typed = without_empty_end(" ".join(e.text().split()) for e in self.numbers)
        old = self.item.texts().terminals
        return old if typed == without_empty_end(old) else typed

    def add_field(self, label: str = "", value: str = ""):
        if not isinstance(label, str) or not isinstance(value, str):
            label, value = "", ""
        if self.item is None or len(self.item.fields()) >= MAX_FIELDS:
            return
        old = self.item.texts()
        self._push(replace(old, fields=(*old.fields, SymbolField(label, value))), tr("Add field"))
        if self.rows:
            self.rows[-1][0].setFocus()

    def remove_field(self, index: int):
        if self.item is None:
            return
        old = self.item.texts()
        fields = tuple(f for i, f in enumerate(old.fields) if i != index)
        self._push(replace(old, fields=fields), tr("Remove field"))

    def reset_positions(self):
        if self.item is not None:
            self._push(self.item.texts().reset_positions(), tr("Reset text positions"))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._apply()
            return
        super().keyPressEvent(event)
