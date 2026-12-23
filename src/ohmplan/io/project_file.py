"""Project files (.cep): a project is a list of named pages, each with its drawing.

No Qt here, so it can be tested on its own. A project file is JSON:

    {"format": "ohmplan-project", "version": 1,
     "pages": [{"name": "Page 1", "items": [ ...elements... ]}, ...]}

Elements are the same as in symbol files (line, circle, semicircle, curve, fill, dot, text),
plus placed symbols:

    {"type": "symbol", "name": "Resistor", "library": "Basic",
     "x": 200, "y": 120, "angle": 90, "scale": 1, "items": [ ...the symbol's elements... ]}

Optional "mirror": true: the symbol is mirrored left-right, then turned by "angle".
Optional "ref": the symbol's name on the drawing (e.g. "E1"), shown next to it. Optional
"letter": the letter its library symbol has; a copy of it gets the next free number.
Optional "fields": [{"label": "Nennstrom", "value": "16 A", "show": true, "at": [dx, dy]}]
(values shown next to the symbol) and "ref_at": [dx, dy]: where a dragged name or value is,
its left middle point from the symbol's insertion point (none: right of the symbol).
Optional "contact": "NO" (Schließer) or "NC" (Öffner), with "terminals": its two contact
numbers (e.g. ["13", "14"]), shown at its ends, and "terminals_at": [[dx, dy] or null, ...].
Optional "text_size": how big the name, values and contact numbers are (1 = normal, 0.2 to
5); they also grow with "scale", and so do the dragged places ("ref_at", "at"...), which are
given for scale 1.
A placed symbol carries a copy of its drawing, so a project opens the same way even if the
symbol was later changed or deleted from its library.

Optional, for the frame and title block on every page (no "title_block": none shown):

    "title_block": {"show": true, "company": "...", "drawn_by": "...", "date": "...",
                    "project": "...", "hidden": ["date", ...],
                    "fields": [{"caption": "Checked by", "text": "...", "show": true}, ...]}

"hidden" lists built-in fields switched off (company, project, drawn_by, date, page);
"fields" are your own.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from ohmplan.io.symbol_library import (
    SymbolError,
    _number,
    check_contact,
    check_field_text,
    check_letter,
    check_name,
    validate_item,
    validate_items,
)
from ohmplan.language import tr

FORMAT = "ohmplan-project"
FORMATS = (FORMAT, "circuit-editor-project")  # files from before the program was renamed
VERSION = 1
EXTENSION = ".cep"
MAX_PAGES = 1000
MAX_PAGE_ITEMS = 100_000
MAX_FILE_BYTES = 200_000_000
TITLE_FIELDS = ("company", "drawn_by", "date", "project")
TITLE_BUILT_IN = (*TITLE_FIELDS, "page")
MAX_TITLE_TEXT = 200
MAX_TITLE_FIELDS = 50


class ProjectError(ValueError):
    """The project file cannot be read or written; the message is for the user."""


MAX_REF = 40


def _ref(value) -> str:
    """The name of a placed symbol (Betriebsmittelkennzeichen, e.g. E1 or -Q12)."""
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > MAX_REF or "\n" in value:
        raise SymbolError("a symbol's name must be one line of at most 40 characters")
    return value.strip()


def _at(value):
    """Where a dragged name or field is: [dx, dy] from the symbol, or None."""
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != 2:
        raise SymbolError("a text position must be [dx, dy]")
    return [_number({"v": value[0]}, "v"), _number({"v": value[1]}, "v")]


def _text_size(d) -> dict:
    """How big the symbol's texts are drawn (1 = normal), from 0.2 to 5."""
    if d.get("text_size") is None:
        return {}
    size = _number(d, "text_size")
    if not 0.2 <= size <= 5:
        raise SymbolError('"text_size" must be between 0.2 and 5')
    return {"text_size": size}


def _terminals(d) -> dict:
    """A contact's two numbers ("terminals": ["13", "14"]) and where they were dragged."""
    numbers = d.get("terminals")
    if numbers is None:
        return {}
    if not isinstance(numbers, list) or len(numbers) != 2:
        raise SymbolError('"terminals" must be two contact numbers, e.g. ["13", "14"]')
    numbers = [check_field_text(n, "contact number") for n in numbers]
    if any(len(n) > 10 for n in numbers):
        raise SymbolError("a contact number has at most 10 characters")
    ats = d.get("terminals_at")
    if ats is None:
        return {"terminals": numbers}
    if not isinstance(ats, list) or len(ats) != 2:
        raise SymbolError('"terminals_at" must be two positions')
    return {"terminals": numbers, "terminals_at": [_at(a) for a in ats]}


def _letter(value) -> str:
    """Only for naming copies: a letter that is not valid never stops a file from opening."""
    try:
        return check_letter(value)
    except SymbolError:
        return ""


def _fields(value) -> list[dict]:
    """The fields of a placed symbol: [{"label", "value", "show", "at"}]."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 30:
        raise SymbolError("a symbol can have at most 30 fields")
    out = []
    for f in value:
        if not isinstance(f, dict):
            raise SymbolError("a symbol field is not valid")
        out.append(
            {
                "label": check_field_text(f.get("label"), tr("field name")),
                "value": check_field_text(f.get("value"), tr("field value")),
                "show": f.get("show", True) is not False,
                "at": _at(f.get("at")),
            }
        )
    return out


def validate_record(d) -> dict:
    """Returns a cleaned copy of one element of a page."""
    if isinstance(d, dict) and d.get("type") == "symbol":
        scale = _number(d, "scale", 1.0)
        if not 0 < scale <= 1000:
            raise SymbolError("symbol scale must be between 0 and 1000")
        return {
            "type": "symbol",
            "name": check_name(d.get("name"), tr("symbol name")),
            "library": check_name(d.get("library", "") or "-", tr("library name")),
            "x": _number(d, "x"),
            "y": _number(d, "y"),
            "angle": _number(d, "angle", 0.0) % 360,
            "scale": scale,
            "mirror": d.get("mirror") is True,
            "ref": _ref(d.get("ref")),
            "ref_at": _at(d.get("ref_at")),
            "fields": _fields(d.get("fields")),
            "contact": check_contact(d.get("contact")),
            "letter": _letter(d.get("letter")),
            **_text_size(d),
            **_terminals(d),
            "items": validate_items(d.get("items")),
        }
    return validate_item(d)


def parse_project(data) -> list[tuple[str, list[dict]]]:
    """[(page name, elements), ...] from the JSON data of a project file."""
    if not isinstance(data, dict) or data.get("format") not in FORMATS:
        raise ProjectError(tr("This is not a project file of this program."))
    version = data.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version > VERSION:
        raise ProjectError(tr("The file was made with a newer version of the program."))
    pages = data.get("pages")
    if not isinstance(pages, list) or not pages or len(pages) > MAX_PAGES:
        raise ProjectError(tr("The project must have 1 to 1000 pages."))
    out = []
    for n, page in enumerate(pages, 1):
        if not isinstance(page, dict):
            raise ProjectError(f"Page {n} is not valid.")
        items = page.get("items", [])
        if not isinstance(items, list) or len(items) > MAX_PAGE_ITEMS:
            raise ProjectError(f"Page {n} has too many elements.")
        try:
            name = check_name(page.get("name"), tr("page name"))
            records = [validate_record(d) for d in items]
        except SymbolError as e:
            raise ProjectError(f"Page {n}: {e}") from e
        out.append((name, records))
    return out


def parse_title_block(data) -> dict | None:
    """The title block of a project file ({"show": bool, and the text fields}), or None."""
    block = data.get("title_block") if isinstance(data, dict) else None
    if block is None:
        return None
    if not isinstance(block, dict):
        raise ProjectError("The title block is not valid.")
    out = {"show": block.get("show", True)}
    if not isinstance(out["show"], bool):
        raise ProjectError("The title block is not valid.")
    for key in TITLE_FIELDS:
        text = block.get(key, "")
        if not isinstance(text, str) or len(text) > MAX_TITLE_TEXT:
            raise ProjectError(f"The title block's '{key}' is not valid.")
        out[key] = text
    hidden = block.get("hidden", [])
    if not isinstance(hidden, list) or any(k not in TITLE_BUILT_IN for k in hidden):
        raise ProjectError("The title block's 'hidden' is not valid.")
    out["hidden"] = list(dict.fromkeys(hidden))
    fields = block.get("fields", [])
    if not isinstance(fields, list) or len(fields) > MAX_TITLE_FIELDS:
        raise ProjectError("The title block's 'fields' are not valid.")
    out["fields"] = []
    for f in fields:
        ok = isinstance(f, dict)
        caption, text, show = (
            (f.get("caption"), f.get("text", ""), f.get("show", True)) if ok else (None, None, None)
        )
        if not (
            isinstance(caption, str)
            and isinstance(text, str)
            and isinstance(show, bool)
            and len(caption) <= MAX_TITLE_TEXT
            and len(text) <= MAX_TITLE_TEXT
        ):
            raise ProjectError("A field of the title block is not valid.")
        out["fields"].append({"caption": caption, "text": text, "show": show})
    return out


def project_data(pages, title_block: dict | None = None) -> dict:
    """JSON data for a project; `pages` is [(name, elements), ...]."""
    data = {
        "format": FORMAT,
        "version": VERSION,
        "pages": [{"name": name, "items": items} for name, items in pages],
    }
    if title_block is not None:
        data["title_block"] = title_block
    return data


def read_project(path: Path | str) -> list[tuple[str, list[dict]]]:
    return read_project_file(path)[0]


def read_project_file(path: Path | str) -> tuple[list[tuple[str, list[dict]]], dict | None]:
    """(pages, title block or None)."""
    path = Path(path)
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ProjectError(tr("The file is too large."))
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ProjectError(tr("The file cannot be read ({e}).", e=e)) from e
    return parse_project(data), parse_title_block(data)


def write_project(path: Path | str, pages, title_block: dict | None = None) -> None:
    """Writes the project atomically: a failed save never leaves a half-written file."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            data = project_data(pages, title_block)
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
