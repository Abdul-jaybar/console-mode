"""Startup moment: an emblem draws itself, the name fades in, then it all
lifts away. Plays with the startup chime."""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from .. import __version__
from . import theme as T
from .anim import clamp, ease_in_out_sine, ease_out_cubic, ease_out_expo, lerp

W, H = 760, 440
DURATION = 2.6


def paint_splash(p: QPainter, w: float, h: float, t: float, u: float = 1.0) -> None:
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    fade_in = ease_out_cubic(clamp(t / 0.35))
    fade_out = 1 - ease_in_out_sine(clamp((t - 2.05) / 0.5))
    a = fade_in * fade_out
    if a <= 0.001:
        return
    cx, cy = w / 2, h / 2 - 34 * u
    lift = (1 - fade_out) * -18 * u
    p.save()
    p.translate(0, lift)
    p.setOpacity(a)
    # soft glow behind the emblem
    glow = QRadialGradient(QPointF(cx, cy), 150 * u)
    glow.setColorAt(0, QColor(92, 140, 255, int(80 * ease_out_cubic(clamp((t - 0.2) / 0.8)))))
    glow.setColorAt(1, QColor(92, 140, 255, 0))
    p.setPen(Qt.NoPen); p.setBrush(glow)
    p.drawEllipse(QPointF(cx, cy), 150 * u, 150 * u)
    # emblem: a rounded square that draws itself, with a light that runs around it
    s = 74 * u
    draw = ease_in_out_sine(clamp((t - 0.15) / 0.9))
    rect = QRectF(cx - s / 2, cy - s / 2, s, s)
    pen = QPen(T.TEXT, 3.2 * u, Qt.SolidLine, Qt.RoundCap)
    path = QPainterPath(); path.addRoundedRect(rect, 22 * u, 22 * u)
    pen.setDashPattern([max(0.01, draw * path.length() / (3.2 * u)), 1e6])
    p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawPath(path)
    # inner dot pops in
    pop = ease_out_expo(clamp((t - 0.85) / 0.4))
    if pop > 0:
        p.setPen(Qt.NoPen); p.setBrush(T.TEXT)
        p.drawEllipse(QPointF(cx, cy), 9 * u * pop, 9 * u * pop)
    # a spark rides the tip of the line as it draws
    if 0.15 < t < 1.25:
        pt = path.pointAtPercent(clamp(draw, 0.0, 1.0))
        ox, oy = pt.x(), pt.y()
        og = QRadialGradient(QPointF(ox, oy), 12 * u)
        og.setColorAt(0, QColor(255, 255, 255, 200)); og.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(og); p.drawEllipse(QPointF(ox, oy), 12 * u, 12 * u)
    # name, with letters settling in
    tt = ease_out_expo(clamp((t - 0.7) / 0.8))
    p.setOpacity(a * tt)
    p.setPen(T.TEXT)
    p.setFont(T.font(30 * u, 300, lerp(14, 4, tt) * u))
    p.drawText(QRectF(0, cy + 70 * u, w, 44 * u), Qt.AlignCenter, "CONSOLE MODE")
    p.setOpacity(a * ease_out_cubic(clamp((t - 1.1) / 0.6)))
    p.setPen(T.TEXT_DIM)
    p.setFont(T.font(14 * u, 500, 0.5 * u))
    p.drawText(QRectF(0, cy + 116 * u, w, 24 * u), Qt.AlignCenter, f"Press Options for the menu  ·  hold it for home  ·  version {__version__}")
    p.restore()


class SplashWindow(QWidget):
    def __init__(self, on_window=None):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._on_window = on_window
        self.t0 = 0.0
        self.u = 1.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)

    def play(self, screen):
        geo = screen.geometry()
        self.u = max(0.8, min(1.6, geo.height() / 1080.0))
        w, h = int(W * self.u), int(H * self.u)
        self.setGeometry(int(geo.center().x() - w / 2), int(geo.center().y() - h / 2), w, h)
        self.t0 = time.perf_counter()
        self.show()
        if self._on_window:
            self._on_window(int(self.winId()))
        self.timer.start(7)

    def _tick(self):
        if time.perf_counter() - self.t0 > DURATION + 0.1:
            self.timer.stop()
            self.hide()
            return
        self.update()

    def paintEvent(self, e):  # noqa: N802
        p = QPainter(self)
        # a dark soft backing so it reads on any wallpaper
        t = time.perf_counter() - self.t0
        a = clamp(t / 0.3) * (1 - clamp((t - 2.05) / 0.5))
        # an oval of soft shade that fades to nothing before the window's edges
        p.save()
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(self.width() / self.height(), 1.0)
        bg = QRadialGradient(QPointF(0, 0), self.height() / 2)
        bg.setColorAt(0, QColor(6, 8, 12, int(190 * a))); bg.setColorAt(0.6, QColor(6, 8, 12, int(120 * a)))
        bg.setColorAt(1, QColor(6, 8, 12, 0))
        p.fillRect(QRectF(-self.height() / 2, -self.height() / 2, self.height(), self.height()), bg)
        p.restore()
        paint_splash(p, self.width(), self.height(), t, self.u)
        p.end()


def render_frame(t: float, u: float = 1.0) -> QImage:
    img = QImage(int(W * u), int(H * u), QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(30, 40, 60))
    p = QPainter(img)
    paint_splash(p, img.width(), img.height(), t, u)
    p.end()
    return img
