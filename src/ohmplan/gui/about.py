"""Help → About: which version of the program this is."""

import platform
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, qVersion
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QVBoxLayout

import ohmplan
from ohmplan.io.symbol_library import BUILTIN_DIR
from ohmplan.language import tr

AUTHOR = "Emrah Kovačević"
HOMEPAGE = "https://github.com/Vagonas1/OhmPlan"


def commit(folder: Path | None = None) -> str:
    """The newest change in the program's folder, e.g. "d697228, 2026-12-22", when it was
    fetched with git: between two versions it tells whether two computers have the same
    state. "" without git."""
    folder = folder or Path(ohmplan.__file__).parents[2]
    if not (folder / ".git").exists():
        return ""
    try:
        done = subprocess.run(
            ["git", "log", "-1", "--format=%h, %cs"],
            check=False,
            cwd=folder,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("About OhmPlan"))
        state = commit()
        text = (
            "<h2>OhmPlan</h2>"
            f"<p><b>Version {ohmplan.__version__}</b>"
            + ("<br>" + tr("Last change: {state}", state=state) if state else "")
            + "</p><p>"
            + tr("A simple, open-source editor for electrical schematics.")
            + "</p>"
            f"<p>{tr('Made by')} <b>{AUTHOR}</b></p>"
            f'<p><a href="{HOMEPAGE}">{HOMEPAGE.removeprefix("https://")}</a><br>'
            + tr("Free software under the MIT License")
            + "</p>"
            f"<p><small>Python {platform.python_version()}, Qt {qVersion()}</small></p>"
        )
        self.label = QLabel(text)
        self.label.setTextFormat(Qt.RichText)
        self.label.setTextInteractionFlags(Qt.TextBrowserInteraction)  # select and copy, links
        self.label.setOpenExternalLinks(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 12, 24, 16)
        row = QHBoxLayout()
        row.setSpacing(20)
        picture = QLabel()
        icon = QPixmap(str(BUILTIN_DIR.parent / "icon.png"))
        ratio = self.devicePixelRatioF()
        icon = icon.scaledToWidth(round(96 * ratio), Qt.SmoothTransformation)
        icon.setDevicePixelRatio(ratio)
        picture.setPixmap(icon)
        row.addWidget(picture, alignment=Qt.AlignTop)
        row.addWidget(self.label)
        layout.addLayout(row)
        layout.addWidget(buttons)
