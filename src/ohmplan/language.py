"""The program's language. Every text the user sees is written in English in the code, inside
tr("…"); resources/languages/<language>.json says what it is in another language. A text that is
missing there is shown in English.

The language is chosen once, before the windows' code is loaded (see app.py), so tr() can be used
anywhere, also for constants. No Qt here.
"""

import json
from pathlib import Path

LANGUAGES = {"en": "English", "de": "Deutsch"}
FOLDER = Path(__file__).resolve().parent / "resources" / "languages"

_texts: dict[str, str] = {}
current = "en"


def set_language(language: str) -> None:
    global current
    _texts.clear()
    current = "en"
    if language == "en" or language not in LANGUAGES:
        return
    try:
        data = json.loads((FOLDER / f"{language}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return  # English, rather than not starting
    _texts.update({k: v for k, v in data.items() if isinstance(v, str) and v})
    current = language


def tr(text: str, /, **values) -> str:
    """The text in the program's language. `values` go into its {places}:
    tr("Saved: {path}", path=path)"""
    shown = _texts.get(text, text)
    if not values:
        return shown
    try:
        return shown.format(**values)
    except (KeyError, IndexError, ValueError):  # a mistake in the translation
        return text.format(**values)
