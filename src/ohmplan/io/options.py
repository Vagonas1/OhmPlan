"""The user's options: a small JSON file next to the libraries.

No Qt here, so it can be tested on its own. A missing or damaged file, or a value that makes no
sense, never stops the program: the usual value is used instead.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from ohmplan.language import LANGUAGES

WIDTHS_MM = (0.25, 0.5, 0.75, 1.0, 1.5, 2.0)
TEXT_SIZES_MM = (2.5, 3.5, 5.0, 7.0, 10.0, 14.0)
GRIDS = ("dots", "lines", "none")
STRENGTHS = ("light", "normal", "strong")
NAMES = ("plain", "minus", "off")
WHEEL_SPEEDS = (0.5, 1.0, 1.5, 2.0)  # times the usual speed
AUTOSAVE_MINUTES = (0, 1, 2, 5, 10, 15)  # 0 = off
MAX_TEXT = 120  # as in the title block
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass(frozen=True)
class Options:
    # General: "auto" is the language of the system
    language: str = "auto"
    # Drawing: how new elements look, and the help while drawing
    line_width_mm: float = 0.25
    line_color: str = "#1a1a1a"
    text_mm: float = 3.5
    grid: str = "none"
    grid_strength: str = "normal"
    crosshair: bool = True
    guides: bool = True
    connect: bool = True  # ends of symbols and wires snap to each other
    hints: bool = True  # the bar that shows which keys work now
    follow: bool = True  # wires follow a symbol that is moved
    terminals: bool = True  # new symbols have contact numbers (13/14, A1/A2)
    links: bool = True  # a coil shows where its contacts are
    names: str = "plain"  # automatic names of placed symbols: E1, -E1, or none
    # Mouse
    wheel_reversed: bool = False
    wheel_speed: float = 1.0
    # Title block: every new project starts with these
    company: str = ""
    drawn_by: str = ""
    # Autosave
    autosave_minutes: int = 5


CHOICES = {
    "language": ("auto", *LANGUAGES),
    "line_width_mm": WIDTHS_MM,
    "text_mm": TEXT_SIZES_MM,
    "grid": GRIDS,
    "grid_strength": STRENGTHS,
    "names": NAMES,
    "wheel_speed": WHEEL_SPEEDS,
    "autosave_minutes": AUTOSAVE_MINUTES,
}


def _valid(name: str, value) -> bool:
    usual = getattr(Options, name)
    if isinstance(usual, bool):
        return isinstance(value, bool)
    if name in CHOICES:
        return not isinstance(value, (bool, list, dict)) and value in CHOICES[name]
    if name == "line_color":
        return isinstance(value, str) and _COLOR.fullmatch(value) is not None
    return isinstance(value, str) and len(value) <= MAX_TEXT and value.isprintable()


def read_options(path: Path) -> Options:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Options()
    if not isinstance(data, dict):
        return Options()
    names = [f.name for f in fields(Options)]
    return Options(**{n: data[n] for n in names if n in data and _valid(n, data[n])})


def write_options(path: Path, options: Options) -> None:
    """Raises OSError if it cannot be written; the old file then stays as it was."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(options), f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
