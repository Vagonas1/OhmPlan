"""The languages: no text forgotten, and the program really starts in German."""

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from ohmplan import language

SOURCE = Path(language.__file__).parent
TRANSLATIONS = {
    k: SOURCE / f"resources/languages/{k}.json" for k in language.LANGUAGES if k != "en"
}


def texts() -> set[str]:
    found = set()
    for file in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                text = node.args[0]
                assert isinstance(text, ast.Constant), (
                    f"{file.name}:{node.lineno}: not a plain text"
                )
                found.add(text.value)
                places = set(re.findall(r"\{(\w+)", text.value))
                assert places == {k.arg for k in node.keywords}, f"{file.name}:{node.lineno}"
    return found


@pytest.mark.parametrize("code", TRANSLATIONS)
def test_every_text_is_translated(code):
    data = json.loads(TRANSLATIONS[code].read_text(encoding="utf-8"))
    assert texts() - set(data) == set(), "missing"
    assert set(data) - texts() == set(), "no longer used"
    for english, other in data.items():
        assert other.strip(), english
        places = [sorted(re.findall(r"\{[^}]*\}", t)) for t in (english, other)]
        assert places[0] == places[1], english
        assert english.count("&") == other.count("&"), english


def test_a_missing_or_wrong_translation_shows_english(monkeypatch):
    monkeypatch.setattr(language, "_texts", {"Saved: {path}": "Gespeichert: {pfad}"})
    assert language.tr("Not there") == "Not there"
    assert language.tr("Saved: {path}", path="x") == "Saved: x"


def test_an_unknown_language_is_english():
    language.set_language("xx")
    assert language.current == "en" and language.tr("Save as symbol") == "Save as symbol"


STARTED = """
import json, sys
from pathlib import Path
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication, QDialogButtonBox
QStandardPaths.setTestModeEnabled(False)
QStandardPaths.writableLocation = staticmethod(lambda _where: sys.argv[1])
from ohmplan import app as program
app = QApplication([])
program.choose_language(app)
from ohmplan.gui.main_window import MainWindow
from ohmplan.gui.options_dialog import OptionsDialog
from ohmplan.gui.title_block import today
w = MainWindow(library_dir=Path(sys.argv[1]) / "libraries")
menus = {}
for a in w.menuBar().actions():
    menus[a.text()] = [b.text() for b in a.menu().actions() if b.text()] if a.menu() else []
d = OptionsDialog(w, w.project.options)
print(json.dumps({
    "menus": menus,
    "tabs": [d.tabs.tabText(i) for i in range(d.tabs.count())],
    "cancel": d.findChild(QDialogButtonBox).button(QDialogButtonBox.Cancel).text(),
    "page": w.project.pages[0].name,
    "today": today(),
    "pen": w.view.tools["pen"].name,
}))
w.close()
"""


def start(folder, wanted):
    (folder / "options.json").write_text(json.dumps({"language": wanted}), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", STARTED, str(folder)],
        check=True,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_the_program_starts_in_german(tmp_path):
    said = start(tmp_path, "de")
    assert said["tabs"][0] == "Allgemein" and said["page"] == "Seite 1" and said["pen"] == "Stift"
    assert said["cancel"].replace("&", "") == "Abbrechen"
    assert re.fullmatch(r"\d\d\.\d\d\.\d\d(\d\d)?", said["today"])
    assert "&Datei" in said["menus"] and "&Bearbeiten" in said["menus"]
    for name, entries in {"": list(said["menus"]), **said["menus"]}.items():
        keys = [m.lower() for t in entries for m in re.findall(r"&(\w)", t)]
        assert len(keys) == len(set(keys)), f"the same letter twice in the menu {name}: {entries}"


def test_the_program_starts_in_english(tmp_path):
    said = start(tmp_path, "en")
    assert said["tabs"][0] == "General" and said["page"] == "Page 1"
