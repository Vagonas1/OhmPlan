"""Printing pages: each page is printed on its own sheet, A4 landscape, without the grid."""

from PySide6.QtCore import QMarginsF, Qt
from PySide6.QtGui import QPageLayout, QPageSize, QPainter

from circuit_editor.gui.constants import PAGE

OVERLAY_Z = 1000  # previews, the symbol ghost and selection handles are at or above this


def setup_printer(printer):
    printer.setPageLayout(
        QPageLayout(
            QPageSize(QPageSize.A4),
            QPageLayout.Landscape,
            QMarginsF(5, 5, 5, 5),
            QPageLayout.Millimeter,
        )
    )


def render_page(painter: QPainter, scene, target):
    """Draws one page into `target` (painter coordinates), as it looks on paper:
    no grid, no selection, no previews."""
    selected = scene.selectedItems()
    hidden = [i for i in scene.items() if i.zValue() >= OVERLAY_Z and i.isVisible()]
    scene.clearSelection()
    for item in hidden:
        item.setVisible(False)
    scene.printing = True
    try:
        scene.render(painter, target, PAGE, Qt.KeepAspectRatio)
    finally:
        scene.printing = False
        for item in hidden:
            item.setVisible(True)
        for item in selected:
            item.setSelected(True)


def print_pages(printer, scenes) -> bool:
    """Prints the pages, one per sheet. Returns False if printing could not start."""
    painter = QPainter()
    if not painter.begin(printer):
        return False
    try:
        painter.setRenderHint(QPainter.Antialiasing)
        for n, scene in enumerate(scenes):
            if n:
                printer.newPage()
            target = printer.pageLayout().paintRectPixels(printer.resolution())
            target.moveTo(0, 0)
            render_page(painter, scene, target.toRectF())
    finally:
        painter.end()
    return True
