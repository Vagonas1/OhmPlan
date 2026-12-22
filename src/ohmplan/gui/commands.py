"""Undo/redo commands. Every change of a page goes through them."""

from PySide6.QtGui import QUndoCommand

from ohmplan.language import tr


class AddItemsCommand(QUndoCommand):
    def __init__(self, scene, items, text=tr("Add")):
        super().__init__(text)
        self.scene = scene
        self.items = list(items)

    def _add(self):
        for item in self.items:
            self.scene.addItem(item)

    def _remove(self):
        for item in self.items:
            item.setSelected(False)
            self.scene.removeItem(item)

    def redo(self):
        self._add()

    def undo(self):
        self._remove()


class RemoveItemsCommand(AddItemsCommand):
    def __init__(self, scene, items):
        super().__init__(scene, items, tr("Delete"))

    def redo(self):
        self._remove()

    def undo(self):
        self._add()


class TransformItemsCommand(QUndoCommand):
    """Moving, resizing or rotating one or more elements."""

    def __init__(self, items, old_states, new_states, text=tr("Transform")):
        super().__init__(text)
        self.items = list(items)
        self.old_states = list(old_states)
        self.new_states = list(new_states)

    def redo(self):
        for item, state in zip(self.items, self.new_states):
            item.set_geometry(state)

    def undo(self):
        for item, state in zip(self.items, self.old_states):
            item.set_geometry(state)


SPACING_TEXT, SPACING_ID = tr("Change line spacing"), 1  # (see StyleCommand.mergeWith)


class StyleCommand(QUndoCommand):
    """Changing the color, width or type of one or more lines."""

    def __init__(self, wires, old_styles, new_styles, text=tr("Change style")):
        super().__init__(text)
        self.wires = list(wires)
        self.old_styles = list(old_styles)
        self.new_styles = list(new_styles)

    def id(self):
        return SPACING_ID if self.text() == SPACING_TEXT else -1

    def mergeWith(self, other):
        """Clicking − or + several times for the same lines is one undo step."""
        if self.wires != other.wires:
            return False
        self.new_styles = other.new_styles
        return True

    def redo(self):
        for wire, style in zip(self.wires, self.new_styles):
            wire.set_style(style)

    def undo(self):
        for wire, style in zip(self.wires, self.old_styles):
            wire.set_style(style)


class TextColorCommand(QUndoCommand):
    def __init__(self, items, old_colors, new_colors):
        super().__init__(tr("Change text color"))
        self.items = list(items)
        self.old_colors = list(old_colors)
        self.new_colors = list(new_colors)

    def redo(self):
        for item, color in zip(self.items, self.new_colors):
            item.set_color(color)

    def undo(self):
        for item, color in zip(self.items, self.old_colors):
            item.set_color(color)


class SymbolTextsCommand(QUndoCommand):
    """A placed symbol's name and fields change (a text moved, a value typed...)."""

    def __init__(self, item, old, new, text=tr("Change symbol")):
        super().__init__(text)
        self.item = item
        self.old = old
        self.new = new

    def redo(self):
        self.item.set_texts(self.new)

    def undo(self):
        self.item.set_texts(self.old)


class ChangeTextCommand(QUndoCommand):
    def __init__(self, item, old_text, new_text):
        super().__init__(tr("Edit text"))
        self.item = item
        self.old_text = old_text
        self.new_text = new_text

    def redo(self):
        self.item.set_text(self.new_text)

    def undo(self):
        self.item.set_text(self.old_text)


class ExplodeCommand(QUndoCommand):
    """Symbols become plain lines and text, straight shapes (a rectangle...) become their
    sides, to edit them. One undo step.

    The parts of a symbol are selected afterwards (to move or save them together). The sides
    of a shape are not: the next click then picks just the side to change."""

    def __init__(self, scene, items):
        super().__init__(tr("Explode"))
        from ohmplan.gui.items import SymbolItem, item_from_dict, shape_lines
        from ohmplan.gui.serialize import scene_primitives

        self.scene = scene
        self.items = list(items)
        symbols = [i for i in self.items if isinstance(i, SymbolItem)]
        shapes = [i for i in self.items if not isinstance(i, SymbolItem)]
        self.symbol_parts = [item_from_dict(d) for s in symbols for d in scene_primitives(s)]
        self.sides = [part for shape in shapes for part in shape_lines(shape)]

    def redo(self):
        for item in self.items:
            item.setSelected(False)
            self.scene.removeItem(item)
        for part in self.sides:
            self.scene.addItem(part)
        for part in self.symbol_parts:
            self.scene.addItem(part)
            part.setSelected(True)

    def undo(self):
        for part in self.sides + self.symbol_parts:
            part.setSelected(False)
            self.scene.removeItem(part)
        for item in self.items:
            self.scene.addItem(item)
            item.setSelected(True)


class FillShapesCommand(QUndoCommand):
    """Sets (or with None removes) the fill color of closed shapes."""

    def __init__(self, items, color, text=tr("Fill shape")):
        super().__init__(text)
        self.items = list(items)
        self.old = [i.fill_color for i in self.items]
        self.color = color

    def redo(self):
        for item in self.items:
            item.set_fill(self.color)

    def undo(self):
        for item, old in zip(self.items, self.old):
            item.set_fill(old)
