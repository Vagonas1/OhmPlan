"""Symbol libraries: reading, validating and saving symbol JSON files.

No Qt here, so it can be tested on its own. The file format is described in docs/symbols.md.
Coordinates are in scene units (1 mm = 4 units), relative to the symbol's insertion
point (0, 0).

On disk every library is a folder inside the libraries folder, and every symbol is one JSON
file inside its library's folder. The folder name is the library name.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

from ohmplan.language import tr

FORMAT = "ohmplan-symbol"
FORMATS = (FORMAT, "circuit-editor-symbol")  # files from before the program was renamed
VERSION = 1
DASHES = ("solid", "dashed", "dotted", "striped", "dashed2", "dotted2")

MAX_ITEMS = 5000  # protection against huge or malicious files when importing
MAX_TEXT = 1000
MAX_POLYS = 1000
MAX_POLY_POINTS = 200_000
MAX_FILE_BYTES = 5_000_000
MAX_NAME = 80
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_BAD_LIBRARY_CHARS = set('/\\:*?"<>|')


class SymbolError(ValueError):
    """A symbol (or symbol file, or library) is not valid, or cannot be saved."""


@dataclass
class SymbolDef:
    name: str
    library: str
    items: list[dict] = field(default_factory=list)
    path: Path | None = None
    folder: str = ""  # the folder inside the library ("" = not in a folder)
    # fields every placed copy gets, still empty, e.g. ["Nennstrom", "Charakteristik"]
    fields: list[str] = field(default_factory=list)
    # "NO" Schließer (contact numbers 13/14, 23/24…), "NC" Öffner (11/12, 21/22…), "" none
    contact: str = ""
    # the numbers placed copies start with, one for each end, row by row from the top left
    # (["1", "3", "5", "2", "4", "6"], ["A1", "A2"]); none: 13/14 or 11/12 if `contact` says so
    terminals: list[str] = field(default_factory=list)
    # its Kennbuchstabe: placed copies are named with it and the next free number (E1, E2…)
    letter: str = ""

    @property
    def key(self) -> tuple[str, str]:
        return (self.library.casefold(), self.name.casefold())

    def to_dict(self) -> dict:
        d = {"format": FORMAT, "version": VERSION, "name": self.name}
        if self.letter:
            d["letter"] = self.letter
        if self.fields:
            d["fields"] = list(self.fields)
        if self.contact:
            d["contact"] = self.contact
        if self.terminals:
            d["terminals"] = list(self.terminals)
        d["items"] = self.items
        return d


MAX_FIELD_LABELS = 20
MAX_FIELD_TEXT = 60


def check_field_text(value, label="field") -> str:
    """One line of at most MAX_FIELD_TEXT characters ("" allowed)."""
    if value is None:
        return ""
    if not isinstance(value, str) or "\n" in value or len(value.strip()) > MAX_FIELD_TEXT:
        raise SymbolError(
            tr(
                "A {label} must be one line of at most {max_field_text} characters.",
                label=label,
                max_field_text=MAX_FIELD_TEXT,
            )
        )
    return value.strip()


def check_field_labels(value) -> list[str]:
    """The field template of a library symbol: names, none empty, none twice."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_FIELD_LABELS:
        raise SymbolError(
            tr(
                "A symbol can have at most {max_field_labels} fields.",
                max_field_labels=MAX_FIELD_LABELS,
            )
        )
    out, seen = [], set()
    for v in value:
        label = check_field_text(v, tr("field name"))
        if label and label.casefold() not in seen:
            seen.add(label.casefold())
            out.append(label)
    return out


CONTACT_KINDS = ("NO", "NC")  # Schließer, Öffner


def check_contact(value) -> str:
    """ "NO" (Schließer), "NC" (Öffner) or "" (not a contact)."""
    if value in (None, ""):
        return ""
    if value not in CONTACT_KINDS:
        raise SymbolError('"contact" must be "NO" (Schließer) or "NC" (Öffner).')
    return value


MAX_TERMINALS = 12
MAX_TERMINAL_TEXT = 10


def check_terminals(value) -> list[str]:
    """The numbers at a symbol's ends ("" for an end without one), at most MAX_TERMINALS."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_TERMINALS:
        raise SymbolError(f'"terminals" must be a list of at most {MAX_TERMINALS} numbers')
    numbers = [check_field_text(n, "contact number") for n in value]
    if any(len(n) > MAX_TERMINAL_TEXT for n in numbers):
        raise SymbolError(f"a contact number has at most {MAX_TERMINAL_TEXT} characters")
    return numbers


MAX_LETTERS = 3


def check_letter(value) -> str:
    """The Kennbuchstabe, e.g. "E" or "UV" ("" = none); small letters become capitals."""
    if value is None:
        return ""
    text = value.strip().upper() if isinstance(value, str) else "?"
    if text and not (len(text) <= MAX_LETTERS and text.isascii() and text.isalpha()):
        raise SymbolError(tr("The letter must be 1 to {max} letters from A to Z.", max=MAX_LETTERS))
    return text


# ---------------------------------------------------------------- validation
def _number(d: dict, key: str, default: float | None = None) -> float:
    value = d.get(key, default)
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) > 1e300:
        value = math.inf  # (too big for a decimal number)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise SymbolError(f"'{key}' must be a number")
    return round(float(value), 4)


def _point(d: dict, key: str) -> list[float]:
    value = d.get(key)
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise SymbolError(f"'{key}' must be a pair [x, y]")
    return [_number({"v": v}, "v") for v in value]


def _color(d: dict, key: str, default: str) -> str:
    value = d.get(key, default)
    if not isinstance(value, str) or not _COLOR.match(value):
        raise SymbolError(f"'{key}' must be a color like #rrggbb")
    return value.lower()


# shapes stored as the 4 corners of their box
BOX_KINDS = ("rect", "ellipse", "triangle", "diamond", "hexagon", "cross", "halfellipse")
OPEN_KINDS = ("cross", "halfellipse")  # shapes without an inside: never filled


def _fill(d: dict) -> dict:
    """The optional fill color of a closed shape ({} when it has none)."""
    if d.get("fill") is None:
        return {}
    return {"fill": _color(d, "fill", "#000000")}


def validate_item(d) -> dict:
    """Returns a cleaned copy of a drawing element (with all default values filled in)."""
    if not isinstance(d, dict):
        raise SymbolError("an element must be an object")
    kind = d.get("type")
    if kind == "fill":
        polys = d.get("polys")
        if not isinstance(polys, list) or not polys or len(polys) > MAX_POLYS:
            raise SymbolError("a filled area must have 1 to 1000 polygons")
        clean, total = [], 0
        for poly in polys:
            if not isinstance(poly, list) or not 3 <= len(poly) <= MAX_POLY_POINTS:
                raise SymbolError("a polygon must have at least 3 points")
            total += len(poly)
            if total > MAX_POLY_POINTS:
                raise SymbolError("the filled area has too many points")
            clean.append([_point({"v": pt}, "v") for pt in poly])
        edge = d.get("edge", "inside")
        if edge not in ("inside", "center"):
            raise SymbolError("a filled area's 'edge' must be 'inside' or 'center'")
        out = {"type": "fill", "polys": clean, "color": _color(d, "color", "#d93025")}
        return {**out, "edge": "center"} if edge == "center" else out
    if kind in ("line", "arrow", "circle", "semicircle", "curve", "arc", *BOX_KINDS):
        width = _number(d, "width", 2.0)
        if not 0 < width <= 100:
            raise SymbolError("line width must be between 0 and 100")
        dash = d.get("dash", "solid")
        if dash not in DASHES:
            raise SymbolError(f"unknown line type '{dash}'")
        style = {
            "color": _color(d, "color", "#1a1a1a"),
            "width": width,
            "dash": dash,
            "color2": _color(d, "color2", "#f7d117"),
        }
        for key in ("dash_on", "dash_off"):  # a chosen spacing (otherwise the usual one)
            if d.get(key) is not None:
                style[key] = _number(d, key)
                if not 0.1 <= style[key] <= 1000:
                    raise SymbolError(f"'{key}' must be between 0.1 and 1000")
        if kind == "arc":  # part of a circle or oval: its box, where it starts, how far
            pts = d.get("p")
            if not isinstance(pts, (list, tuple)) or len(pts) != 4:
                raise SymbolError("an arc's 'p' must have exactly 4 points")
            clean = [_point({"v": pt}, "v") for pt in pts]
            if len({tuple(pt) for pt in clean}) < 3:
                raise SymbolError("an arc must not be flat")
            start, span = _number(d, "start"), _number(d, "span")
            if not (-360 <= span <= 360 and span != 0 and -360 <= start <= 360):
                raise SymbolError("an arc's 'span' must be between -360 and 360, not 0")
            return {"type": "arc", "p": clean, "start": start, "span": span, **style}
        if kind == "curve" or kind in BOX_KINDS:
            pts = d.get("p")
            if not isinstance(pts, (list, tuple)) or len(pts) != 4:
                raise SymbolError("'p' must have exactly 4 points")
            clean = [_point({"v": pt}, "v") for pt in pts]
            if kind != "curve" and len({tuple(pt) for pt in clean}) < 3:
                raise SymbolError(f"a {kind} must not be flat")
            fill = {} if kind in OPEN_KINDS else _fill(d)  # an X has no inside
            return {"type": kind, "p": clean, **style, **fill}
        if kind == "circle":
            radius = _number(d, "r")
            if not 0 < radius <= 100000:
                raise SymbolError("circle radius must be greater than 0")
            return {"type": "circle", "c": _point(d, "c"), "r": radius, **style, **_fill(d)}
        p1, p2 = _point(d, "p1"), _point(d, "p2")
        if kind == "semicircle":
            if p1 == p2:
                raise SymbolError("a half circle needs two different diameter ends")
            return {"type": "semicircle", "p1": p1, "p2": p2, **style}
        if p1 == p2 and kind == "arrow":
            raise SymbolError("an arrow needs two different ends")
        if kind == "arrow" and d.get("head") is not None:  # a resized arrow's head
            head = _number(d, "head")
            if not 0.01 <= head <= 100:
                raise SymbolError("an arrow's 'head' must be between 0.01 and 100")
            return {"type": kind, "p1": p1, "p2": p2, **style, "head": head}
        return {"type": kind, "p1": p1, "p2": p2, **style}
    if kind == "dot":
        clean = {"type": "dot", "c": _point(d, "c"), "color": _color(d, "color", "#1a1a1a")}
        if d.get("r") is not None:  # a resized dot (otherwise the usual size)
            radius = _number(d, "r")
            if not 0 < radius <= 1000:
                raise SymbolError("dot radius must be between 0 and 1000")
            clean["r"] = radius
        return clean
    if kind == "text":
        text = d.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
            raise SymbolError("text must not be empty and must be under 1000 characters")
        size = _number(d, "size", 20.0)
        if not 0 < size <= 1000:
            raise SymbolError("text size must be between 0 and 1000")
        return {
            "type": "text",
            "text": text,
            "x": _number(d, "x"),
            "y": _number(d, "y"),
            "angle": _number(d, "angle", 0.0) % 360,
            "size": size,
            "color": _color(d, "color", "#1a1a1a"),
        }
    raise SymbolError(f"unknown element type '{kind}'")


def validate_items(items) -> list[dict]:
    if not isinstance(items, list) or not items:
        raise SymbolError(tr("the symbol has no elements"))
    if len(items) > MAX_ITEMS:
        raise SymbolError(tr("the symbol has too many elements"))
    return [validate_item(i) for i in items]


def check_name(value, label: str = "name") -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > MAX_NAME:
        raise SymbolError(
            tr("{label} must be 1 to {max_name} characters", label=label, max_name=MAX_NAME)
        )
    return value.strip()


def check_library_name(value, label: str = tr("Library name")) -> str:
    """A library name is also a folder name, so some characters are not allowed."""
    name = check_name(value, label)
    if name.startswith(".") or any(c in _BAD_LIBRARY_CHARS or ord(c) < 32 for c in name):
        raise SymbolError(
            tr('{label} cannot start with a dot or contain any of / \\ : * ? " < > |', label=label)
        )
    return name


def check_folder_name(value) -> str:
    """A folder inside a library (e.g. "Resistors"): the same rules as a library name."""
    return check_library_name(value, tr("Folder name"))


MAX_FOLDER_DEPTH = 3  # e.g. Aufgelöst / Schaltgeräte / Schütze


def check_folder_path(value) -> str:
    """A folder with its parents, e.g. "Aufgelöst/Schaltgeräte" ("" = no folder)."""
    if not isinstance(value, str):
        raise SymbolError(tr("Folder name is not valid"))
    if not value.strip():
        return ""
    parts = [check_folder_name(part) for part in value.split("/")]
    if len(parts) > MAX_FOLDER_DEPTH:
        raise SymbolError(
            tr(
                "Folders can go only {max_folder_depth} levels deep.",
                max_folder_depth=MAX_FOLDER_DEPTH,
            )
        )
    return "/".join(parts)


def folder_key(path: str) -> tuple:
    """Sorts folders by name, each one followed by its subfolders."""
    return tuple(part.casefold() for part in path.split("/"))


def parent_folder(path: str) -> str:
    return path.rpartition("/")[0]


def parse_symbol(data, library: str, path: Path | None = None) -> SymbolDef:
    if not isinstance(data, dict) or data.get("format") not in FORMATS:
        raise SymbolError(tr("this is not a symbol file of this program"))
    version = data.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version > VERSION:
        raise SymbolError(tr("the file was made with a newer version of the program"))
    name = check_name(data.get("name"))
    fields = check_field_labels(data.get("fields"))
    contact = check_contact(data.get("contact"))
    letter = check_letter(data.get("letter"))
    items = validate_items(data.get("items"))
    return SymbolDef(
        name,
        library,
        items,
        path,
        fields=fields,
        contact=contact,
        terminals=check_terminals(data.get("terminals")),
        letter=letter,
    )


def _slug(text: str) -> str:
    slug = re.sub(r"[^\w\-]+", "-", text.strip().casefold()).strip("-_")
    return slug[:60] or "symbol"


# ---------------------------------------------------------------- libraries
# the libraries that come with the program (e.g. "Elektrotechnik")
BUILTIN_DIR = Path(__file__).resolve().parent.parent / "resources" / "libraries"


def builtin_is_editable(builtin: Path = BUILTIN_DIR) -> bool:
    """True when the program runs from its project folder (a git checkout, as with
    `uv run ohmplan`): then the built-in libraries are edited right there, to be committed.
    An installed program cannot change them."""
    project = builtin.resolve().parents[3]  # <project>/src/ohmplan/resources/libraries
    return (project / "pyproject.toml").is_file() and (project / ".git").exists()


class SymbolLibrary:
    """All of the user's symbol libraries: one folder per library, one JSON file per symbol.
    A library can have folders (e.g. "Resistors", "Contacts"), and folders can have
    subfolders, up to MAX_FOLDER_DEPTH deep. A folder is named by its path, like
    "Aufgelöst/Schaltgeräte".
    A symbol name is unique in its whole library, whatever folder the symbol is in, so a
    drawing finds its symbols again after they are moved between folders."""

    def __init__(
        self,
        root: Path | str,
        builtin: Path | str | None = None,
        builtin_editable: bool = False,
    ):
        """`root`: the user's own libraries. `builtin`: libraries that come with the program;
        they are shown with the user's (a user library of the same name is hidden), and can
        only be changed when `builtin_editable`. They can never be renamed or deleted here."""
        self.root = Path(root)
        self.builtin = Path(builtin) if builtin is not None else None
        self.builtin_editable = builtin_editable
        self.errors: list[str] = []

    # --- libraries ---
    def _builtin_names(self) -> list[str]:
        if self.builtin is None or not self.builtin.is_dir():
            return []
        return [p.name for p in self.builtin.iterdir() if p.is_dir() and not p.name.startswith(".")]

    def is_builtin(self, library: str) -> bool:
        wanted = (library or "").strip().casefold()
        return any(n.casefold() == wanted for n in self._builtin_names())

    def is_editable(self, library: str) -> bool:
        """False for a built-in library of an installed program."""
        return not self.is_builtin(library) or self.builtin_editable

    def _check_editable(self, library: str) -> None:
        if not self.is_editable(library):
            raise SymbolError(
                tr(
                    '"{library}" comes with OhmPlan and cannot be changed. Copy its symbols into a library of your own to change them.',
                    library=library,
                )
            )

    def _dir(self, library: str) -> Path:
        name = check_library_name(library)
        if self.is_builtin(name):
            wanted = name.strip().casefold()
            return self.builtin / next(n for n in self._builtin_names() if n.casefold() == wanted)
        return self.root / name

    def _existing(self, library: str) -> str | None:
        """The library's name as it is on disk (names are not case sensitive), or None."""
        wanted = library.strip().casefold()
        return next((n for n in self.libraries() if n.casefold() == wanted), None)

    def libraries(self) -> list[str]:
        """The built-in libraries first, then the user's."""
        builtin = sorted(self._builtin_names(), key=str.casefold)
        taken = {n.casefold() for n in builtin}
        own = []
        if self.root.is_dir():
            own = [
                p.name
                for p in self.root.iterdir()
                if p.is_dir() and not p.name.startswith(".") and p.name.casefold() not in taken
            ]
        return builtin + sorted(own, key=str.casefold)

    def create_library(self, name: str) -> str:
        name = check_library_name(name)
        if self._existing(name) is not None:
            raise SymbolError(tr('A library named "{name}" already exists.', name=name))
        self._dir(name).mkdir(parents=True)
        return name

    def rename_library(self, old: str, new: str) -> str:
        new = check_library_name(new)
        current = self._existing(old)
        if current is None:
            raise SymbolError(tr('There is no library named "{old}".', old=old))
        if self.is_builtin(current):
            raise SymbolError(
                tr('"{current}" comes with OhmPlan and cannot be renamed.', current=current)
            )
        other = self._existing(new)
        if other is not None and other != current:
            raise SymbolError(tr('A library named "{new}" already exists.', new=new))
        if new != current:
            self._dir(current).rename(self.root / new)
        return new

    def delete_library(self, name: str) -> None:
        current = self._existing(name)
        if current is None:
            raise SymbolError(tr('There is no library named "{name}".', name=name))
        if self.is_builtin(current):
            raise SymbolError(
                tr('"{current}" comes with OhmPlan and cannot be deleted.', current=current)
            )
        shutil.rmtree(self._dir(current))

    # --- reading ---
    def _read(self, path: Path, library: str) -> SymbolDef:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise SymbolError(tr("the file is too large"))
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as e:  # (also: not UTF-8, not JSON)
            raise SymbolError(tr("the file cannot be read ({e})", e=e)) from e
        return parse_symbol(data, library, path)

    def load(self, library: str) -> list[SymbolDef]:
        """The symbols of one library, sorted by name. Broken files are skipped and the
        reason is kept in `errors`."""
        self.errors = []
        current = self._existing(library)
        if current is None:
            return []
        symbols = {}
        base = self._dir(current)
        places = [("", base)] + [(f, base / f) for f in self.folders(current)]
        for folder, directory in places:
            for path in sorted(directory.glob("*.json")):
                try:
                    sym = self._read(path, current)
                except SymbolError as e:
                    shown = f"{folder}/{path.name}" if folder else path.name
                    self.errors.append(f"{shown}: {e}")
                    continue
                sym.folder = folder
                symbols.setdefault(sym.key, sym)
        return sorted(symbols.values(), key=lambda s: s.key)

    # --- folders inside a library ---
    def folders(self, library: str) -> list[str]:
        """Every folder of the library as a path ("Aufgelöst", "Aufgelöst/Schaltgeräte"...),
        each folder followed by its subfolders."""
        current = self._existing(library)
        if current is None:
            return []
        out = []

        def walk(directory: Path, prefix: str, depth: int):
            for p in directory.iterdir():
                if p.is_dir() and not p.name.startswith("."):
                    path = f"{prefix}/{p.name}" if prefix else p.name
                    out.append(path)
                    if depth < MAX_FOLDER_DEPTH:
                        walk(p, path, depth + 1)

        walk(self._dir(current), "", 1)
        return sorted(out, key=folder_key)

    def _existing_folder(self, library: str, folder: str) -> str | None:
        wanted = folder_key("/".join(part.strip() for part in folder.split("/")))
        return next((f for f in self.folders(library) if folder_key(f) == wanted), None)

    def _library_or_error(self, library: str) -> str:
        """The library's name as on disk; an error if it is missing or cannot be changed."""
        current = self._existing(library)
        if current is None:
            raise SymbolError(tr('There is no library named "{library}".', library=library))
        self._check_editable(current)
        return current

    def create_folder(self, library: str, name: str, parent: str = "") -> str:
        """Makes a folder (in `parent`, a folder path, or at the top). Returns its path."""
        library = self._library_or_error(library)
        name = check_folder_name(name)
        if parent:
            found = self._existing_folder(library, parent)
            if found is None:
                raise SymbolError(tr('There is no folder named "{parent}".', parent=parent))
            parent = found
        path = check_folder_path(f"{parent}/{name}" if parent else name)
        if self._existing_folder(library, path) is not None:
            where = f'"{parent}"' if parent else f'"{library}"'
            raise SymbolError(
                tr('A folder named "{name}" already exists in {where}.', name=name, where=where)
            )
        (self._dir(library) / path).mkdir()
        return path

    def rename_folder(self, library: str, old: str, new: str) -> str:
        """Gives a folder (a path) a new name; it stays where it is. Returns its new path."""
        library = self._library_or_error(library)
        new = check_folder_name(new)
        current = self._existing_folder(library, old)
        if current is None:
            raise SymbolError(tr('There is no folder named "{old}".', old=old))
        parent = parent_folder(current)
        new_path = f"{parent}/{new}" if parent else new
        other = self._existing_folder(library, new_path)
        if other is not None and other != current:
            where = f'"{parent}"' if parent else f'"{library}"'
            raise SymbolError(
                tr('A folder named "{new}" already exists in {where}.', new=new, where=where)
            )
        if new_path != current:
            (self._dir(library) / current).rename(self._dir(library) / new_path)
        return new_path

    def delete_folder(self, library: str, name: str) -> None:
        """Deletes a folder (a path) with its subfolders and the symbols in them."""
        library = self._library_or_error(library)
        current = self._existing_folder(library, name)
        if current is None:
            raise SymbolError(tr('There is no folder named "{name}".', name=name))
        shutil.rmtree(self._dir(library) / current)

    def move(self, symbol: SymbolDef, folder: str) -> SymbolDef:
        """Moves a symbol into another folder (a path) of its library ("" = out of any
        folder)."""
        if symbol.path is None:
            raise SymbolError(tr("This symbol is not stored in a library."))
        self._check_editable(symbol.library)
        folder = self._folder_for(symbol.library, folder)
        if folder == symbol.folder:
            return symbol
        old = symbol.path
        symbol.folder = folder
        self._write(symbol)
        if old != symbol.path:
            old.unlink(missing_ok=True)
        return symbol

    def _folder_for(self, library: str, folder: str) -> str:
        """The folder's path as on disk; folders that do not exist yet are created."""
        path = check_folder_path(folder or "")
        if not path:
            return ""
        self._check_editable(library)
        done = ""
        for part in path.split("/"):
            wanted = f"{done}/{part}" if done else part
            existing = self._existing_folder(library, wanted)
            if existing is None:
                (self._dir(library) / wanted).mkdir(parents=True, exist_ok=True)
                existing = wanted
            done = existing
        return done

    def find(self, library: str, name: str) -> SymbolDef | None:
        wanted = name.strip().casefold()
        return next((s for s in self.load(library) if s.name.casefold() == wanted), None)

    # --- writing ---
    def _path_for(self, symbol: SymbolDef) -> Path:
        """File path for a symbol; never touches the file of another symbol with the same slug."""
        folder = (
            self._dir(symbol.library) / symbol.folder
            if symbol.folder
            else self._dir(symbol.library)
        )
        base = _slug(symbol.name)
        for n in range(1, 1000):
            path = folder / f"{base}{'' if n == 1 else f'-{n}'}.json"
            if not path.exists():
                return path
            try:
                if self._read(path, symbol.library).key == symbol.key:
                    return path  # the same symbol: it is overwritten
            except SymbolError:
                continue
        raise SymbolError(tr("no free file name"))

    def _write(self, symbol: SymbolDef) -> SymbolDef:
        self._check_editable(symbol.library)
        folder = self._dir(symbol.library)
        if symbol.folder:
            folder = folder / symbol.folder
        folder.mkdir(parents=True, exist_ok=True)
        path = self._path_for(symbol)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(symbol.to_dict(), f, ensure_ascii=False, indent=1)
            os.replace(tmp, path)  # atomic: the file is never left half written
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        symbol.path = path
        return symbol

    def save(
        self,
        library: str,
        name: str,
        items: list[dict],
        folder: str | None = None,
        fields: list[str] | None = None,
        contact: str | None = None,
        letter: str | None = None,
    ):
        """Saves (or overwrites) a symbol. A library or folder that does not exist yet is
        created. `folder` None: an existing symbol stays in its folder, a new one goes to the
        top of the library. A symbol with the same name in another folder is replaced.
        `fields`, `contact`, `letter` None: an existing symbol keeps its own."""
        library = self._existing(library) or check_library_name(library)
        name = check_name(name)
        items = validate_items(items)
        self._check_editable(library)
        self._dir(library).mkdir(parents=True, exist_ok=True)
        old = self.find(library, name)
        if folder is None:
            folder = old.folder if old is not None else ""
        if fields is None:
            fields = list(old.fields) if old is not None else []
        if contact is None:
            contact = old.contact if old is not None else ""
        if letter is None:
            letter = old.letter if old is not None else ""
        symbol = SymbolDef(
            name,
            library,
            items,
            folder=self._folder_for(library, folder),
            fields=check_field_labels(fields),
            contact=check_contact(contact),
            terminals=list(old.terminals) if old is not None else [],
            letter=check_letter(letter),
        )
        self._write(symbol)
        if old is not None and old.path != symbol.path:
            old.path.unlink(missing_ok=True)  # it moved to another folder
        return symbol

    def rename(self, symbol: SymbolDef, new: str) -> SymbolDef:
        """Gives a saved symbol a new name (in the same library and folder). Drawings that
        use it keep their own copy, so they are not affected."""
        if symbol.path is None:
            raise SymbolError(tr("This symbol is not stored in a library."))
        new = check_name(new, tr("Symbol name"))
        if new == symbol.name:
            return symbol
        other = self.find(symbol.library, new)
        if other is not None and other.path != symbol.path:
            raise SymbolError(
                tr(
                    'There is already a symbol named "{name}" in "{library}".',
                    name=other.name,
                    library=symbol.library,
                )
            )
        old = symbol.path
        renamed = SymbolDef(
            new,
            symbol.library,
            symbol.items,
            folder=symbol.folder,
            fields=list(symbol.fields),
            contact=symbol.contact,
            terminals=list(symbol.terminals),
            letter=symbol.letter,
        )
        self._write(renamed)
        if old != renamed.path:
            old.unlink(missing_ok=True)
        return renamed

    def set_letter(self, symbol: SymbolDef, letter: str) -> SymbolDef:
        """Changes the letter that placed copies are named with ("" = none)."""
        if symbol.path is None:
            raise SymbolError(tr("This symbol is not stored in a library."))
        return self._write(replace(symbol, letter=check_letter(letter)))

    def delete(self, symbol: SymbolDef) -> None:
        if symbol.path is None:
            raise SymbolError(tr("This symbol is not stored in a library."))
        self._check_editable(symbol.library)
        symbol.path.unlink(missing_ok=True)

    def import_file(self, library: str, path: Path | str, folder: str = "") -> SymbolDef:
        """Imports a symbol file. Never overwrites: with the same name it adds (2)."""
        library = self._existing(library) or check_library_name(library)
        self._check_editable(library)
        symbol = self._read(Path(path), library)
        self._dir(library).mkdir(parents=True, exist_ok=True)
        symbol.folder = self._folder_for(library, folder)
        base = symbol.name
        n = 1
        while self.find(library, symbol.name) is not None:
            n += 1
            symbol.name = f"{base} ({n})"
        symbol.path = None
        return self._write(symbol)

    def export(self, symbol: SymbolDef, dest: Path | str) -> None:
        Path(dest).write_text(
            json.dumps(symbol.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8"
        )
