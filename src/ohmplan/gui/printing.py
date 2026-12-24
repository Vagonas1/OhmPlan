"""Printing pages: each page is printed on its own sheet, A4 landscape, without the grid.

Pages can also be saved as a PDF (every page, sharp at any size) or as a picture (one page).
"""

import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter, QPdfWriter

from ohmplan.gui.constants import MM, PAGE

PICTURE_DPI = 300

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


def save_pdf(path, scenes, title: str = ""):
    """Saves the pages as one PDF, in A4 landscape like the paper on the screen. Raises OSError
    if it cannot be written; a file that was there then stays as it was."""

    def write(tmp):
        writer = QPdfWriter(str(tmp))
        writer.setResolution(1200)
        writer.setTitle(title)
        writer.setCreator("OhmPlan")
        writer.setPageLayout(
            QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(0, 0, 0, 0))
        )
        painter = QPainter()
        if not painter.begin(writer):
            return False
        painter.setRenderHint(QPainter.Antialiasing)
        for n, scene in enumerate(scenes):
            if n:
                writer.newPage()
            render_page(painter, scene, QRectF(0, 0, writer.width(), writer.height()))
        return painter.end()

    _write_file(path, write)


def picture(scene, dpi: int = PICTURE_DPI) -> QImage:
    """One page as a picture on white paper."""
    k = dpi / 25.4 / MM  # pixels for one scene unit
    image = QImage(round(PAGE.width() * k), round(PAGE.height() * k), QImage.Format.Format_RGB32)
    image.setDotsPerMeterX(round(dpi / 0.0254))
    image.setDotsPerMeterY(round(dpi / 0.0254))
    image.fill(Qt.white)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    render_page(painter, scene, QRectF(image.rect()))
    painter.end()
    return image


def save_picture(path, scene, dpi: int = PICTURE_DPI):
    """Saves one page as a picture; the ending of `path` (.png, .jpg) says which kind. Raises
    OSError like `save_pdf`."""
    _write_file(path, lambda tmp: picture(scene, dpi).save(str(tmp), quality=92))


def _write_file(path, write):
    """`write(file)` makes the file under another name first, so a mistake never leaves half a
    file behind."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=path.suffix)
    os.close(fd)
    try:
        if not write(tmp) or not os.path.getsize(tmp):
            raise OSError(path.name)
        if os.name == "posix":  # as any new file, not only for this user
            mask = os.umask(0)
            os.umask(mask)
            os.chmod(tmp, 0o666 & ~mask)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
