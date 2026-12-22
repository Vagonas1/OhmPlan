"""Makes the icon files from the two drawings here, after one of them was changed:
uv run python packaging/icon/make.py

ohmplan.svg is the icon; ohmplan-small.svg a simpler one for up to 32 pixels."""

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).resolve().parent
PROGRAM = HERE.parent.parent / "src/ohmplan/resources/icon.png"


def png(size: int) -> bytes:
    name = "ohmplan-small.svg" if size <= 32 else "ohmplan.svg"
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(str(HERE / name)).render(painter)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def ico(sizes) -> bytes:
    """Windows: a list of the pictures, then the pictures."""
    head, body = struct.pack("<HHH", 0, 1, len(sizes)), b""
    for size in sizes:
        data = png(size)
        at = 6 + 16 * len(sizes) + len(body)
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at)
        body += data
    return head + body


def icns() -> bytes:
    """macOS: every picture with the name of its size in front."""
    names = {"icp4": 16, "icp5": 32, "ic07": 128, "ic08": 256, "ic09": 512, "ic10": 1024}
    names |= {"ic11": 32, "ic12": 64, "ic13": 256, "ic14": 512}
    body = b""
    for name, size in names.items():
        data = png(size)
        body += name.encode() + struct.pack(">I", len(data) + 8) + data
    return b"icns" + struct.pack(">I", len(body) + 8) + body


if __name__ == "__main__":
    app = QGuiApplication(["make", "-platform", "offscreen"])
    PROGRAM.write_bytes(png(256))
    (HERE / "ohmplan.ico").write_bytes(ico((16, 20, 24, 32, 40, 48, 64, 128, 256)))
    (HERE / "ohmplan.icns").write_bytes(icns())
