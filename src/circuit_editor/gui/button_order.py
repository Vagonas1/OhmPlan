"""Dialog buttons in the Windows order: Yes / OK / Save on the left, No / Cancel on the right.

On Linux, Qt follows the desktop: GNOME-style desktops (also Xfce) put Yes on the right. People coming
from Windows expect it on the left, so every dialog of the program uses that order. Only
the order changes; the look stays the one of the current style.
"""

from PySide6.QtWidgets import QApplication, QDialogButtonBox, QProxyStyle, QStyle


class _YesFirstStyle(QProxyStyle):
    def styleHint(self, hint, option=None, widget=None, data=None):
        if hint == QStyle.SH_DialogButtonLayout:
            return QDialogButtonBox.WinLayout.value
        return super().styleHint(hint, option, widget, data)


def use_yes_first(app: QApplication | None = None):
    """Makes every dialog put Yes on the left (safe to call more than once)."""
    app = app or QApplication.instance()
    if app is None or isinstance(app.style(), _YesFirstStyle):
        return
    app.setStyle(_YesFirstStyle(app.style()))  # wraps the current style, keeps its look
