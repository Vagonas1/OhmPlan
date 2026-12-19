"""A project: several named pages (papers), each with its own drawing and undo history.

Adding, renaming, moving and deleting pages is not undoable; it only marks the project as
changed, so the user is asked to save before closing.
"""

from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QUndoGroup

from circuit_editor.gui.scene import CircuitScene
from circuit_editor.gui.serialize import item_from_record, page_records
from circuit_editor.gui.title_block import TitleBlock, new_title_block
from circuit_editor.io.project_file import (
    TITLE_FIELDS,
    ProjectError,
    read_project_file,
    write_project,
)
from circuit_editor.io.symbol_library import check_name

DEFAULT_PAGE_NAME = "Page"


class Page:
    def __init__(self, name: str, scene: CircuitScene):
        self.name = name
        self.scene = scene


class Project(QObject):
    pages_changed = Signal()  # pages added, removed, renamed or moved
    current_changed = Signal(int)  # index of the page now shown
    modified_changed = Signal(bool)
    title_block_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.undo_group = QUndoGroup(self)
        self.pages: list[Page] = []
        self.current = -1
        self.path: Path | None = None
        self._structure_changed = False
        self._was_modified = False
        self.title_block = new_title_block()
        self.add_page()
        self.mark_saved()

    # --- pages ---
    @property
    def current_page(self) -> Page:
        return self.pages[self.current]

    def _new_scene(self) -> CircuitScene:
        scene = CircuitScene(self)
        if self.pages:  # new pages draw with the same pen as the current page
            scene.pen_style = self.current_page.scene.pen_style
        self.undo_group.addStack(scene.undo_stack)
        scene.undo_stack.cleanChanged.connect(self._check_modified)
        scene.title_block = lambda s=scene: self._title_block_for(s)
        return scene

    # --- title block ---
    def _title_block_for(self, scene):
        """(TitleBlock, texts of its cells) for the page of `scene`, or None if hidden."""
        block = self.title_block
        if not block.show:
            return None
        index = next((i for i, p in enumerate(self.pages) if p.scene is scene), None)
        if index is None:
            return None
        values = {
            "company": block.company,
            "project": block.project or self.title,
            "drawn_by": block.drawn_by,
            "date": block.date,
            "page": f"{index + 1} / {len(self.pages)}",
        }
        for i, (_caption, text, _shown) in enumerate(block.fields):
            values[f"field{i}"] = text
        return block, values

    def set_title_block(self, block: TitleBlock):
        if block != self.title_block:
            self.title_block = block
            self._structure_changed = True
            self._redraw_title_blocks()
            self._check_modified()

    def _redraw_title_blocks(self):
        for page in self.pages:
            page.scene.update()
        self.title_block_changed.emit()

    def _discard(self, pages):
        """Pages that are no longer part of the project: forget them, free them later."""
        for page in pages:
            stack = page.scene.undo_stack
            stack.cleanChanged.disconnect(self._check_modified)
            self.undo_group.removeStack(stack)
            page.scene.deleteLater()

    def default_name(self) -> str:
        taken = {p.name.casefold() for p in self.pages}
        n = len(self.pages) + 1
        while f"{DEFAULT_PAGE_NAME} {n}".casefold() in taken:
            n += 1
        return f"{DEFAULT_PAGE_NAME} {n}"

    def add_page(self, name: str | None = None, index: int | None = None) -> Page:
        """Adds a page (at the end, or at `index`) and shows it."""
        name = check_name(name, "Page name") if name is not None else self.default_name()
        page = Page(name, self._new_scene())
        index = len(self.pages) if index is None else index
        self.pages.insert(index, page)
        self._structure_changed = True
        self.pages_changed.emit()
        self._redraw_title_blocks()
        self.set_current(index)
        self._check_modified()
        return page

    def rename_page(self, index: int, name: str):
        name = check_name(name, "Page name")
        if name != self.pages[index].name:
            self.pages[index].name = name
            self._structure_changed = True
            self.pages_changed.emit()
            self._redraw_title_blocks()
            self._check_modified()

    def move_page(self, old: int, new: int):
        if old == new:
            return
        current = self.current_page
        self.pages.insert(new, self.pages.pop(old))
        self.current = self.pages.index(current)
        self._structure_changed = True
        self.pages_changed.emit()
        self._redraw_title_blocks()
        self._check_modified()

    def remove_page(self, index: int):
        """Deletes a page. The last page cannot be deleted."""
        if len(self.pages) <= 1:
            raise ProjectError("A project needs at least one page.")
        page = self.pages.pop(index)
        if self.current >= len(self.pages) or index < self.current:
            self.current = max(0, self.current - 1)
        self.current = min(self.current, len(self.pages) - 1)
        self._structure_changed = True
        self.pages_changed.emit()
        self._redraw_title_blocks()
        self._show(self.current)
        self._discard([page])
        self._check_modified()

    def set_current(self, index: int):
        if 0 <= index < len(self.pages) and index != self.current:
            if self.current >= 0:  # the pen (color, width...) stays the same on every page
                self.pages[index].scene.pen_style = self.current_page.scene.pen_style
            self._show(index)

    def _show(self, index: int):
        self.current = index
        self.undo_group.setActiveStack(self.pages[index].scene.undo_stack)
        self.current_changed.emit(index)

    # --- changed / saved ---
    def is_modified(self) -> bool:
        return self._structure_changed or any(not p.scene.undo_stack.isClean() for p in self.pages)

    def _check_modified(self, *_):
        now = self.is_modified()
        if now != self._was_modified:
            self._was_modified = now
            self.modified_changed.emit(now)

    def mark_saved(self):
        for page in self.pages:
            page.scene.undo_stack.setClean()
        self._structure_changed = False
        self._check_modified()

    @property
    def title(self) -> str:
        return self.path.stem if self.path is not None else "Untitled"

    # --- files ---
    def save(self, path: Path | str):
        """Raises ProjectError if the file cannot be written."""
        pages = [(p.name, page_records(p.scene)) for p in self.pages]
        tb = self.title_block
        block = {"show": tb.show}
        block.update({k: getattr(tb, k) for k in TITLE_FIELDS})
        block["hidden"] = list(tb.hidden)
        block["fields"] = [{"caption": c, "text": t, "show": on} for c, t, on in tb.fields]
        try:
            write_project(path, pages, block)
        except OSError as e:
            raise ProjectError(f"The file cannot be saved ({e}).") from e
        self.path = Path(path)
        self.mark_saved()
        self._redraw_title_blocks()  # the project's name may have changed

    def load(self, path: Path | str):
        """Replaces all pages with the ones from the file. Raises ProjectError; on error the
        project stays as it was."""
        data, block = read_project_file(path)
        old = self.pages
        self.pages, self.current = [], -1
        try:
            for name, records in data:
                page = Page(name, self._new_scene())
                for d in records:
                    page.scene.addItem(item_from_record(d))
                self.pages.append(page)
        except Exception:
            self._discard(self.pages)
            self.pages = old
            self.current = 0
            raise
        if old:  # keep the pen of the old project
            self.pages[0].scene.pen_style = old[0].scene.pen_style
        self.path = Path(path)
        # files from before the title block: none shown
        if block is None:
            self.title_block = TitleBlock(show=False)
        else:
            fields = tuple((f["caption"], f["text"], f["show"]) for f in block["fields"])
            self.title_block = TitleBlock(
                **{**block, "hidden": tuple(block["hidden"]), "fields": fields}
            )
        self.pages_changed.emit()
        self._redraw_title_blocks()
        self._show(0)
        self._discard(old)
        self.mark_saved()

    def reset(self):
        """A new, empty project with one page."""
        old = self.pages
        pen = old[self.current].scene.pen_style if old else None
        self.pages, self.current, self.path = [], -1, None
        self.title_block = new_title_block(self.title_block)
        self.add_page()
        if pen is not None:
            self.current_page.scene.pen_style = pen
        self._discard(old)
        self.mark_saved()
