"""The options, and the safety copies (autosave)."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from ohmplan.gui.autosave import Autosave
from ohmplan.gui.items import WireItem
from ohmplan.gui.main_window import MainWindow
from ohmplan.gui.options_dialog import OptionsDialog
from ohmplan.gui.project import Project
from ohmplan.io.options import Options, read_options, write_options
from ohmplan.io.project_file import read_project_file

OTHER = Options(
    language="de",
    line_width_mm=0.5,
    line_color="#123456",
    text_mm=5.0,
    grid="lines",
    grid_strength="strong",
    crosshair=False,
    guides=False,
    connect=False,
    follow=False,
    hints=False,
    names="minus",
    wheel_reversed=True,
    wheel_speed=2.0,
    company="Schule",
    drawn_by="Emrah Kovačević",
    autosave_minutes=2,
)


@pytest.fixture(scope="module")
def app():
    from ohmplan.gui import clipboard

    app = QApplication.instance() or QApplication([])
    yield app
    clipboard.release()


@pytest.fixture
def new_window(app, tmp_path):
    windows = []

    def make():
        w = MainWindow(library_dir=tmp_path / "lib")
        w.ask_to_save = False
        w.show()
        app.processEvents()
        w.view.fit_page()
        windows.append(w)
        return w

    yield make
    for w in windows:
        w.close()


def draw(win):
    from ohmplan.gui.commands import AddItemsCommand

    wire = WireItem(QPointF(200, 200), QPointF(300, 200))
    win.scene.undo_stack.push(AddItemsCommand(win.scene, [wire], "Add"))


# --- the file ---
def test_options_are_kept(tmp_path):
    path = tmp_path / "new" / "options.json"
    assert read_options(path) == Options()
    write_options(path, OTHER)
    assert read_options(path) == OTHER


@pytest.mark.parametrize("text", ["", "{", "[]", "null", "\x00"])
def test_a_damaged_file_gives_the_usual_options(tmp_path, text):
    path = tmp_path / "options.json"
    path.write_text(text, encoding="utf-8")
    assert read_options(path) == Options()


def test_only_the_wrong_values_are_replaced(tmp_path):
    path = tmp_path / "options.json"
    data = {
        "line_width_mm": 99,
        "line_color": "red",
        "text_mm": [3.5],
        "grid": True,
        "crosshair": 0,
        "wheel_speed": True,
        "company": "two\nlines",
        "autosave_minutes": "5",
        "unknown": 1,
        "drawn_by": "Me",
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    assert read_options(path) == Options(drawn_by="Me")


# --- the window ---
def test_the_dialog_shows_and_returns_every_option(new_window):
    win = new_window()
    assert OptionsDialog(win, OTHER).value() == OTHER
    assert OptionsDialog(win, Options()).value() == Options()


def test_back_to_usual_is_for_one_tab(new_window):
    dialog = OptionsDialog(new_window(), OTHER)
    dialog.reset_buttons["Mouse"].click()
    assert dialog.value() == replace(OTHER, wheel_reversed=False, wheel_speed=1.0)
    for button in dialog.reset_buttons.values():
        button.click()
    assert dialog.value() == Options()


def test_the_options_hold_at_once_and_after_a_restart(new_window):
    win = new_window()
    draw(win)
    wire = next(i for i in win.scene.items() if isinstance(i, WireItem))
    win.set_options(OTHER)
    assert wire.style.width == 1.0 and wire.style.color == "#1a1a1a"  # what is drawn stays
    again = new_window()
    for w in (win, again):
        assert w.scene.pen_style.width == 2.0 and w.scene.pen_style.color == "#123456"
        assert w.scene.text_size == 20
        w.add_page()
        assert w.scene.text_size == 20 and w.scene.options == OTHER
    assert again.project.title_block.company == "Schule"
    assert again.project.title_block.drawn_by == "Emrah Kovačević"


def test_title_block_options_leave_a_started_project_alone(new_window):
    win = new_window()
    draw(win)
    win.set_options(OTHER)
    assert win.project.title_block.company == ""
    win.new_project()
    assert win.project.title_block.company == "Schule"
    assert not win.project.is_modified()


def test_an_untouched_new_project_gets_the_title_block_at_once(new_window):
    win = new_window()
    win.set_options(OTHER)
    assert win.project.title_block.company == "Schule"
    assert not win.project.is_modified()


# --- what they do ---
def test_the_options_have_a_button_in_the_top_bar(new_window, monkeypatch):
    win = new_window()
    opened = []
    monkeypatch.setattr(OptionsDialog, "exec", lambda self: opened.append(self) or 0)
    button = next(a for a in win.menuBar().actions() if a.text() == "&Options")
    assert button.shortcut().toString() == "Ctrl+,"
    place = win.menuBar().actionGeometry(button).center()
    QTest.mouseClick(win.menuBar(), Qt.LeftButton, pos=place)
    assert len(opened) == 1


def test_the_grid_is_hidden_until_it_is_turned_on(new_window):
    assert new_window().scene.options.grid == "none"


def test_the_grid_can_be_dots_lines_or_hidden(new_window):
    win = new_window()
    pictures = []
    for grid in ("dots", "lines", "none"):
        for strength in ("light", "normal", "strong"):
            win.set_options(Options(grid=grid, grid_strength=strength))
            pictures.append(win.view.grab().toImage())
    assert all(a != b for i, a in enumerate(pictures[:7]) for b in pictures[:i])
    assert pictures[6] == pictures[7] == pictures[8]  # hidden is hidden


def test_the_crosshair_can_be_switched_off(new_window):
    win = new_window()
    win.view.set_tool("pen")
    QTest.mouseMove(win.view.viewport(), QPoint(300, 300))
    assert win.view.crosshair() is not None
    win.set_options(Options(crosshair=False))
    assert win.view.crosshair() is None
    QTest.mouseMove(win.view.viewport(), QPoint(320, 310))
    assert win.view.crosshair() is None


def test_the_guides_can_be_switched_off(new_window):
    win = new_window()
    guides = win.scene.guides
    win.set_options(Options(guides=False))
    assert guides.fit([], QPointF(3, 3), QPointF(20, 0)) == QPointF(20, 0)
    guides.show([], QPointF(0, 0))
    assert guides._shown is None


def turn(win, delta):
    pos = QPointF(400, 300)
    vp = win.view.viewport()
    before = win.view.transform().m11()
    glob = QPointF(vp.mapToGlobal(pos.toPoint()))
    args = (QPoint(0, 0), QPoint(0, delta), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(vp, QWheelEvent(pos, glob, *args))
    return win.view.transform().m11() / before


def test_wheel_direction_and_speed(new_window):
    win = new_window()
    assert turn(win, 120) == pytest.approx(1.15)
    win.set_options(Options(wheel_speed=2.0))
    assert turn(win, 120) == pytest.approx(1.15**2)
    win.set_options(Options(wheel_reversed=True))
    assert turn(win, 120) == pytest.approx(1 / 1.15)


# --- autosave ---
def test_a_safety_copy_is_offered_only_after_a_crash(new_window, tmp_path):
    win = new_window()
    own = tmp_path / "Plan.cep"
    win.save_to(own)
    saved = own.read_bytes()
    assert not win.autosave.save_copy()  # nothing unsaved
    draw(win)
    assert win.autosave.save_copy()
    assert own.read_bytes() == saved and win.project.is_modified()  # the own file stays
    other = new_window()
    assert other.autosave.left_behind() == []  # the first program is still running

    win.autosave._lock.unlock()  # what the system does when a program crashes
    (copy,) = other.autosave.left_behind()
    assert copy.title == "Plan"
    assert other.recover(copy)
    assert other.project.path == own and other.project.is_modified()
    assert any(isinstance(i, WireItem) for i in other.scene.items())
    assert not copy.file.exists() and other.autosave._file.exists()
    other.save()
    assert len(read_project_file(own)[0][0][1]) == 1
    assert list(other.autosave.folder.iterdir()) == []


def test_closing_normally_leaves_no_copy(new_window):
    win = new_window()
    draw(win)
    assert win.autosave.save_copy()
    win.close()
    assert list(win.autosave.folder.iterdir()) == []


@pytest.mark.parametrize(
    "answer, kept", [("Open it", False), ("Delete it", False), ("Ask me later", True)]
)
def test_the_question_after_a_crash(new_window, monkeypatch, answer, kept):
    win = new_window()
    draw(win)
    win.autosave.save_copy()
    file = win.autosave._file
    win.autosave._lock.unlock()
    other = new_window()
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    monkeypatch.setattr(
        QMessageBox,
        "clickedButton",
        lambda self: next(b for b in self.buttons() if b.text() == answer),
    )
    other.offer_recovery()
    assert file.exists() == kept
    assert other.project.is_modified() == (answer == "Open it")
    if answer == "Open it":
        assert other.project.path is None and other.project.title == "Untitled"


def test_a_failing_safety_copy_is_reported(app, tmp_path):
    (tmp_path / "file").write_text("")
    project = Project()
    project.add_page()
    autosave = Autosave(project, tmp_path / "file" / "autosave")
    said = []
    autosave.failed.connect(said.append)
    assert not autosave.save_copy()
    assert len(said) == 1


def test_autosave_can_be_switched_off(new_window):
    win = new_window()
    assert win.autosave._timer.interval() == 5 * 60_000 and win.autosave._timer.isActive()
    win.set_options(Options(autosave_minutes=0))
    assert not win.autosave._timer.isActive()


def test_files_in_use_do_not_stop_the_program(new_window, monkeypatch):
    # Windows deletes no file that is open: the lock file goes only after it is unlocked
    win = new_window()
    draw(win)
    assert win.autosave.save_copy()
    unlink = Path.unlink

    def windows(path, missing_ok=False):
        if path.suffix == ".lock" and path.exists():
            raise PermissionError(32, "in use")
        unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", windows)
    win.autosave.clear()
    assert list(win.autosave.folder.iterdir()) == []
