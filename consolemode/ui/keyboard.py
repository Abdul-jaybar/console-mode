"""On-screen keyboard you drive with the controller (or remote).

It never takes focus, so letters go into whatever text box you were in.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import theme as T
from .anim import Spring, clamp

# (label, output, width) ; output may be a command in CAPS
_L = lambda s: [(c, c, 1.0) for c in s]  # noqa: E731

PAGES = {
    "abc": [
        _L("qwertyuiop") + [("⌫", "BACK", 1.5)],
        _L("asdfghjkl") + [("'", "'", 1.0), ("Enter", "ENTER", 1.5)],
        [("⇧", "SHIFT", 1.5)] + _L("zxcvbnm") + [(",", ",", 1.0), (".", ".", 1.0), ("?", "?", 1.0)],
        [("123", "PAGE:sym", 1.5), ("@", "@", 1.0), ("Space", " ", 5.0), (".com", ".com", 1.5),
         ("‹", "LEFT", 1.0), ("›", "RIGHT", 1.0), ("Done", "CLOSE", 1.5)],
    ],
    "sym": [
        _L("1234567890") + [("⌫", "BACK", 1.5)],
        _L("-/:;()$&@\"") + [("Enter", "ENTER", 1.5)],
        [("#+=", "PAGE:more", 1.5)] + _L("_%*!?+=#,.") ,
        [("abc", "PAGE:abc", 1.5), ("~", "~", 1.0), ("Space", " ", 5.0), ("www.", "www.", 1.5),
         ("‹", "LEFT", 1.0), ("›", "RIGHT", 1.0), ("Done", "CLOSE", 1.5)],
    ],
    "more": [
        _L("[]{}<>^|\\`") + [("⌫", "BACK", 1.5)],
        _L("€£¥•§°±×÷…") + [("Enter", "ENTER", 1.5)],
        [("123", "PAGE:sym", 1.5)] + _L("¿¡«»“”‘’–—"),
        [("abc", "PAGE:abc", 1.5), ("©", "©", 1.0), ("Space", " ", 5.0), ("https://", "https://", 1.5),
         ("‹", "LEFT", 1.0), ("›", "RIGHT", 1.0), ("Done", "CLOSE", 1.5)],
    ],
}

KEY_H = 58
GAP = 9
PAD = 26
UNIT = 66
SHADOW = 40


class KeyboardView:
    def __init__(self):
        self.page = "abc"
        self.row, self.col = 1, 0
        self.shift = False
        self.caps = False
        self._last_shift = 0.0
        self.u = 1.0
        self.hx, self.hy = Spring(0, 520, 0.86), Spring(0, 520, 0.86)
        self.hw, self.hh = Spring(0, 520, 0.86), Spring(0, 520, 0.86)
        self.press = Spring(1.0, 900, 0.55)
        self.show = Spring(0.0, 230, 0.92)
        self.page_fade = Spring(1.0, 300, 1.0)
        self.flash: dict[tuple, float] = {}
        self.time = 0.0
        self._first = True
        self.layout_cache = None

    # geometry ------------------------------------------------------------
    def size(self):
        u = self.u
        width = (11.5 * UNIT + 10 * GAP) * u + 2 * PAD * u
        height = (4 * KEY_H + 3 * GAP) * u + 2 * PAD * u + 40 * u
        return width + 2 * SHADOW * u, height + 2 * SHADOW * u

    def panel_rect(self):
        w, h = self.size()
        s = SHADOW * self.u
        return QRectF(s, s, w - 2 * s, h - 2 * s)

    def keys(self):
        """Rects for every key on the current page: list of rows of (rect, label, out)."""
        u = self.u
        pr = self.panel_rect()
        rows = PAGES[self.page]
        out = []
        top = pr.top() + PAD * u + 40 * u
        inner_w = pr.width() - 2 * PAD * u
        for r, row in enumerate(rows):
            units = sum(k[2] for k in row)
            unit_px = (inner_w - GAP * u * (len(row) - 1)) / units
            x = pr.left() + PAD * u
            y = top + r * (KEY_H + GAP) * u
            cells = []
            for label, val, wu in row:
                w = unit_px * wu
                cells.append((QRectF(x, y, w, KEY_H * u), label, val))
                x += w + GAP * u
            out.append(cells)
        return out

    # input --------------------------------------------------------------
    def nav(self, dx: int, dy: int) -> None:
        ks = self.keys()
        if dy:
            cx = ks[self.row][self.col][0].center().x()
            self.row = (self.row + dy) % len(ks)
            self.col = min(range(len(ks[self.row])), key=lambda i: abs(ks[self.row][i][0].center().x() - cx))
        if dx:
            self.col = (self.col + dx) % len(ks[self.row])
        self._target()

    def current(self):
        ks = self.keys()
        self.row = min(self.row, len(ks) - 1)
        self.col = min(self.col, len(ks[self.row]) - 1)
        return ks[self.row][self.col]

    def activate(self) -> str | None:
        """Returns what to type, or a command (BACK, ENTER, LEFT, RIGHT, CLOSE)."""
        rect, label, val = self.current()
        self.press.snap(0.9); self.press.set(1.0)
        self.flash[(self.page, self.row, self.col)] = self.time
        return self.output(val)

    def output(self, val: str) -> str | None:
        if val == "SHIFT":
            self.toggle_shift()
            return None
        if val.startswith("PAGE:"):
            self.page = val[5:]
            self.page_fade.snap(0.0); self.page_fade.set(1.0)
            self.current(); self._target()
            return None
        if len(val) == 1 and val.isalpha():
            ch = val.upper() if (self.shift or self.caps) else val
            if self.shift and not self.caps:
                self.shift = False
            return ch
        return val

    def toggle_shift(self) -> None:
        now = self.time
        if self.caps:
            self.caps = self.shift = False
        elif self.shift and now - self._last_shift < 0.4:
            self.caps = True
        else:
            self.shift = not self.shift
        self._last_shift = now

    def _target(self):
        r = self.current()[0]
        self.hx.set(r.x()); self.hy.set(r.y()); self.hw.set(r.width()); self.hh.set(r.height())
        if self._first:
            for s, v in ((self.hx, r.x()), (self.hy, r.y()), (self.hw, r.width()), (self.hh, r.height())):
                s.snap(v)
            self._first = False

    # frame -------------------------------------------------------------
    def step(self, dt):
        dt = min(dt, 1 / 30)
        self.time += dt
        for s in (self.hx, self.hy, self.hw, self.hh, self.press, self.show, self.page_fade):
            s.step(dt)

    def paint(self, p: QPainter):
        u = self.u
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        sv = clamp(self.show.value)
        if sv <= 0.001:
            return
        p.save()
        p.setOpacity(sv)
        p.translate(0, (1 - sv) * 46 * u)
        pr = self.panel_rect()
        rad = 26 * u
        # shadow
        p.setPen(Qt.NoPen)
        for k in range(6):
            g = (k + 1) * 6 * u
            p.setBrush(QColor(0, 0, 0, 22 - k * 3))
            p.drawRoundedRect(pr.adjusted(-g / 2, -g / 3, g / 2, g), rad + g / 2, rad + g / 2)
        p.setBrush(T.PANEL)
        p.drawRoundedRect(pr, rad, rad)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(pr.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)

        # hint line
        y = pr.top() + PAD * u + 8 * u
        x = pr.left() + PAD * u
        for kind, lab in (("cross", "Type"), ("square", "Delete"), ("triangle", "Space"),
                          ("L2", "Shift"), ("R2", "Enter"), ("circle", "Close")):
            x += T.draw_hint(p, x, y, kind, lab, T.TEXT_FAINT, 12.5 * u) + 20 * u
        if self.caps or self.shift:
            p.setFont(T.font(12.5 * u, 600)); p.setPen(T.ACCENT)
            p.drawText(QRectF(pr.left(), y - 10 * u, pr.width() - PAD * u, 20 * u), Qt.AlignRight | Qt.AlignVCenter,
                       "CAPS LOCK" if self.caps else "SHIFT")

        # keys
        keys = self.keys()
        pf = self.page_fade.value
        upper = self.shift or self.caps
        for r, row in enumerate(keys):
            for c, (rect, label, val) in enumerate(row):
                special = len(val) != 1 or val == " "
                p.setPen(Qt.NoPen)
                fl = self.flash.get((self.page, r, c))
                glow = 0.0
                if fl is not None:
                    glow = max(0.0, 1 - (self.time - fl) / 0.35)
                    if glow == 0:
                        self.flash.pop((self.page, r, c), None)
                base = QColor(255, 255, 255, int(10 if special else 17))
                if val == "SHIFT" and (self.shift or self.caps):
                    base = QColor(92, 140, 255, 90)
                p.setBrush(base)
                p.drawRoundedRect(rect, 12 * u, 12 * u)
                if glow:
                    p.setBrush(QColor(255, 255, 255, int(60 * glow)))
                    p.drawRoundedRect(rect, 12 * u, 12 * u)
        # gliding highlight
        hr = QRectF(self.hx.value, self.hy.value, self.hw.value, self.hh.value)
        sc = self.press.value
        hr = QRectF(hr.center().x() - hr.width() * sc / 2, hr.center().y() - hr.height() * sc / 2,
                    hr.width() * sc, hr.height() * sc)
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawRoundedRect(hr.adjusted(-4 * u, -4 * u, 4 * u, 4 * u), 15 * u, 15 * u)
        p.setBrush(T.TEXT)
        p.drawRoundedRect(hr, 12 * u, 12 * u)
        clip = QPainterPath(); clip.addRoundedRect(hr, 12 * u, 12 * u)

        # labels twice: white everywhere, dark where the highlight is
        for pass_ in (0, 1):
            p.save()
            if pass_ == 1:
                p.setClipPath(clip)
            p.setOpacity(p.opacity() * pf)
            for row in keys:
                for rect, label, val in row:
                    special = len(val) != 1 or val == " "
                    text = label.upper() if (upper and len(label) == 1 and label.isalpha()) else label
                    if val == " ":
                        text = "Space"
                    p.setFont(T.font((15 if special else 21) * u, 500 if special else 500))
                    p.setPen(T.BG if pass_ else (T.TEXT_DIM if special else T.TEXT))
                    p.drawText(rect, Qt.AlignCenter, text)
            p.restore()
        p.restore()


class KeyboardWindow(QWidget):
    typed = Signal(str)        # text or a command

    def __init__(self, on_window=None):
        super().__init__()
        self.view = KeyboardView()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._on_window = on_window
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self._last = time.perf_counter()
        self.auto_shown = False

    def is_open(self):
        return self.isVisible() and self.view.show.target > 0.5

    def open_on(self, screen, auto=False):
        self.auto_shown = auto
        geo = screen.availableGeometry()
        self.view.u = max(0.8, min(1.6, geo.height() / 1080.0))
        w, h = self.view.size()
        self.setGeometry(int(geo.center().x() - w / 2), int(geo.bottom() - h + 8 * self.view.u), int(w), int(h))
        self.view._first = True
        self.view._target()
        self.view.show.set(1.0)
        if not self.isVisible():
            self.show()
            if self._on_window:
                self._on_window(int(self.winId()))
        if not self.timer.isActive():
            self._last = time.perf_counter()
            self.timer.start(7)

    def close_animated(self):
        self.view.show.set(0.0)
        self.auto_shown = False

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
        self.view.paint(p)
        p.end()

    def mousePressEvent(self, e):  # noqa: N802  (clicking keys with the touchpad cursor works too)
        pos = e.position()
        sv = self.view.show.value
        pos = QPointF(pos.x(), pos.y() - (1 - sv) * 46 * self.view.u)
        for r, row in enumerate(self.view.keys()):
            for c, (rect, label, val) in enumerate(row):
                if rect.contains(pos):
                    self.view.row, self.view.col = r, c
                    self.view._target()
                    out = self.view.activate()
                    if out:
                        self.typed.emit(out)
                    return


def render_preview(view: KeyboardView, seconds=0.8) -> QImage:
    w, h = view.size()
    view._target()
    view.show.set(1.0)
    for _ in range(int(seconds * 120)):
        view.step(1 / 120)
    img = QImage(int(w), int(h), QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor(40, 60, 90))
    p = QPainter(img)
    view.paint(p)
    p.end()
    return img
