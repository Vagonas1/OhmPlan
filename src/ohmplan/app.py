import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from ohmplan import __version__
from ohmplan.gui import clipboard
from ohmplan.gui.main_window import MainWindow

OLD_NAME = "circuit-editor"  # the program's name before it was called OhmPlan


def move_old_data() -> None:
    """The program was called "circuit-editor" before: its data folder (the symbol
    libraries) is moved once to the new name, so nothing is lost."""
    new = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    old = new.parent / OLD_NAME
    if old.is_dir() and not new.exists():
        shutil.move(old, new)


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("OhmPlan")  # decides the folder of the user's symbol libraries
    app.setApplicationVersion(__version__)
    move_old_data()
    app.aboutToQuit.connect(clipboard.release)  # no crash on exit after copying
    window = MainWindow()
    window.showMaximized()  # always opens filling the screen
    sys.exit(app.exec())
