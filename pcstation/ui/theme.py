"""Colours, fonts and the small line icons used across the UI.
One original look: near-black glass, white type, one accent."""
from __future__ import annotations

import hashlib
import math
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

BG = QColor(6, 8, 12)
PANEL = QColor(16, 19, 27, 236)
KEY = QColor(255, 255, 255, 16)
KEY_EDGE = QColor(255, 255, 255, 18)
TEXT = QColor(244, 246, 250)
TEXT_DIM = QColor(244, 246, 250, 150)
TEXT_FAINT = QColor(244, 246, 250, 90)
ACCENT = QColor(92, 140, 255)

FAMILY = "Segoe UI Variable Display" if sys.platform == "win32" else "Inter"
FALLBACKS = ["Segoe UI Variable Display", "Segoe UI", "Inter", "Helvetica Neue", "Arial"]


def font(px: float, weight: int = 400, spacing: float = 0.0) -> QFont:
    f = QFont()
    f.setFamilies(FALLBACKS)
    f.setPixelSize(max(1, int(round(px))))
    f.setWeight(QFont.Weight(weight))
    f.setHintingPreference(QFont.PreferNoHinting)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


def name_color(name: str) -> QColor:
    """A calm, stable colour for a name (used for tiles with no picture)."""
    h = int(hashlib.md5(name.encode()).hexdigest()[:6], 16)
    c = QColor()
    c.setHsvF((h % 360) / 360.0, 0.45, 0.42)
    return c


def with_alpha(c: QColor, a: float) -> QColor:
    out = QColor(c)
    out.setAlphaF(max(0.0, min(1.0, c.alphaF() * a)))
    return out


# ---------------------------------------------------------- button glyphs
# Plain geometric shapes for the face buttons (cross, circle, square, triangle).

def draw_face_glyph(p: QPainter, kind: str, center: QPointF, r: float, color: QColor) -> None:
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(with_alpha(color, 0.55), max(1.0, r * 0.11)))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(center, r, r)
    pen = QPen(color, max(1.2, r * 0.16), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    s = r * 0.42
    cx, cy = center.x(), center.y()
    if kind == "cross":
        p.drawLine(QPointF(cx - s, cy - s), QPointF(cx + s, cy + s))
        p.drawLine(QPointF(cx - s, cy + s), QPointF(cx + s, cy - s))
    elif kind == "circle":
        p.drawEllipse(center, s * 1.05, s * 1.05)
    elif kind == "square":
        p.drawRect(QRectF(cx - s * 0.9, cy - s * 0.9, s * 1.8, s * 1.8))
    elif kind == "triangle":
        path = QPainterPath(QPointF(cx, cy - s * 1.05))
        path.lineTo(cx + s * 1.05, cy + s * 0.75)
        path.lineTo(cx - s * 1.05, cy + s * 0.75)
        path.closeSubpath()
        p.drawPath(path)
    else:  # text label like L1 / R1
        p.setFont(font(r * 0.8, 600))
        p.drawText(QRectF(cx - r, cy - r, 2 * r, 2 * r), Qt.AlignCenter, kind)
    p.restore()


def draw_hint(p: QPainter, x: float, y: float, kind: str, label: str, color: QColor = TEXT_DIM,
              size: float = 13) -> float:
    """Draws '(glyph) Label' and returns the width used."""
    r = size * 0.78
    draw_face_glyph(p, kind, QPointF(x + r, y), r, color)
    p.setPen(color)
    p.setFont(font(size, 500))
    fm = p.fontMetrics()
    tx = x + 2 * r + size * 0.5
    p.drawText(QPointF(tx, y + fm.ascent() / 2 - fm.descent() / 2), label)
    return (tx - x) + fm.horizontalAdvance(label)


# -------------------------------------------------------------- line icons

def draw_icon(p: QPainter, name: str, rect: QRectF, color: QColor = TEXT, width: float | None = None) -> None:
    """Minimal outline icons for built-in actions (drawn, not image files)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    w = width or max(1.5, rect.width() * 0.055)
    p.setPen(QPen(color, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    c = rect.center()
    s = rect.width() / 2
    x0, y0 = c.x() - s, c.y() - s

    def R(ax, ay, bw, bh, rad=0.0):
        r = QRectF(x0 + ax * 2 * s, y0 + ay * 2 * s, bw * 2 * s, bh * 2 * s)
        p.drawRoundedRect(r, rad * s, rad * s) if rad else p.drawRect(r)

    def L(ax, ay, bx, by):
        p.drawLine(QPointF(x0 + ax * 2 * s, y0 + ay * 2 * s), QPointF(x0 + bx * 2 * s, y0 + by * 2 * s))

    if name == "desktop":
        R(0.14, 0.2, 0.72, 0.48, 0.08); L(0.4, 0.82, 0.6, 0.82); L(0.5, 0.68, 0.5, 0.82)
    elif name == "keyboard":
        R(0.1, 0.28, 0.8, 0.46, 0.1)
        for i in range(4):
            L(0.24 + i * 0.17, 0.42, 0.25 + i * 0.17, 0.42)
        L(0.3, 0.6, 0.7, 0.6)
    elif name == "windows":
        for ax, ay in ((0.18, 0.18), (0.54, 0.18), (0.18, 0.54), (0.54, 0.54)):
            R(ax, ay, 0.28, 0.28, 0.06)
    elif name == "pause":
        L(0.4, 0.28, 0.4, 0.72); L(0.6, 0.28, 0.6, 0.72)
    elif name == "play":
        path = QPainterPath(QPointF(x0 + 0.38 * 2 * s, y0 + 0.28 * 2 * s))
        path.lineTo(x0 + 0.72 * 2 * s, c.y()); path.lineTo(x0 + 0.38 * 2 * s, y0 + 0.72 * 2 * s)
        path.closeSubpath(); p.drawPath(path)
    elif name == "remote":
        R(0.34, 0.12, 0.32, 0.76, 0.16); p.drawEllipse(QPointF(c.x(), y0 + 0.36 * 2 * s), s * 0.1, s * 0.1)
        L(0.45, 0.6, 0.55, 0.6); L(0.45, 0.7, 0.55, 0.7)
    elif name == "settings":
        p.drawEllipse(c, s * 0.15, s * 0.15)
        p.drawEllipse(c, s * 0.36, s * 0.36)
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(c.x() + math.cos(a) * s * 0.36, c.y() + math.sin(a) * s * 0.36),
                       QPointF(c.x() + math.cos(a) * s * 0.5, c.y() + math.sin(a) * s * 0.5))
    elif name == "moon":
        path = QPainterPath()
        path.addEllipse(c, s * 0.44, s * 0.44)
        cut = QPainterPath()
        cut.addEllipse(QPointF(c.x() + s * 0.26, c.y() - s * 0.2), s * 0.38, s * 0.38)
        p.drawPath(path.subtracted(cut))
    elif name == "power":
        p.drawArc(QRectF(c.x() - s * 0.42, c.y() - s * 0.36, s * 0.84, s * 0.84), 120 * 16, 300 * 16)
        L(0.5, 0.2, 0.5, 0.48)
    elif name == "close":
        R(0.16, 0.2, 0.68, 0.6, 0.08); L(0.4, 0.42, 0.6, 0.6); L(0.6, 0.42, 0.4, 0.6)
    elif name == "lock":
        R(0.26, 0.46, 0.48, 0.36, 0.08)
        p.drawArc(QRectF(c.x() - s * 0.3, y0 + 0.2 * 2 * s, s * 0.6, s * 0.62), 0, 180 * 16)
    elif name == "gamepad":
        path = QPainterPath()
        path.addRoundedRect(QRectF(x0 + 0.08 * 2 * s, y0 + 0.3 * 2 * s, 0.84 * 2 * s, 0.44 * 2 * s), 0.2 * s, 0.2 * s)
        p.drawPath(path)
        L(0.27, 0.52, 0.39, 0.52); L(0.33, 0.46, 0.33, 0.58)
        p.drawEllipse(QPointF(x0 + 0.66 * 2 * s, y0 + 0.47 * 2 * s), s * 0.035, s * 0.035)
        p.drawEllipse(QPointF(x0 + 0.74 * 2 * s, y0 + 0.56 * 2 * s), s * 0.035, s * 0.035)
    elif name == "grid":
        for ax in (0.2, 0.42, 0.64):
            for ay in (0.2, 0.42, 0.64):
                R(ax, ay, 0.16, 0.16, 0.05)
    elif name == "sliders":
        for i, (yy, kx) in enumerate(((0.3, 0.36), (0.5, 0.62), (0.7, 0.44))):
            L(0.16, yy, 0.84, yy)
            p.save(); p.setBrush(color)
            p.drawEllipse(QPointF(x0 + kx * 2 * s, y0 + yy * 2 * s), s * 0.09, s * 0.09)
            p.restore()
    elif name == "palette":   # a painter's palette with three dots
        path = QPainterPath()
        path.moveTo(c.x() + s * 0.15, c.y() + s * 0.78)
        path.cubicTo(QPointF(c.x() - s * 0.95, c.y() + s * 0.7), QPointF(c.x() - s * 0.95, c.y() - s * 0.8),
                     QPointF(c.x() + s * 0.1, c.y() - s * 0.78))
        path.cubicTo(QPointF(c.x() + s * 0.95, c.y() - s * 0.75), QPointF(c.x() + s * 0.95, c.y() + s * 0.1),
                     QPointF(c.x() + s * 0.45, c.y() + s * 0.15))
        path.cubicTo(QPointF(c.x() + s * 0.1, c.y() + s * 0.2), QPointF(c.x() + s * 0.05, c.y() + s * 0.45),
                     QPointF(c.x() + s * 0.15, c.y() + s * 0.78))
        p.drawPath(path)
        p.save(); p.setBrush(color); p.setPen(Qt.NoPen)
        for dx, dy in ((-0.38, 0.05), (-0.22, -0.38), (0.22, -0.4)):
            p.drawEllipse(QPointF(c.x() + dx * s, c.y() + dy * s), s * 0.11, s * 0.11)
        p.restore()
    elif name == "exit":
        R(0.16, 0.18, 0.46, 0.64, 0.06)
        L(0.42, 0.5, 0.86, 0.5); L(0.72, 0.36, 0.86, 0.5); L(0.72, 0.64, 0.86, 0.5)
    elif name == "mute":
        path = QPainterPath(QPointF(x0 + 0.14 * 2 * s, y0 + 0.4 * 2 * s))
        for px_, py_ in ((0.28, 0.4), (0.46, 0.24), (0.46, 0.76), (0.28, 0.6), (0.14, 0.6)):
            path.lineTo(x0 + px_ * 2 * s, y0 + py_ * 2 * s)
        path.closeSubpath(); p.drawPath(path)
        L(0.6, 0.4, 0.8, 0.6); L(0.8, 0.4, 0.6, 0.6)
    elif name == "volume":
        path = QPainterPath(QPointF(x0 + 0.18 * 2 * s, y0 + 0.4 * 2 * s))
        for px_, py_ in ((0.32, 0.4), (0.5, 0.24), (0.5, 0.76), (0.32, 0.6), (0.18, 0.6)):
            path.lineTo(x0 + px_ * 2 * s, y0 + py_ * 2 * s)
        path.closeSubpath(); p.drawPath(path)
        p.drawArc(QRectF(c.x() - s * 0.1, c.y() - s * 0.3, s * 0.6, s * 0.6), -50 * 16, 100 * 16)
    elif name == "home":
        path = QPainterPath(QPointF(x0 + 0.18 * 2 * s, y0 + 0.48 * 2 * s))
        path.lineTo(c.x(), y0 + 0.2 * 2 * s); path.lineTo(x0 + 0.82 * 2 * s, y0 + 0.48 * 2 * s)
        p.drawPath(path)
        R(0.28, 0.44, 0.44, 0.38, 0.04)
    elif name == "restart":
        p.drawArc(QRectF(c.x() - s * 0.42, c.y() - s * 0.42, s * 0.84, s * 0.84), 60 * 16, 290 * 16)
        L(0.6, 0.12, 0.72, 0.3); L(0.72, 0.3, 0.52, 0.34)
    else:
        p.drawEllipse(c, s * 0.3, s * 0.3)
    p.restore()


def draw_battery(p: QPainter, x: float, y: float, level: str, color: QColor = TEXT_DIM) -> None:
    frac = {"empty": 0.05, "low": 0.25, "medium": 0.6, "full": 1.0, "max": 1.0, "wired": 1.0}.get(level)
    if frac is None:
        return
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(color, 1.4))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(x, y, 24, 12), 3, 3)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(x + 25.5, y + 3.5, 2, 5), 1, 1)
    fill = QColor(255, 120, 110) if frac < 0.3 else color
    p.setBrush(fill)
    p.drawRoundedRect(QRectF(x + 2.2, y + 2.2, 19.6 * frac, 7.6), 1.6, 1.6)
    p.restore()
