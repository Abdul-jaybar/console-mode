"""Draws the Console Mode app icon and saves assets/app.ico (16 to 256 px) and app.png."""
import os
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size)
    r = QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92)
    g = QLinearGradient(0, 0, s, s)
    g.setColorAt(0, QColor(28, 34, 52)); g.setColorAt(1, QColor(8, 10, 16))
    p.setPen(Qt.NoPen); p.setBrush(g)
    p.drawRoundedRect(r, s * 0.22, s * 0.22)
    glow = QRadialGradient(QPointF(s / 2, s / 2), s * 0.45)
    glow.setColorAt(0, QColor(92, 140, 255, 120)); glow.setColorAt(1, QColor(92, 140, 255, 0))
    p.setBrush(glow); p.drawRoundedRect(r, s * 0.22, s * 0.22)
    # emblem: rounded square outline with a dot, like the startup animation
    e = QRectF(s * 0.3, s * 0.3, s * 0.4, s * 0.4)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(244, 246, 250), max(1.2, s * 0.05)))
    p.drawRoundedRect(e, s * 0.11, s * 0.11)
    p.setPen(Qt.NoPen); p.setBrush(QColor(244, 246, 250))
    p.drawEllipse(QPointF(s / 2, s / 2), s * 0.06, s * 0.06)
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba); buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def main(out_dir):
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # noqa: F841
    sizes = [16, 24, 32, 48, 64, 128, 256]
    blobs = [png_bytes(draw(n)) for n in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, data = b"", b""
    for n, b in zip(sizes, blobs):
        entries += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(b), offset + len(data))
        data += b
    with open(os.path.join(out_dir, "app.ico"), "wb") as f:
        f.write(header + entries + data)
    draw(512).save(os.path.join(out_dir, "app.png"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets"))
