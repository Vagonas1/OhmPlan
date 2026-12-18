"""Project files (.cep): a project is a list of named pages, each with its drawing.

No Qt here, so it can be tested on its own. A project file is JSON:

    {"format": "circuit-editor-project", "version": 1,
     "pages": [{"name": "Page 1", "items": [ ...elements... ]}, ...]}

Elements are the same as in symbol files (line, circle, semicircle, curve, fill, dot, text),
plus placed symbols:

    {"type": "symbol", "name": "Resistor", "library": "Basic",
     "x": 200, "y": 120, "angle": 90, "scale": 1, "items": [ ...the symbol's elements... ]}

A placed symbol carries a copy of its drawing, so a project opens the same way even if the
symbol was later changed or deleted from its library.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from circuit_editor.io.symbol_library import (
    SymbolError,
    _number,
    check_name,
    validate_item,
    validate_items,
)

FORMAT = "circuit-editor-project"
VERSION = 1
EXTENSION = ".cep"
MAX_PAGES = 1000
MAX_PAGE_ITEMS = 100_000
MAX_FILE_BYTES = 200_000_000


class ProjectError(ValueError):
    """The project file cannot be read or written; the message is for the user."""


def validate_record(d) -> dict:
    """Returns a cleaned copy of one element of a page."""
    if isinstance(d, dict) and d.get("type") == "symbol":
        scale = _number(d, "scale", 1.0)
        if not 0 < scale <= 1000:
            raise SymbolError("symbol scale must be between 0 and 1000")
        return {
            "type": "symbol",
            "name": check_name(d.get("name"), "symbol name"),
            "library": check_name(d.get("library", "") or "-", "library name"),
            "x": _number(d, "x"),
            "y": _number(d, "y"),
            "angle": _number(d, "angle", 0.0) % 360,
            "scale": scale,
            "items": validate_items(d.get("items")),
        }
    return validate_item(d)


def parse_project(data) -> list[tuple[str, list[dict]]]:
    """[(page name, elements), ...] from the JSON data of a project file."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ProjectError("This is not a project file of this program.")
    version = data.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version > VERSION:
        raise ProjectError("The file was made with a newer version of the program.")
    pages = data.get("pages")
    if not isinstance(pages, list) or not pages or len(pages) > MAX_PAGES:
        raise ProjectError("The project must have 1 to 1000 pages.")
    out = []
    for n, page in enumerate(pages, 1):
        if not isinstance(page, dict):
            raise ProjectError(f"Page {n} is not valid.")
        items = page.get("items", [])
        if not isinstance(items, list) or len(items) > MAX_PAGE_ITEMS:
            raise ProjectError(f"Page {n} has too many elements.")
        try:
            name = check_name(page.get("name"), "page name")
            records = [validate_record(d) for d in items]
        except SymbolError as e:
            raise ProjectError(f"Page {n}: {e}") from e
        out.append((name, records))
    return out


def project_data(pages) -> dict:
    """JSON data for a project; `pages` is [(name, elements), ...]."""
    return {
        "format": FORMAT,
        "version": VERSION,
        "pages": [{"name": name, "items": items} for name, items in pages],
    }


def read_project(path: Path | str) -> list[tuple[str, list[dict]]]:
    path = Path(path)
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ProjectError("The file is too large.")
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ProjectError(f"The file cannot be read ({e}).") from e
    return parse_project(data)


def write_project(path: Path | str, pages) -> None:
    """Writes the project atomically: a failed save never leaves a half-written file."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(project_data(pages), f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
