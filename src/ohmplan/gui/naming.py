"""Automatic names (Betriebsmittelkennzeichen) of placed symbols: the letter of the library
symbol and the lowest number that is still free in the whole project (E1, E2...).

A name is only a proposal: it can be changed in the panel like any other. Symbols without a
letter get none, e.g. the contacts of a relay, which are named like their coil.
"""

import re
from collections.abc import Collection

from ohmplan.gui.items import SymbolItem
from ohmplan.gui.serialize import drawing_items

PREFIX = {"plain": "", "minus": "-"}  # by the option `names` ("off": no automatic names)
_NUMBERED = re.compile(r"(-?[^\W\d_]+)(\d+)")  # E1, -Q12


def _key(ref: str) -> str:
    """E1 and -E1 are the same name."""
    return ref.strip().lstrip("-").casefold()


def names_on(scenes) -> set[str]:
    """The names used on these pages (as keys, see `next_name`)."""
    return {
        _key(item.ref())
        for scene in scenes
        for item in drawing_items(scene)
        if isinstance(item, SymbolItem) and item.ref()
    }


def next_name(start: str, used: Collection[str]) -> str:
    """`start` ("E" or "-E") with the lowest number that is not used yet."""
    n = 1
    while _key(f"{start}{n}") in used:
        n += 1
    return f"{start}{n}"


def new_name(scene, definition) -> str:
    """The name for a symbol that is placed now ("" = none)."""
    letter = getattr(definition, "letter", "")
    prefix = PREFIX.get(scene.options.names)
    if not letter or prefix is None:
        return ""
    return next_name(prefix + letter, scene.used_names())


def rename_copies(scene, items):
    """Pasted symbols whose name is already used get the next free number (after cutting, a
    name is free again and stays). Symbols with the same name keep a common one, so a relay
    copied together with its contacts still belongs together."""
    if scene.options.names not in PREFIX:
        return
    symbols = [i for i in items if isinstance(i, SymbolItem) and i.ref()]
    if not symbols:
        return
    used = scene.used_names()
    taken = used | {_key(i.ref()) for i in symbols}  # (not given to another one of the copies)
    new = {}
    for item in symbols:
        numbered = _NUMBERED.fullmatch(item.ref())
        key = _key(item.ref())
        if item.definition.letter and numbered and key in used and key not in new:
            new[key] = next_name(numbered[1], taken)
            taken.add(_key(new[key]))
    for item in symbols:
        if _key(item.ref()) in new:
            item.set_ref(new[_key(item.ref())])
