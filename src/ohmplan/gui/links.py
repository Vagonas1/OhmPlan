"""Where the contacts of a coil are: under its name a coil K1 shows every other symbol named K1,
e.g. "13/14 → 2 / C4": the contact 13/14 is on page 2 in column C, row 4 of the frame. On the
same page it is only "→ C4".

The lines are worked out from the drawing after every change; they are not saved. Contacts
without numbers are left out, so drawings from before there were numbers look as they did.
"""

from collections import defaultdict

from PySide6.QtCore import QPointF

from ohmplan.gui.items import SymbolItem
from ohmplan.gui.naming import name_key
from ohmplan.gui.title_block import COLUMNS, FRAME, ROWS


def zone(point: QPointF) -> str:
    """The field of the frame a point is in, e.g. "C4" (outside: the nearest one)."""
    column = int((point.x() - FRAME.left()) / FRAME.width() * len(COLUMNS))
    row = int((point.y() - FRAME.top()) / FRAME.height() * ROWS)
    return f"{COLUMNS[min(max(column, 0), len(COLUMNS) - 1)]}{min(max(row, 0), ROWS - 1) + 1}"


def is_coil(item: SymbolItem) -> bool:
    return "A1" in item.texts().terminals or item.definition.letter == "K"


def short(numbers) -> str:
    """The numbers of a contact in one word: "13/14", or "1-6" for three poles."""
    numbers = [n for n in numbers if n]
    if len(numbers) > 3:
        digits = sorted(int(n) for n in numbers if n.isdecimal())
        if len(digits) == len(numbers):
            return f"{digits[0]}-{digits[-1]}"
    return "/".join(numbers)


def show_links(scenes, on: bool = True):
    """Writes the lines next to the coils on these pages (`on` False: takes them away)."""
    devices = defaultdict(list)
    for page, scene in enumerate(scenes):
        for item in sorted(scene.symbols(), key=lambda i: (i.y(), i.x())):
            if item.ref():
                devices[name_key(item.ref())].append((page, item))
            elif item.links():
                item.set_links(())
    for parts in devices.values():
        coils = [i for _page, i in parts if is_coil(i)] if on else []
        coil = next((i for i in coils if "A1" in i.texts().terminals), coils[0] if coils else None)
        for page, item in parts:
            if item is not coil:
                item.set_links(())
                continue
            others = []
            for other_page, other in parts:
                numbers = short(other.texts().terminals)
                if other is item or is_coil(other) or not numbers:
                    continue
                spot = other.scene_bounds().center()
                place = zone(spot) if other_page == page else f"{other_page + 1} / {zone(spot)}"
                order = (other_page, numbers, round(spot.x()), round(spot.y()))
                others.append((order, f"{numbers} → {place}"))
            item.set_links(line for _order, line in sorted(others))
