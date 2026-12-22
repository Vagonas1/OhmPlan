import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QStandardPaths, QTimer, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ohmplan import __version__, language
from ohmplan.io.options import read_options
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


def system_language() -> str:
    """The first of the system's languages that OhmPlan has, else English."""
    for name in QLocale.system().uiLanguages():
        code = name.replace("_", "-").split("-")[0].lower()
        if code in language.LANGUAGES:
            return code
    return "en"


def choose_language(app: QApplication) -> None:
    """The language of the options, for OhmPlan's own texts and Qt's (Save, Cancel…)."""
    data = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    wanted = read_options(data / "options.json").language
    language.set_language(system_language() if wanted == "auto" else wanted)
    translator = QTranslator(app)
    folder = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
    if translator.load(f"qtbase_{language.current}", folder):
        app.installTranslator(translator)


def check(window) -> bool:
    symbols = SymbolLibrary(BUILTIN_DIR).load("Elektrotechnik")
    return window.isVisible() and len(symbols) > 100 and not window.grab().isNull()


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("OhmPlan")  # decides the folder of the user's symbol libraries
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("ohmplan")  # Linux: the window belongs to the menu entry
    app.setWindowIcon(QIcon(str(ICON)))
    move_old_data()
    choose_language(app)
    # Only now: the texts in these files are translated while they are loaded
    from ohmplan.gui import clipboard
    from ohmplan.gui.main_window import MainWindow

    app.aboutToQuit.connect(clipboard.release)  # no crash on exit after copying
    window = MainWindow()
    window.showMaximized()  # always opens filling the screen
    if "--check" in sys.argv:  # used after packaging: does it start, with its symbols?
        QTimer.singleShot(1000, lambda: app.exit(0 if check(window) else 1))
    else:
        QTimer.singleShot(300, window.offer_recovery)
    sys.exit(app.exec())
