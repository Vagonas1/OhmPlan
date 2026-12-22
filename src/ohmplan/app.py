import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ohmplan import __version__
from ohmplan.gui import clipboard
from ohmplan.gui.main_window import MainWindow
from ohmplan.io.symbol_library import BUILTIN_DIR, SymbolLibrary

ICON = BUILTIN_DIR.parent / "icon.png"
OLD_NAME = "circuit-editor"  # the program's name before it was called OhmPlan


def move_old_data() -> None:
    """The program was called "circuit-editor" before: its data folder (the symbol
    libraries) is moved once to the new name, so nothing is lost."""
    new = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    old = new.parent / OLD_NAME
    if old.is_dir() and not new.exists():
        shutil.move(old, new)


def check(window: MainWindow) -> bool:
    symbols = SymbolLibrary(BUILTIN_DIR).load("Elektrotechnik")
    return window.isVisible() and len(symbols) > 100 and not window.grab().isNull()


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("OhmPlan")  # decides the folder of the user's symbol libraries
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("ohmplan")  # Linux: the window belongs to the menu entry
    app.setWindowIcon(QIcon(str(ICON)))
    move_old_data()
    app.aboutToQuit.connect(clipboard.release)  # no crash on exit after copying
    window = MainWindow()
    window.showMaximized()  # always opens filling the screen
    if "--check" in sys.argv:  # used after packaging: does it start, with its symbols?
        QTimer.singleShot(1000, lambda: app.exit(0 if check(window) else 1))
    sys.exit(app.exec())
