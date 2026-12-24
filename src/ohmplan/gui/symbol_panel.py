"""Symbols panel: pick a library, see its symbols in folders (click a folder to open it),
search them, save the selection as a symbol, rename symbols (F2), import/export symbols, and
create, rename or delete libraries and folders. Drag a symbol onto a folder to move it there."""

from pathlib import Path

from PySide6.QtCore import QRectF, QRegularExpression, QSize, Qt, QUrl, Signal
from PySide6.QtGui import (
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
    QRegularExpressionValidator,
    QShortcut,
)
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGraphicsScene,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QStyle,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ohmplan.gui.commands import ExplodeCommand
from ohmplan.gui.constants import snap
from ohmplan.gui.items import TRANSFORMABLE, SymbolItem, SymbolTexts, explodable
from ohmplan.gui.serialize import bounds, scene_primitives, shifted
from ohmplan.io.symbol_library import (
    MAX_FOLDER_DEPTH,
    SymbolError,
    check_folder_path,
    check_library_name,
    parent_folder,
)
from ohmplan.language import tr

THUMB = QSize(72, 44)
EMPTY_HINT = tr("No libraries yet.\nClick New… to create one.")


def thumbnail(symbol) -> QIcon:
    scene = QGraphicsScene()
    item = SymbolItem(symbol, texts=SymbolTexts())  # only its drawing
    scene.addItem(item)
    rect = item.scene_bounds().adjusted(-6, -6, 6, 6)
    pm = QPixmap(THUMB * 2)
    pm.fill(Qt.white)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    scene.render(p, QRectF(pm.rect()), rect, Qt.KeepAspectRatio)
    p.end()
    return QIcon(pm)


FOLDER = "folder"  # kind of a tree row (stored with Qt.UserRole + 1)
SYMBOL = "symbol"
NO_FOLDER = tr("(no folder)")


def shown_path(path: str) -> str:
    """A folder path as people read it: "Aufgelöst / Schaltgeräte"."""
    return path.replace("/", " / ")


class SymbolTree(QTreeWidget):
    """The symbols of a library: folders that open with a click, symbols with pictures.
    A symbol can be dragged onto a folder (or onto empty space: out of its folder)."""

    dropped = Signal(str, str)  # symbol id, target folder ("" = no folder)

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setIconSize(THUMB)
        self.setIndentation(16)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QTreeWidget.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)

    @staticmethod
    def target_folder(item) -> str:
        """The folder a drop on `item` means: the folder itself, the folder of a symbol in
        it, or "" (no folder) for a symbol at the top or empty space."""
        if item is None:
            return ""
        if item.data(0, Qt.UserRole + 1) == FOLDER:
            return item.data(0, Qt.UserRole)
        parent = item.parent()
        return parent.data(0, Qt.UserRole) if parent is not None else ""

    def dropEvent(self, event):
        dragged = self.currentItem()
        if dragged is None or dragged.data(0, Qt.UserRole + 1) != SYMBOL:
            event.ignore()
            return
        target = self.itemAt(event.position().toPoint())
        event.setDropAction(Qt.IgnoreAction)  # the panel moves the file and rebuilds the tree
        event.accept()
        self.dropped.emit(dragged.data(0, Qt.UserRole), self.target_folder(target))


def _letter_edit(letter: str = "") -> QLineEdit:
    """A box for the Kennbuchstabe: only A to Z, always capitals."""
    edit = QLineEdit(letter)
    edit.setValidator(QRegularExpressionValidator(QRegularExpression("[A-Za-z]{0,3}"), edit))
    edit.textEdited.connect(lambda t: edit.setText(t.upper()))
    edit.setPlaceholderText(tr("e.g. E"))
    edit.setToolTip(
        tr(
            "Placed symbols are named with this letter and a number: E1, E2, E3…\nEmpty: no automatic name."
        )
    )
    return edit


class SaveSymbolDialog(QDialog):
    def __init__(self, parent, library, libraries, current, folder=""):
        super().__init__(parent)
        self._lib = library
        self.setWindowTitle(tr("Save as symbol"))
        form = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setMaxLength(80)
        self.name.setPlaceholderText(tr("e.g. Resistor"))
        self.library = QComboBox()
        self.library.setEditable(True)  # typing a new name creates a new library
        self.library.addItems(libraries)
        self.library.setCurrentText(current or "")
        self.library.lineEdit().setPlaceholderText(tr("Library name"))
        self.folder = QComboBox()
        self.folder.setEditable(True)  # typing a new name creates a new folder
        self.folder.lineEdit().setPlaceholderText(tr("No folder"))
        self.folder.setToolTip(tr("A folder in the library, e.g. Resistors (empty: no folder)"))
        self._fill_folders(folder)
        self.letter = _letter_edit()
        form.addRow(tr("Name:"), self.name)
        form.addRow(tr("Letter:"), self.letter)
        form.addRow(tr("Library:"), self.library)
        form.addRow(tr("Folder:"), self.folder)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self._ok = buttons.button(QDialogButtonBox.Ok)
        self.name.textChanged.connect(self._check)
        self.library.currentTextChanged.connect(self._check)
        self.library.currentTextChanged.connect(lambda _t: self._fill_folders(""))
        self._check()

    def _fill_folders(self, select: str):
        self.folder.blockSignals(True)
        self.folder.clear()
        self.folder.addItem("")  # no folder
        self.folder.addItems(self._lib.folders(self.library.currentText().strip()))
        self.folder.setCurrentText(select or "")
        self.folder.blockSignals(False)

    def _check(self, *_):
        self._ok.setEnabled(bool(self.name.text().strip() and self.library.currentText().strip()))

    def values(self) -> tuple[str, str, str]:
        """(name, library, folder); see also `letter`."""
        return (
            self.name.text().strip(),
            self.library.currentText().strip(),
            self.folder.currentText().strip(),
        )


class SymbolPanel(QWidget):
    message = Signal(str)  # short message for the status bar

    def __init__(self, library, view, parent=None):
        super().__init__(parent)
        self.library = library
        self.view = view
        self._defs: dict[str, object] = {}
        self._rows: dict[str, QTreeWidgetItem] = {}  # symbol id -> its row
        self._folder_rows: dict[str, QTreeWidgetItem] = {}  # folder (casefold) -> its row
        self._open: set[str] = set()  # folders the user opened (casefold), kept on reload

        self.library_box = QComboBox()
        self.library_box.setToolTip(tr("Symbol library"))
        self.library_box.currentTextChanged.connect(lambda _t: self.reload())
        new_btn = QPushButton(tr("New…"))
        new_btn.setToolTip(tr("Create a new symbol library"))
        new_btn.clicked.connect(self.new_library_dialog)
        self.rename_btn = QPushButton(tr("Rename…"))
        self.rename_btn.setToolTip(tr("Rename this library"))
        self.rename_btn.clicked.connect(self.rename_library_dialog)
        self.delete_btn = QPushButton(tr("Delete"))
        self.delete_btn.setToolTip(tr("Delete this library and all of its symbols"))
        self.delete_btn.clicked.connect(lambda: self.delete_library())
        lib_buttons = QHBoxLayout()
        for btn in (new_btn, self.rename_btn, self.delete_btn):
            lib_buttons.addWidget(btn)
        # says when the library comes with OhmPlan (and whether it can be changed here)
        self.builtin_note = QLabel()
        self.builtin_note.setWordWrap(True)
        self.builtin_note.setStyleSheet("font-size: 11px;")
        self.builtin_note.hide()

        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search symbols..."))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        self.folder_btn = QPushButton(tr("New folder…"))
        self.folder_btn.setToolTip(tr("Make a folder in this library, e.g. Resistors or Contacts"))
        self.folder_btn.clicked.connect(self.new_folder_dialog)
        search_row = QHBoxLayout()
        search_row.addWidget(self.search, 1)
        search_row.addWidget(self.folder_btn)

        self.tree = SymbolTree()
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        # F2 renames the symbol or folder under the cursor, as in a file manager
        rename_key = QShortcut(QKeySequence(Qt.Key_F2), self.tree, context=Qt.WidgetShortcut)
        rename_key.activated.connect(self._rename_current)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemActivated.connect(self.activate)
        self.tree.dropped.connect(self._dropped)

        grid = QGridLayout()
        for i, (text, tip, slot) in enumerate(
            [
                (tr("Save as symbol…"), tr("Save the selected drawing into a library"), self.save_dialog),
                (tr("Explode"), tr("Turn the selected symbol or shape into separate lines, to edit them (X)"), self.explode_selected),
                (tr("Import…"), tr("Add symbols from files (.json) to this library"), self.import_dialog),
                (tr("Open folder"), tr("Open the folder where this library is stored"), self.open_folder),
            ]
        ):  # fmt: skip
            btn = QPushButton(text)
            btn.setToolTip(tip)
            btn.clicked.connect(lambda _=False, f=slot: f())
            grid.addWidget(btn, i // 2, i % 2)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.library_box)
        layout.addLayout(lib_buttons)
        layout.addWidget(self.builtin_note)
        layout.addLayout(search_row)
        layout.addWidget(self.tree, 1)
        layout.addLayout(grid)
        self.reload_libraries()

    # ------------------------------------------------------------ libraries
    @property
    def current_library(self) -> str | None:
        return self.library_box.currentText() or None

    def reload_libraries(self, select: str | None = None):
        """Fills the library dropdown (keeps the current library unless `select` is given)."""
        select = select or self.current_library
        names = self.library.libraries()
        self.library_box.blockSignals(True)
        self.library_box.clear()
        self.library_box.addItems(names)
        match = next((n for n in names if select and n.casefold() == select.casefold()), None)
        if match is not None:
            self.library_box.setCurrentText(match)
        self.library_box.blockSignals(False)
        for i, name in enumerate(names):
            if self.library.is_builtin(name):
                self.library_box.setItemData(i, tr("Comes with OhmPlan"), Qt.ToolTipRole)
        self.library_box.blockSignals(False)
        self.library_box.setEnabled(bool(names))
        self._open = set()
        self.reload()

    def editable(self) -> bool:
        """Whether the library shown can be changed (not a locked built-in one)."""
        library = self.current_library
        return library is not None and self.library.is_editable(library)

    def _update_buttons(self):
        library = self.current_library
        builtin = library is not None and self.library.is_builtin(library)
        editable = self.editable()
        self.rename_btn.setEnabled(library is not None and not builtin)
        self.delete_btn.setEnabled(library is not None and not builtin)
        self.folder_btn.setEnabled(editable)
        self.tree.setDragEnabled(editable)
        self.builtin_note.setVisible(builtin)
        if builtin and editable:
            self.builtin_note.setText(
                tr(
                    "Comes with OhmPlan. Changes are saved into the project folder: commit them "
                    "to share them."
                )
            )
        elif builtin:
            self.builtin_note.setText(
                tr("Comes with OhmPlan: its symbols can be placed, not changed.")
            )

    def create_library(self, name: str) -> str:
        name = self.library.create_library(name)
        self.reload_libraries(select=name)
        return name

    def new_library_dialog(self):
        name, ok = QInputDialog.getText(self.window(), tr("New library"), tr("Library name:"))
        if not ok or not name.strip():
            return
        try:
            self.create_library(name)
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Library not created"), str(e))

    def rename_library(self, new: str) -> str:
        new = self.library.rename_library(self.current_library, new)
        self.reload_libraries(select=new)
        return new

    def rename_library_dialog(self):
        old = self.current_library
        if old is None:
            return
        new, ok = QInputDialog.getText(
            self.window(), tr("Rename library"), tr("New name:"), QLineEdit.Normal, old
        )
        if not ok or not new.strip() or new.strip() == old:
            return
        try:
            self.rename_library(new)
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Library not renamed"), str(e))

    def delete_library(self, confirm=True):
        name = self.current_library
        if name is None:
            return
        if confirm:
            count = len(self.library.load(name))
            answer = QMessageBox.question(
                self.window(),
                tr("Delete library"),
                tr(
                    'Delete the library "{name}" and its {count} symbol(s)? This cannot be undone.',
                    name=name,
                    count=count,
                ),
            )
            if answer != QMessageBox.Yes:
                return
        try:
            self.library.delete_library(name)
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Library not deleted"), str(e))
            return
        self.reload_libraries()

    # ------------------------------------------------------------ symbol tree
    @staticmethod
    def _id(symbol) -> str:
        return symbol.name.casefold()

    def reload(self, select=None):
        """Rebuilds the tree: folders first (closed, unless opened before), then the symbols
        that are not in a folder."""
        self._update_buttons()
        name = self.current_library
        symbols = self.library.load(name) if name else []
        errors = list(self.library.errors)
        self._defs = {self._id(s): s for s in symbols}
        self._rows, self._folder_rows = {}, {}
        self.tree.clear()
        if name is None:
            hint = QTreeWidgetItem([EMPTY_HINT])
            hint.setFlags(Qt.NoItemFlags)
            self.tree.addTopLevelItem(hint)
            return
        folder_icon = self._folder_icon()
        for folder in self.library.folders(name):  # each folder comes before its subfolders
            row = QTreeWidgetItem([folder.rpartition("/")[2]])
            row.setIcon(0, folder_icon)
            row.setData(0, Qt.UserRole, folder)
            row.setData(0, Qt.UserRole + 1, FOLDER)
            row.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDropEnabled)
            font = row.font(0)
            font.setBold(True)
            row.setFont(0, font)
            row.setToolTip(0, shown_path(folder))
            parent = self._folder_rows.get(parent_folder(folder).casefold())
            if parent is not None:
                parent.addChild(row)
            else:
                self.tree.addTopLevelItem(row)
            self._folder_rows[folder.casefold()] = row
        for sym in symbols:
            row = QTreeWidgetItem([sym.name])
            row.setIcon(0, thumbnail(sym))
            row.setData(0, Qt.UserRole, self._id(sym))
            row.setData(0, Qt.UserRole + 1, SYMBOL)
            row.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
            where = f"{sym.library} / {shown_path(sym.folder)}" if sym.folder else sym.library
            fields = tr("\nFields: {names}", names=", ".join(sym.fields)) if sym.fields else ""
            letter = tr("\nLetter: {letter}", letter=sym.letter) if sym.letter else ""
            row.setToolTip(0, f"{sym.name} ({where}){letter}{fields}")
            parent = self._folder_rows.get(sym.folder.casefold()) if sym.folder else None
            if parent is not None:
                parent.addChild(row)
            else:
                self.tree.addTopLevelItem(row)
            self._rows[self._id(sym)] = row
        for key, row in self._folder_rows.items():
            count = sum(1 for s in symbols if self._in_folder(s.folder, key))
            row.setText(0, f"{row.data(0, Qt.UserRole).rpartition('/')[2]}  ({count})")
            row.setExpanded(key in self._open)
        self.apply_filter(self.search.text())
        if select is not None and self._id(select) in self._rows:
            row = self._rows[self._id(select)]
            parent = row.parent()
            while parent is not None:  # every folder around it opens
                self._set_open(parent, True)
                parent = parent.parent()
            self.tree.setCurrentItem(row)
        if errors:
            self.message.emit(
                tr(
                    "Skipped broken symbol files: {count} ({errors})",
                    count=len(errors),
                    errors=errors[0],
                )
            )

    @staticmethod
    def _in_folder(folder: str, path: str) -> bool:
        """Whether a symbol's folder is the folder `path` or inside it (any case)."""
        folder, path = folder.casefold(), path.casefold()
        return folder == path or folder.startswith(path + "/")

    def _folder_icon(self) -> QIcon:
        """The folder icon at its normal size, on a canvas as big as the symbol pictures
        (the tree gives every row the same icon size)."""
        pm = QPixmap(THUMB)
        pm.fill(Qt.transparent)
        small = self.style().standardIcon(QStyle.SP_DirIcon).pixmap(26, 26)
        p = QPainter(pm)
        p.drawPixmap((THUMB.width() - 26) // 2, (THUMB.height() - 26) // 2, small)
        p.end()
        return QIcon(pm)

    def _set_open(self, row, is_open: bool):
        row.setExpanded(is_open)
        key = row.data(0, Qt.UserRole).casefold()
        if is_open:
            self._open.add(key)
        else:
            self._open.discard(key)

    def apply_filter(self, text: str):
        """Shows only the symbols whose name (or folder name) contains the text. While
        searching, folders with matches are open; afterwards they are as the user left them."""
        needle = text.strip().casefold()
        for row in self._rows.values():
            folder = row.parent().data(0, Qt.UserRole).casefold() if row.parent() else ""
            match = not needle or needle in row.text(0).casefold() or needle in folder
            row.setHidden(not match)
        # subfolders first, so a folder knows whether anything inside it is shown
        for key in sorted(self._folder_rows, key=lambda k: -k.count("/")):
            row = self._folder_rows[key]
            shown = any(not row.child(i).isHidden() for i in range(row.childCount()))
            name = key.rpartition("/")[2]
            row.setHidden(bool(needle) and not shown and needle not in name)
            row.setExpanded(shown if needle else key in self._open)

    def symbol_of(self, row):
        if row is None or row.data(0, Qt.UserRole + 1) != SYMBOL:
            return None
        return self._defs.get(row.data(0, Qt.UserRole))

    def folder_row(self, name: str):
        return self._folder_rows.get(name.casefold())

    def visible_names(self) -> list[str]:
        """Names of the symbols that can be seen now (in open folders or at the top)."""
        names = []
        for row in self._rows.values():
            if row.isHidden():
                continue
            parent = row.parent()
            while parent is not None and parent.isExpanded():
                parent = parent.parent()
            if parent is None:  # every folder around it is open
                names.append(row.text(0))
        return names

    def current_folder(self) -> str:
        """The folder of the row selected in the tree ("" = none)."""
        return SymbolTree.target_folder(self.tree.currentItem())

    def _clicked(self, row):
        """A click on a folder opens or closes it; a click on a symbol starts placing it."""
        if row.data(0, Qt.UserRole + 1) == FOLDER:
            self._set_open(row, not row.isExpanded())
        else:
            self.activate(row)

    def activate(self, row):
        """Click on a symbol in the list: start placing it, focus the drawing."""
        symbol = self.symbol_of(row)
        if symbol is None:
            return
        self.view.tools["symbol"].set_symbol(symbol)
        self.view.set_tool("symbol")
        self.view.setFocus()

    # ------------------------------------------------------------ folders
    def create_folder(self, name: str, parent: str = "") -> str:
        """Makes a folder (inside the folder `parent`, if given); returns its path."""
        path = self.library.create_folder(self.current_library, name, parent)
        key = path.casefold()
        while key:  # it and the folders around it are open, so it can be seen
            self._open.add(key)
            key = parent_folder(key)
        self.reload()
        return path

    def new_folder_dialog(self, parent: str = ""):
        if self.current_library is None:
            self.message.emit(tr("Create a library first, then make folders in it."))
            return
        where = shown_path(parent) if parent else self.current_library
        name, ok = QInputDialog.getText(
            self.window(),
            tr("New subfolder") if parent else tr("New folder"),
            tr('Folder name in "{where}":', where=where),
        )
        if not ok or not name.strip():
            return
        try:
            self.create_folder(name, parent)
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Folder not created"), str(e))

    def rename_folder(self, old: str, new: str) -> str:
        new = self.library.rename_folder(self.current_library, old, new)
        old_key = old.casefold()
        for key in list(self._open):  # open folders (and the ones inside) stay open
            if key == old_key or key.startswith(old_key + "/"):
                self._open.discard(key)
                self._open.add(new.casefold() + key[len(old_key) :])
        self.reload()
        return new

    def rename_folder_dialog(self, old: str):
        name = old.rpartition("/")[2]
        new, ok = QInputDialog.getText(
            self.window(), tr("Rename folder"), tr("New name:"), QLineEdit.Normal, name
        )
        if not ok or not new.strip() or new.strip() == name:
            return
        try:
            self.rename_folder(old, new)
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Folder not renamed"), str(e))

    def delete_folder(self, name: str, confirm=True):
        count = sum(1 for s in self._defs.values() if self._in_folder(s.folder, name))
        if confirm:
            shown = shown_path(name)
            text = (
                tr(
                    'Delete the folder "{shown}" and its {count} symbol(s)? This cannot be undone.',
                    shown=shown,
                    count=count,
                )
                if count
                else tr('Delete the empty folder "{shown}"?', shown=shown)
            )
            if QMessageBox.question(self.window(), tr("Delete folder"), text) != QMessageBox.Yes:
                return
        try:
            self.library.delete_folder(self.current_library, name)
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Folder not deleted"), str(e))
            return
        key = name.casefold()
        self._open = {k for k in self._open if k != key and not k.startswith(key + "/")}
        self.reload()

    def move_symbol(self, symbol, folder: str):
        """Moves a symbol into a folder of its library ("" = out of any folder)."""
        try:
            moved = self.library.move(symbol, folder)
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Symbol not moved"), str(e))
            return
        self.reload(select=moved)  # its folders open
        where = (
            tr('the folder "{where}"', where=shown_path(moved.folder))
            if moved.folder
            else tr("no folder")
        )
        self.message.emit(tr('"{name}" moved to {where}.', name=moved.name, where=where))

    def _dropped(self, symbol_id: str, folder: str):
        symbol = self._defs.get(symbol_id)
        if symbol is not None and symbol.folder.casefold() != folder.casefold():
            self.move_symbol(symbol, folder)

    # ------------------------------------------------------------ saving
    def _selected(self):
        return [i for i in self.view.scene().selectedItems() if isinstance(i, TRANSFORMABLE)]

    def save_selection(self, name: str, library: str, folder: str | None = None, letter=None):
        """Saves the selected drawing as a symbol (into `folder` of the library, if given).
        The insertion point is the middle of the selection, snapped to the grid."""
        items = self._selected()
        if not items:
            raise SymbolError(tr("Select the lines and text you want to save as a symbol."))
        check_library_name(library)
        if folder:
            check_folder_path(folder)
        primitives = [d for item in items for d in scene_primitives(item)]
        origin = snap(bounds(items).center())
        symbol = self.library.save(
            library,
            name,
            [shifted(d, origin) for d in primitives],
            folder=folder,
            letter=letter,
        )
        self.reload_libraries(select=symbol.library)
        self.reload(select=symbol)
        return symbol

    def save_dialog(self):
        if not self._selected():
            self.message.emit(tr("First select the lines and text you want to save as a symbol."))
            return
        dialog = SaveSymbolDialog(
            self.window(),
            self.library,
            [n for n in self.library.libraries() if self.library.is_editable(n)],
            self.current_library if self.editable() else None,
            self.current_folder(),
        )
        if dialog.exec() != QDialog.Accepted:
            return
        name, library, folder = dialog.values()
        if not self.library.is_editable(library):
            QMessageBox.warning(
                self.window(),
                tr("Symbol not saved"),
                tr(
                    '"{library}" comes with OhmPlan and cannot be changed. Choose a library of your own.',
                    library=library,
                ),
            )
            return
        if self.library.find(library, name) is not None:
            answer = QMessageBox.question(
                self.window(),
                tr("Symbol already exists"),
                tr(
                    'The symbol "{name}" already exists in "{library}". Overwrite it?',
                    name=name,
                    library=library,
                ),
            )
            if answer != QMessageBox.Yes:
                return
        try:
            symbol = self.save_selection(name, library, folder, dialog.letter.text() or None)
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Symbol not saved"), str(e))
            return
        self.message.emit(
            tr(
                'Symbol "{name}" was saved to the library "{library}".',
                name=symbol.name,
                library=symbol.library,
            )
        )

    def explode_selected(self):
        """Selected symbols and straight shapes become separate lines. Returns how many."""
        scene = self.view.scene()
        items = [i for i in scene.selectedItems() if explodable(i)]
        if not items:
            self.message.emit(
                tr(
                    "Select a symbol or a shape made of straight lines (e.g. a rectangle) to explode."
                )
            )
            return 0
        scene.undo_stack.push(ExplodeCommand(scene, items))
        if not scene.selectedItems():  # only shapes: nothing shows that something happened
            self.message.emit(tr("The sides are now separate lines. Click one to change it."))
        return len(items)

    # ------------------------------------------------------------ import/export
    def import_paths(self, paths):
        library = self.current_library
        if library is None:
            return [], [tr("Create a library first.")]
        done, errors = [], []
        folder = self.current_folder()
        for path in paths:
            try:
                done.append(self.library.import_file(library, path, folder))
            except (SymbolError, OSError) as e:
                errors.append(f"{Path(path).name}: {e}")
        if done:
            self.reload(select=done[-1])
        return done, errors

    def import_dialog(self):
        if self.current_library is None:
            self.message.emit(tr("Create a library first, then import symbols into it."))
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self.window(), tr("Import symbols"), "", tr("Symbols (*.json)")
        )
        if not paths:
            return
        done, errors = self.import_paths(paths)
        if done:
            self.message.emit(tr("Imported symbols: {count}.", count=len(done)))
        if errors:
            QMessageBox.warning(
                self.window(), tr("Some symbols were not imported"), "\n".join(errors)
            )

    def open_folder(self):
        folder = self.library.root
        if self.current_library is not None:
            folder = folder / self.current_library
            if self.current_folder():
                folder = folder / self.current_folder()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _context_menu(self, pos):
        if self.current_library is None:
            return
        row = self.tree.itemAt(pos)
        menu = QMenu(self)
        symbol = self.symbol_of(row)
        if not self.editable():  # a built-in library of the installed program
            if symbol is not None:
                menu.addAction(tr("Export…")).triggered.connect(lambda: self.export_dialog(symbol))
                menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if row is not None and row.data(0, Qt.UserRole + 1) == FOLDER:
            folder = row.data(0, Qt.UserRole)
            sub = menu.addAction(tr("New subfolder…"))
            sub.triggered.connect(lambda: self.new_folder_dialog(folder))
            sub.setEnabled(folder.count("/") + 1 < MAX_FOLDER_DEPTH)
            menu.addAction(tr("Rename folder…")).triggered.connect(
                lambda: self.rename_folder_dialog(folder)
            )
            menu.addAction(tr("Delete folder")).triggered.connect(
                lambda: self.delete_folder(folder)
            )
            menu.addSeparator()
        elif symbol is not None:
            move = menu.addMenu(tr("Move to folder"))
            for folder in self.library.folders(self.current_library):
                if folder.casefold() != symbol.folder.casefold():
                    move.addAction(shown_path(folder)).triggered.connect(
                        lambda _=False, f=folder: self.move_symbol(symbol, f)
                    )
            if symbol.folder:
                move.addAction(NO_FOLDER).triggered.connect(lambda: self.move_symbol(symbol, ""))
            move.setEnabled(not move.isEmpty())
            rename = menu.addAction(tr("Rename…"))
            rename.setShortcut(QKeySequence(Qt.Key_F2))
            rename.triggered.connect(lambda: self.rename_symbol_dialog(symbol))
            menu.addAction(tr("Letter…")).triggered.connect(lambda: self.letter_dialog(symbol))
            menu.addAction(tr("Export…")).triggered.connect(lambda: self.export_dialog(symbol))
            menu.addAction(tr("Delete")).triggered.connect(lambda: self.delete_symbol(symbol))
            menu.addSeparator()
        menu.addAction(tr("New folder…")).triggered.connect(self.new_folder_dialog)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def rename_symbol(self, symbol, new: str):
        """Renames a saved symbol; returns the renamed symbol."""
        renamed = self.library.rename(symbol, new)
        self.reload(select=renamed)
        self.message.emit(
            tr('Symbol "{name}" renamed to "{name2}".', name=symbol.name, name2=renamed.name)
        )
        return renamed

    def rename_symbol_dialog(self, symbol):
        new, ok = QInputDialog.getText(
            self.window(), tr("Rename symbol"), tr("New name:"), QLineEdit.Normal, symbol.name
        )
        if not ok or not new.strip() or new.strip() == symbol.name:
            return
        try:
            self.rename_symbol(symbol, new)
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Symbol not renamed"), str(e))

    def set_letter(self, symbol, letter: str):
        """Changes the letter of a saved symbol; what is already drawn keeps its name."""
        changed = self.library.set_letter(symbol, letter)
        self.reload(select=changed)
        tool = self.view.tools["symbol"]
        if tool.symbol is symbol:  # being placed now: the next one has the new letter
            tool.symbol = changed
        return changed

    def letter_dialog(self, symbol):
        dialog = QDialog(self.window())
        dialog.setWindowTitle(tr("Letter of the symbol"))
        form = QFormLayout(dialog)
        edit = _letter_edit(symbol.letter)
        form.addRow(tr("Letter:"), edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.Accepted or edit.text() == symbol.letter:
            return
        try:
            self.set_letter(symbol, edit.text())
        except (SymbolError, OSError) as e:
            QMessageBox.warning(self.window(), tr("Letter not changed"), str(e))

    def _rename_current(self):
        row = self.tree.currentItem()
        if row is None:
            return
        if row.data(0, Qt.UserRole + 1) == FOLDER:
            self.rename_folder_dialog(row.data(0, Qt.UserRole))
            return
        symbol = self.symbol_of(row)
        if symbol is not None:
            self.rename_symbol_dialog(symbol)

    def export_dialog(self, symbol):
        path, _ = QFileDialog.getSaveFileName(
            self.window(), tr("Export symbol"), f"{symbol.name}.json", tr("Symbols (*.json)")
        )
        if path:
            self.library.export(symbol, path)
            self.message.emit(tr("Symbol exported: {path}", path=path))

    def delete_symbol(self, symbol, confirm=True):
        if confirm:
            answer = QMessageBox.question(
                self.window(),
                tr("Delete symbol"),
                tr('Delete the symbol "{name}"? This cannot be undone.', name=symbol.name),
            )
            if answer != QMessageBox.Yes:
                return
        try:
            self.library.delete(symbol)
        except (SymbolError, OSError) as e:
            self.message.emit(str(e))
            return
        self.reload()
