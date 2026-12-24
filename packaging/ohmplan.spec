# PyInstaller: makes a folder with OhmPlan, Python and Qt in it (on macOS an OhmPlan.app).
# uv run --group package pyinstaller packaging/ohmplan.spec
import re
import sys
from pathlib import Path

root = Path(SPECPATH).parent
version = re.search(
    r'__version__ = "(.+)"', (root / "src/ohmplan/__init__.py").read_text(encoding="utf-8")
).group(1)

a = Analysis(
    [str(root / "packaging/start.py")],
    pathex=[str(root / "src")],
    datas=[
        (str(root / "src/ohmplan/resources/libraries"), "ohmplan/resources/libraries"),
        (str(root / "src/ohmplan/resources/languages"), "ohmplan/resources/languages"),
        (str(root / "src/ohmplan/resources/examples"), "ohmplan/resources/examples"),
        (str(root / "src/ohmplan/resources/icon.png"), "ohmplan/resources"),
        (str(root / "LICENSE"), "."),
        (str(root / "packaging/THIRD-PARTY.txt"), "."),
    ],
    # Parts of Qt that OhmPlan does not use
    excludes=["tkinter", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick"],
)
unused = ("Qt6Qml", "Qt6Quick", "Qt6Pdf", "Qt6VirtualKeyboard", "opengl32sw")
if sys.platform == "linux":
    # The GTK look needs the GTK of the computer it was built on: Qt's own dialogs instead
    unused += ("libqgtk3", "libgtk-3", "libgdk", "libatk", "libatspi", "libpango", "libcairo")
    unused += ("libQt6Network", "libgnutls", "libepoxy")
a.binaries = [b for b in a.binaries if not any(u in Path(b[0]).name for u in unused)]
qt_texts = ("qtbase_de.qm",)  # Qt's own words (Save, Cancel…) in OhmPlan's languages
a.datas = [
    d for d in a.datas if "translations" not in Path(d[0]).parts or Path(d[0]).name in qt_texts
]

icon = {"win32": "ohmplan.ico", "darwin": "ohmplan.icns"}.get(sys.platform)
icon = icon and str(root / "packaging/icon" / icon)

exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="OhmPlan" if sys.platform != "linux" else "ohmplan",
    icon=icon,
    console=False,  # no black window behind the program on Windows
)
folder = COLLECT(exe, a.binaries, a.datas, name="OhmPlan")

if sys.platform == "darwin":
    BUNDLE(
        folder,
        name="OhmPlan.app",
        icon=icon,
        bundle_identifier="io.github.vagonas1.ohmplan",
        version=version,
        info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "13.0"},
    )
