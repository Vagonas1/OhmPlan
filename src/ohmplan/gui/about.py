"""Help → About: which version of the program this is."""

import platform
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, qVersion
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

import ohmplan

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
        self.setWindowTitle("About OhmPlan")
        state = commit()
        text = (
            "<h2>OhmPlan</h2>"
            f"<p><b>Version {ohmplan.__version__}</b>"
            + (f"<br>Last change: {state}" if state else "")
            + "</p><p>A simple, open-source editor for electrical schematics.</p>"
            f"<p>Made by <b>{AUTHOR}</b></p>"
            f'<p><a href="{HOMEPAGE}">{HOMEPAGE.removeprefix("https://")}</a><br>'
            "Free software under the MIT License</p>"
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
        layout.addWidget(self.label)
        layout.addWidget(buttons)
