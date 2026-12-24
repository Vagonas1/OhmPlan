"""Automatic names (Betriebsmittelkennzeichen) of placed symbols: the letter of the library
symbol and the lowest number that is still free in the whole project (E1, E2...).

A name is only a proposal: it can be changed in the panel like any other. Symbols without a
letter get none, e.g. the contacts of a relay, which are named like their coil.

The contacts of one device have different numbers: a second one named K1 becomes 23/24, and the
second main contact 3/4.
"""

import re
from collections.abc import Collection
from dataclasses import replace

from ohmplan.gui.items import SymbolItem
from ohmplan.gui.serialize import drawing_items

PREFIX = {"plain": "", "minus": "-"}  # by the option `names` ("off": no automatic names)
MAIN_CONTACTS = (("1", "2"), ("3", "4"), ("5", "6"), ("7", "8"))
_NUMBERED = re.compile(r"(-?[^\W\d_]+)(\d+)")  # E1, -Q12


def name_key(ref: str) -> str:
    """E1 and -E1 are the same name."""
    return ref.strip().lstrip("-").casefold()


def names_on(scenes) -> set[str]:
    """The names used on these pages (as keys, see `next_name`)."""
    return {
        name_key(item.ref())
        for scene in scenes
        for item in drawing_items(scene)
        if isinstance(item, SymbolItem) and item.ref()
    }


def next_name(start: str, used: Collection[str]) -> str:
    """`start` ("E" or "-E") with the lowest number that is not used yet."""
    n = 1
    while name_key(f"{start}{n}") in used:
        n += 1
    return f"{start}{n}"


def new_name(scene, definition) -> str:
    """The name for a symbol that is placed now ("" = none)."""
    letter = getattr(definition, "letter", "")
    prefix = PREFIX.get(scene.options.names)
    if not letter or prefix is None:
        return ""
    return next_name(prefix + letter, scene.used_names())


def new_symbol(scene, definition, geom, ref: str = "") -> SymbolItem:
    """A symbol as it is placed: with its contact numbers, if they are wanted."""
    item = SymbolItem(definition, geom, ref)
    if not scene.options.terminals:
        item.set_texts(replace(item.texts(), terminals=()))
    return item


def rename_copies(scene, items):
    """Pasted symbols whose name is already used get the next free number (after cutting, a
    name is free again and stays). Symbols with the same name keep a common one, so a relay
    copied together with its contacts still belongs together. Contacts of a device that is
    already there get free numbers."""
    if scene.options.names in PREFIX:
        _rename(scene, items)
    done = []
    for item in items:
        if isinstance(item, SymbolItem) and _counted(item.texts().terminals) and item.ref():
            same = [i for i in done if name_key(i.ref()) == name_key(item.ref())]
            old = item.texts()
            item.set_texts(renumbered(old, symbols_named(scene.pages(), item.ref()) + same))
            done.append(item)


def _rename(scene, items):
    symbols = [i for i in items if isinstance(i, SymbolItem) and i.ref()]
    if not symbols:
        return
    used = scene.used_names()
    taken = used | {name_key(i.ref()) for i in symbols}  # (not given to another one of the copies)
    new = {}
    for item in symbols:
        numbered = _NUMBERED.fullmatch(item.ref())
        key = name_key(item.ref())
        if item.definition.letter and numbered and key in used and key not in new:
            new[key] = next_name(numbered[1], taken)
            taken.add(name_key(new[key]))
    for item in symbols:
        if name_key(item.ref()) in new:
            item.set_ref(new[name_key(item.ref())])


def symbols_named(scenes, ref: str) -> list[SymbolItem]:
    """All parts of a device on these pages: its coil and its contacts, or just one symbol."""
    key = name_key(ref)
    if not key:
        return []
    return [
        item
        for scene in scenes
        for item in drawing_items(scene)
        if isinstance(item, SymbolItem) and name_key(item.ref()) == key
    ]


def _place(numbers) -> str:
    """The first digit that the numbers of an auxiliary contact share (13/14: "1"), or ""."""
    if not numbers or any(re.fullmatch(r"[1-9]\d", n) is None for n in numbers):
        return ""
    first = {n[0] for n in numbers}
    return first.pop() if len(first) == 1 else ""


def _is_main(numbers) -> bool:
    """Whether these are the numbers of one main contact: 1/2, 3/4, 5/6 or 7/8."""
    return tuple(numbers) in MAIN_CONTACTS


def _counted(numbers) -> bool:
    """Whether another contact of the same device gets other numbers than these."""
    return bool(_place(numbers)) or _is_main(numbers)


def free_numbers(numbers: tuple[str, ...], others) -> tuple[str, ...]:
    """`numbers` of a contact (13, 14), or the next ones that no other contact of its device
    has (23, 24). `others`: the numbers of the others. 95 to 98 belong to a motor protection
    relay and always stay. A main contact (1, 2) gets 3, 4 and so on."""
    if _is_main(numbers):
        used = {n for o in others for n in o}
        if used.isdisjoint(numbers):
            return numbers
        return next((pair for pair in MAIN_CONTACTS if used.isdisjoint(pair)), numbers)
    place = _place(numbers)
    taken = {_place(o) for o in others}
    if place in ("", "9") or place not in taken:
        return numbers
    free = next((n for n in "12345678" if n not in taken), None)
    return numbers if free is None else tuple(free + n[1] for n in numbers)


def renumbered(texts, others):
    """`texts` (of a contact) with free numbers, see `free_numbers`; `others`: symbols."""
    numbers = free_numbers(texts.terminals, [o.texts().terminals for o in others])
    return texts if numbers == texts.terminals else replace(texts, terminals=numbers)
