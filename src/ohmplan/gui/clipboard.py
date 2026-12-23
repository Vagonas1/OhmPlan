"""Cut, copy and paste of drawing elements, through the system clipboard.

Copied elements are stored as the same records a project file uses, so they can be pasted
on another page, or in another window of the program. Pasted elements stay on the grid.
"""

import json

from PySide6.QtCore import QMimeData, QPointF
from PySide6.QtGui import QGuiApplication, QTransform

from ohmplan.gui.commands import AddItemsCommand, RemoveItemsCommand
from ohmplan.gui.constants import GRID, snap
from ohmplan.gui.naming import rename_copies
from ohmplan.gui.serialize import bounds, drawing_items, item_from_record, item_record
from ohmplan.io.project_file import validate_record
from ohmplan.io.symbol_library import SymbolError
from ohmplan.language import tr

MIME_TYPE = "application/x-ohmplan-items"
FORMAT = "ohmplan-clipboard"
VERSION = 1
MAX_ITEMS = 100_000


def selected_drawing(scene) -> list:
    """The selected elements, bottom to top."""
    return [item for item in drawing_items(scene) if item.isSelected()]


def copy_selection(scene) -> int:
    """Puts the selected elements on the clipboard. Returns how many were copied."""
    items = selected_drawing(scene)
    if not items:
        return 0
    data = {"format": FORMAT, "version": VERSION, "items": [item_record(i) for i in items]}
    mime = QMimeData()
    mime.setData(MIME_TYPE, json.dumps(data, ensure_ascii=False).encode("utf-8"))
    QGuiApplication.clipboard().setMimeData(mime)
    return len(items)


def cut_selection(scene) -> int:
    """Copies the selected elements, then deletes them (one undo step)."""
    items = selected_drawing(scene)
    count = copy_selection(scene)
    if count:
        command = RemoveItemsCommand(scene, items)
        command.setText(tr("Cut"))
        scene.undo_stack.push(command)
    return count


def clipboard_records() -> list[dict]:
    """Validated element records from the clipboard ([] if it holds no drawing)."""
    mime = QGuiApplication.clipboard().mimeData()
    if mime is None or not mime.hasFormat(MIME_TYPE):
        return []
    try:
        data = json.loads(bytes(mime.data(MIME_TYPE)).decode("utf-8"))
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            return []
        if not isinstance(data.get("version"), int) or data["version"] > VERSION:
            return []
        items = data.get("items")
        if not isinstance(items, list) or len(items) > MAX_ITEMS:
            return []
        return [validate_record(d) for d in items]
    except (UnicodeDecodeError, json.JSONDecodeError, SymbolError):
        return []


def release() -> None:
    """Called when the program quits: empties the clipboard if it still holds our copied
    elements (nothing else can paste them). Qt would otherwise free that clipboard data
    after Python has shut down, which crashes the program on exit."""
    if can_paste():
        QGuiApplication.clipboard().clear()


def can_paste() -> bool:
    mime = QGuiApplication.clipboard().mimeData()
    return mime is not None and mime.hasFormat(MIME_TYPE)


def arranged(records: list[dict], at: QPointF, angle: float = 0.0, mirror=False) -> list:
    """New elements from clipboard records, mirrored left-right if `mirror`, then turned by
    `angle` (degrees, a multiple of 90) around their middle, with that middle moved to `at`.
    The middle is snapped to the grid, so elements that were on the grid stay on it."""
    items = [item_from_record(d) for d in records]
    if not items:
        return []
    origin = snap(bounds(items).center(), GRID)
    move = QTransform()
    move.translate(at.x(), at.y())
    move.rotate(angle)
    if mirror:
        move.scale(-1, 1)
    move.translate(-origin.x(), -origin.y())
    for item in items:
        item.set_geometry(item.mapped_geometry(item.geometry(), move))
    return items


def paste_at(scene, records: list[dict], at: QPointF, angle: float = 0.0, mirror=False):
    """Adds one copy of the records at `at` (one undo step). Returns the new elements."""
    items = arranged(records, at, angle, mirror)
    if items:
        rename_copies(scene, items)
        scene.undo_stack.push(AddItemsCommand(scene, items, tr("Paste")))
    return items
