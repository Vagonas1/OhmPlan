import sys

from PySide6.QtWidgets import QApplication

from circuit_editor.gui.main_window import MainWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("circuit-editor")  # decides the folder of the user's symbol libraries
    window = MainWindow()
    window.showMaximized()  # always opens filling the screen
    sys.exit(app.exec())
