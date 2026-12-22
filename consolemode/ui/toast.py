"""Small notices at the top of the screen, and the hold-to-confirm ring."""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from . import theme as T
from .anim import Spring, clamp

W, H = 520, 120


class ToastView:
    def __init__(self):
        self.text = ""
        self.sub = ""
        self.show = Spring(0, 300, 0.85)
        self.width = Spring(200, 340, 0.9)
        self.hold = None        # 0..1 while holding a button to confirm
        self.ring = Spring(0, 500, 1.0)
        self.until = 0.0
        self.time = 0.0
        self.u = 1.0

    def step(self, dt):
        self.time += dt
        for s in (self.show, self.width, self.ring):
            s.step(min(dt, 1 / 30))
        if self.hold is None and self.until and self.time > self.until:
            self.show.set(0)
            self.until = 0.0

    def paint(self, p: QPainter, w: float):
        u = self.u
        sv = clamp(self.show.value)
        if sv < 0.005:
            return
        p.setRenderHint(QPainter.Antialiasing)
        p.save()
        p.setOpacity(sv)
        p.translate(0, (1 - sv) * -18 * u)
        hgt = 52 * u
        pw = self.width.value
        r = QRectF((w - pw) / 2, 24 * u, pw, hgt)
        p.setPen(Qt.NoPen)
        for k in range(4):
            g = (k + 1) * 5 * u
            p.setBrush(QColor(0, 0, 0, 26 - k * 6))
            p.drawRoundedRect(r.adjusted(-g / 2, -g / 4, g / 2, g), hgt / 2 + g / 2, hgt / 2 + g / 2)
        p.setBrush(QColor(18, 21, 29, 240))
        p.drawRoundedRect(r, hgt / 2, hgt / 2)
        p.setPen(QPen(QColor(255, 255, 255, 24), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), hgt / 2, hgt / 2)
        x = r.left() + 24 * u
        if self.hold is not None:
            c = QPointF(r.left() + hgt / 2 + 4 * u, r.center().y())
            rad = 13 * u
            p.setPen(QPen(QColor(255, 255, 255, 40), 3 * u))
            p.drawEllipse(c, rad, rad)
            p.setPen(QPen(T.TEXT, 3 * u, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(c.x() - rad, c.y() - rad, 2 * rad, 2 * rad), 90 * 16, int(-360 * 16 * self.ring.value))
            x = c.x() + rad + 14 * u
        p.setPen(T.TEXT)
        p.setFont(T.font(16 * u, 600))
        p.drawText(QRectF(x, r.top(), r.right() - x - 20 * u, hgt), Qt.AlignVCenter | Qt.AlignLeft, self.text)
        p.restore()

    def measure(self, text: str, hold: bool) -> float:
        img = QImage(4, 4, QImage.Format_ARGB32)
        p = QPainter(img)
        p.setFont(T.font(16 * self.u, 600))
        tw = p.fontMetrics().horizontalAdvance(text)
        p.end()
        return tw + (52 + (44 if hold else 0)) * self.u


class ToastWindow(QWidget):
    def __init__(self, on_window=None):
        super().__init__()
        self.view = ToastView()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._on_window = on_window
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self._last = time.perf_counter()

    def _place(self, screen):
        geo = screen.availableGeometry()
        self.view.u = max(0.8, min(1.6, geo.height() / 1080.0))
        w, h = int(W * self.view.u * 1.6), int(H * self.view.u)
        self.setGeometry(int(geo.center().x() - w / 2), geo.top(), w, h)

    def _ensure(self, screen):
        self._place(screen)
        if not self.isVisible():
            self.show()
            if self._on_window:
                self._on_window(int(self.winId()))
        if not self.timer.isActive():
            self._last = time.perf_counter()
            self.timer.start(7)

    def toast(self, screen, text: str, seconds: float = 2.2):
        self._place(screen)
        v = self.view
        v.hold = None
        v.text = text
        v.width.set(v.measure(text, False))
        if v.show.value < 0.05:
            v.width.snap(v.width.target)
        v.show.set(1)
        v.until = v.time + seconds
        self._ensure(screen)

    def hold(self, screen, text: str, fraction: float):
        self._place(screen)
        v = self.view
        if v.hold is None:
            v.ring.snap(0)
        v.text = text
        v.width.set(v.measure(text, True))
        if v.show.value < 0.05:
            v.width.snap(v.width.target)
        v.hold = fraction
        v.ring.set(fraction)
        v.show.set(1)
        self._ensure(screen)

    def end_hold(self):
        self.view.hold = None
        self.view.show.set(0)

    def _tick(self):
        now = time.perf_counter()
        self.view.step(now - self._last)
        self._last = now
        if self.view.show.target == 0 and self.view.show.value < 0.01:
            self.timer.stop()
            self.hide()
        self.update()

    def paintEvent(self, e):  # noqa: N802
        p = QPainter(self)
        self.view.paint(p, self.width())
        p.end()
