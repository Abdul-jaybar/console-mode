"""The quick menu: tap PS and it slides in from the right edge, over whatever
you're doing. Home, keyboard, volume, game mode and power, one press away."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import theme as T
from .anim import Spring, Tween, clamp, ease_out_cubic, lerp

WIDTH = 440
ROW = 66


@dataclass
class Entry:
    key: str
    label: str
    glyph: str
    kind: str = "action"          # action | toggle | slider | hold | choice
    value: float = 0.0            # toggle on/off or slider 0..1 (None = unknown level)
    sub: str = ""
    text: str = ""                # value shown on the right (sliders and choices)
    anim: Spring = field(default_factory=lambda: Spring(0, 380, 0.8))


class QuickMenuView:
    def __init__(self):
        self.entries: list[Entry] = []
        self.sel = 0
        self.u = 1.0
        self.h = 1080
        self.show = Spring(0, 240, 0.9)
        self.hy = Spring(0, 420, 0.82)
        self.press = Spring(1, 700, 0.6)
        self.hold = 0.0
        self.time = 0.0
        self.battery = "unknown"
        self.now_title = ""
        self.title = ""               # set for the Settings panel (shown instead of the clock)
        self.subtitle = ""
        self.stagger = Tween(0.5, ease_out_cubic)
        self._first = True

    def width(self):
        return WIDTH * self.u

    def set_entries(self, entries):
        self.entries = entries
        self.sel = min(self.sel, len(entries) - 1)
        for e in entries:
            e.anim.snap(e.value if e.value is not None else 0)

    def move(self, d) -> bool:
        new = max(0, min(len(self.entries) - 1, self.sel + d))
        if new == self.sel:
            self.hy.velocity += 3 * d
            return False
        self.sel = new
        self.hy.set(new)
        self.hold = 0.0
        return True

    def current(self) -> Entry | None:
        return self.entries[self.sel] if self.entries else None

    def open(self):
        self.show.set(1)
        self.stagger.start()
        self.hy.snap(self.sel)

    def step(self, dt):
        dt = min(dt, 1 / 30)
        self.time += dt
        for s in (self.show, self.hy, self.press):
            s.step(dt)
        self.stagger.step(dt)
        for e in self.entries:
            e.anim.set(e.value if e.value is not None else 0)
            e.anim.step(dt)

    def _rows_top(self):
        return (250 if self.now_title and not self.title else 176) * self.u

    def row(self):
        """Row height in base units, squeezed a little on short screens."""
        n = max(1, len(self.entries))
        free = self.h / self.u - self._rows_top() / self.u - 84
        return max(44.0, min(float(ROW), free / n))

    def paint(self, p: QPainter, win_w: float):
        u = self.u
        sv = clamp(self.show.value, 0, 1.05)
        if sv <= 0.002:
            return
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        w = self.width()
        x0 = win_w - w * sv          # slides in from the right edge
        p.save()
        p.setOpacity(min(1.0, sv * 1.4))
        # shadow + glass panel
        sh = QLinearGradient(x0 - 60 * u, 0, x0, 0)
        sh.setColorAt(0, QColor(0, 0, 0, 0)); sh.setColorAt(1, QColor(0, 0, 0, 110))
        p.fillRect(QRectF(x0 - 60 * u, 0, 60 * u, self.h), sh)
        g = QLinearGradient(x0, 0, x0 + w, self.h)
        g.setColorAt(0, QColor(20, 23, 32, 246)); g.setColorAt(1, QColor(10, 12, 18, 250))
        p.setPen(Qt.NoPen); p.setBrush(g)
        p.drawRect(QRectF(x0, 0, w + 2, self.h))
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.drawLine(QPointF(x0, 0), QPointF(x0, self.h))
        pad = 34 * u
        if self.title:
            p.setPen(T.TEXT); p.setFont(T.font(40 * u, 650, -0.5 * u))
            p.drawText(QPointF(x0 + pad, 96 * u), self.title)
            p.setFont(T.font(15 * u, 500)); p.setPen(T.TEXT_DIM)
            p.drawText(QPointF(x0 + pad, 128 * u), self.subtitle)
        # header: time, date, battery
        now = datetime.now()
        if not self.title:
            p.setPen(T.TEXT); p.setFont(T.font(46 * u, 300, -1 * u))
            p.drawText(QPointF(x0 + pad, 96 * u), now.strftime("%I:%M").lstrip("0"))
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(now.strftime("%I:%M").lstrip("0"))
            p.setFont(T.font(17 * u, 500)); p.setPen(T.TEXT_DIM)
            p.drawText(QPointF(x0 + pad + tw + 10 * u, 96 * u), now.strftime("%p"))
            p.drawText(QPointF(x0 + pad, 128 * u), now.strftime("%A, %B %d").replace(" 0", " "))
        p.save(); p.translate(x0 + w - pad - 28 * u, 82 * u); p.scale(u, u)
        T.draw_battery(p, 0, 0, self.battery); p.restore()
        if self.now_title and not self.title:
            card = QRectF(x0 + pad, 152 * u, w - 2 * pad, 64 * u)
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 14))
            p.drawRoundedRect(card, 16 * u, 16 * u)
            p.setPen(T.TEXT_FAINT); p.setFont(T.font(12.5 * u, 600, 0.8 * u))
            p.drawText(QPointF(card.left() + 18 * u, card.top() + 24 * u), "ON SCREEN")
            p.setPen(T.TEXT); p.setFont(T.font(16 * u, 600))
            p.drawText(QRectF(card.left() + 18 * u, card.top() + 30 * u, card.width() - 36 * u, 26 * u),
                       Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(self.now_title, Qt.ElideRight, int(card.width() - 36 * u)))
        # rows
        top = self._rows_top()
        rh = self.row()
        hl = QRectF(x0 + pad - 12 * u, top + self.hy.value * rh * u, w - 2 * pad + 24 * u, (rh - 8) * u)
        sc = self.press.value
        hl = QRectF(hl.center().x() - hl.width() * sc / 2, hl.center().y() - hl.height() * sc / 2,
                    hl.width() * sc, hl.height() * sc)
        p.setPen(Qt.NoPen); p.setBrush(T.TEXT)
        p.drawRoundedRect(hl, 18 * u, 18 * u)
        for i, e in enumerate(self.entries):
            st = clamp((self.stagger.t - i * 0.03) / 0.35) if self.stagger.moving else 1.0
            y = top + i * rh * u
            r = QRectF(x0 + pad, y, w - 2 * pad, (rh - 8) * u)
            on = abs(self.hy.value - i) < 0.5
            col = T.BG if on else T.TEXT
            dim = T.with_alpha(T.BG, 0.65) if on else T.TEXT_DIM
            p.save()
            p.setOpacity(p.opacity() * ease_out_cubic(st))
            p.translate((1 - ease_out_cubic(st)) * 40 * u, 0)
            T.draw_icon(p, e.glyph, QRectF(r.left() + 4 * u, r.center().y() - 13 * u, 26 * u, 26 * u), col, 2.0 * u)
            p.setPen(col); p.setFont(T.font(17 * u, 600))
            ly = r.center().y() + (0 if e.sub else (-5 * u if e.kind == "slider" else 6 * u))
            p.drawText(QPointF(r.left() + 48 * u, ly), e.label)
            if e.sub:
                p.setPen(dim); p.setFont(T.font(13 * u, 500))
                p.drawText(QPointF(r.left() + 48 * u, r.center().y() + 19 * u), e.sub)
            if e.kind == "toggle":
                self._switch(p, QRectF(r.right() - 52 * u, r.center().y() - 14 * u, 48 * u, 28 * u), e.anim.value, on)
            elif e.kind == "slider":
                self._slider(p, r, e, on)
            elif e.kind == "choice":
                p.setPen(col); p.setFont(T.font(15 * u, 600))
                txt = (("‹  " + e.text + "  ›") if on else e.text)
                p.drawText(QRectF(r.right() - 220 * u, r.top(), 216 * u, r.height()), Qt.AlignVCenter | Qt.AlignRight, txt)
            elif e.kind == "hold" and on and self.hold > 0:
                path = QPainterPath(); path.addRoundedRect(hl, 18 * u, 18 * u)
                pen = QPen(T.ACCENT, 4 * u, Qt.SolidLine, Qt.RoundCap)
                pen.setDashPattern([max(0.01, self.hold * path.length() / (4 * u)), 1e6])
                p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawPath(path)
            p.restore()
        # hints
        y = self.h - 46 * u
        x = x0 + pad
        for kind, lab in (("cross", "Select"), ("circle", "Back" if self.title else "Close")):
            x += T.draw_hint(p, x, y, kind, lab, T.TEXT_FAINT, 13 * u) + 22 * u
        p.restore()

    def _switch(self, p, r, v, on):
        u = self.u
        track = QColor(T.ACCENT) if v > 0.5 else (QColor(0, 0, 0, 40) if on else QColor(255, 255, 255, 40))
        p.setPen(Qt.NoPen); p.setBrush(track)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        k = r.height() - 6 * u
        x = lerp(r.left() + 3 * u, r.right() - 3 * u - k, clamp(v))
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QRectF(x, r.top() + 3 * u, k, k))

    def _slider(self, p, r, e, on):
        u = self.u
        bar = QRectF(r.left() + 48 * u, r.bottom() - 11 * u, r.width() - 120 * u, 4 * u)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 40) if on else QColor(255, 255, 255, 34))
        p.drawRoundedRect(bar, 2.5 * u, 2.5 * u)
        if e.value is None:
            p.setPen(T.with_alpha(T.BG, 0.6) if on else T.TEXT_FAINT)
            p.setFont(T.font(13 * u, 500))
            p.drawText(QRectF(r.right() - 70 * u, r.top(), 70 * u, r.height()), Qt.AlignVCenter | Qt.AlignRight, "◀ ▶")
            return
        v = clamp(e.anim.value)
        p.setBrush(T.ACCENT if not on else QColor(30, 34, 46))
        p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * v, bar.height()), 2.5 * u, 2.5 * u)
        p.drawEllipse(QPointF(bar.left() + bar.width() * v, bar.center().y()), 7 * u, 7 * u)
        p.setPen(T.BG if on else T.TEXT); p.setFont(T.font(15 * u, 600))
        p.drawText(QRectF(r.right() - 64 * u, r.top(), 64 * u, r.height()), Qt.AlignVCenter | Qt.AlignRight,
                   e.text or f"{int(round(e.value * 100))}")


class QuickMenuWindow(QWidget):
    def __init__(self, on_window=None):
        super().__init__()
        self.view = QuickMenuView()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._on_window = on_window
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self._last = time.perf_counter()

    def is_open(self):
        return self.isVisible() and self.view.show.target > 0.5

    def open_on(self, screen):
        geo = screen.geometry()
        self.view.u = max(0.8, min(1.6, geo.height() / 1080.0))
        self.view.h = geo.height()
        w = int(self.view.width() + 80 * self.view.u)
        self.setGeometry(geo.right() - w + 1, geo.top(), w, geo.height())
        self.view.open()
        if not self.isVisible():
            self.show()
            if self._on_window:
                self._on_window(int(self.winId()))
        if not self.timer.isActive():
            self._last = time.perf_counter()
            self.timer.start(7)

    def close_animated(self):
        self.view.show.set(0)

    def _tick(self):
        now = time.perf_counter()
        self.view.step(now - self._last)
        self._last = now
        if self.view.show.target == 0 and self.view.show.value < 0.005:
            self.timer.stop()
            self.hide()
        self.update()

    def paintEvent(self, e):  # noqa: N802
        p = QPainter(self)
        self.view.paint(p, self.width())
        p.end()


def render_preview(view: QuickMenuView, w=560, h=1080, seconds=0.8) -> QImage:
    view.h = h
    view.open()
    for _ in range(int(seconds * 120)):
        view.step(1 / 120)
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(70, 90, 120))
    p = QPainter(img)
    view.paint(p, w)
    p.end()
    return img
