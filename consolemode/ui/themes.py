"""Live themes for the home screen.

Every theme is drawn by code, frame by frame (no videos or pictures), so it
stays sharp at any size and costs almost nothing to ship. Each theme has:
  - a still layer (sky, hills, trees) drawn once per screen size and cached
  - a moving layer behind the tiles (snow, aurora, rain, fireflies...)
  - an optional light layer in front of the tiles (a few close snowflakes)
  - an accent colour used for the glow, the sidebar and the controller light
All artwork here is original and generic: no logos, characters or brand art.
"""
from __future__ import annotations

import math
import random
from datetime import date

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient, QTransform)

TAU = math.tau
ADD = QPainter.CompositionMode_Plus


# ------------------------------------------------------------- helpers
def _c(hexstr: str, a: float = 1.0) -> QColor:
    c = QColor(hexstr)
    c.setAlphaF(max(0.0, min(1.0, a)))
    return c


_SPRITES: dict = {}


def glow(color: QColor, r: int = 32, core: float = 0.0) -> QPixmap:
    """A soft round light, cached. core>0 adds a bright centre."""
    key = ("glow", color.rgba(), r, core)
    pm = _SPRITES.get(key)
    if pm is None:
        img = QImage(r * 2, r * 2, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        g = QRadialGradient(QPointF(r, r), r)
        g.setColorAt(0, QColor(255, 255, 255, color.alpha()) if core else color)
        if core:
            g.setColorAt(core, color)
        g.setColorAt(max(core + 0.12, 0.45), QColor(color.red(), color.green(), color.blue(), int(color.alpha() * 0.22)))
        g.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
        q.setPen(Qt.NoPen); q.setBrush(g)
        q.drawEllipse(QRectF(0, 0, r * 2, r * 2))
        q.end()
        pm = QPixmap.fromImage(img)
        _SPRITES[key] = pm
    return pm


def _sprite(key, size, draw):
    pm = _SPRITES.get(key)
    if pm is None:
        img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        draw(q, size)
        q.end()
        pm = QPixmap.fromImage(img)
        _SPRITES[key] = pm
    return pm


def _put(p: QPainter, pm: QPixmap, x: float, y: float, size: float, alpha: float = 1.0, angle: float = 0.0,
         flip: float = 1.0):
    if alpha <= 0.01 or size <= 0.3:
        return
    p.setOpacity(alpha)
    if angle or flip != 1.0:
        p.save()
        p.translate(x, y)
        if angle:
            p.rotate(angle)
        if flip != 1.0:
            p.scale(max(0.08, abs(flip)), 1.0)
        p.drawPixmap(QRectF(-size / 2, -size / 2, size, size), pm, QRectF(pm.rect()))
        p.restore()
    else:
        p.drawPixmap(QRectF(x - size / 2, y - size / 2, size, size), pm, QRectF(pm.rect()))


def _vgrad(stops, h) -> QLinearGradient:
    g = QLinearGradient(0, 0, 0, h)
    for pos, col in stops:
        g.setColorAt(pos, col)
    return g


def _ridge(q: QPainter, w, h, base, amp, seed, color, steps=60, sharp=False):
    """A soft (or jagged) hill or mountain line across the screen, filled down."""
    rnd = random.Random(seed)
    k = [rnd.uniform(0.8, 1.6), rnd.uniform(2.2, 3.4), rnd.uniform(5, 8)]
    ph = [rnd.uniform(0, TAU) for _ in range(3)]
    path = QPainterPath(QPointF(0, h))
    for i in range(steps + 1):
        x = i / steps
        y = math.sin(x * k[0] * TAU / 2 + ph[0]) * 0.55 + math.sin(x * k[1] * TAU / 2 + ph[1]) * 0.3
        if sharp:
            y += abs(math.sin(x * k[2] * TAU / 2 + ph[2])) * 0.6 - 0.3
        path.lineTo(x * w, base - y * amp)
    path.lineTo(w, h)
    path.closeSubpath()
    q.setPen(Qt.NoPen)
    q.setBrush(color)
    q.drawPath(path)
    return path


def _stars(q: QPainter, w, h, n, seed, top=0.0, bottom=0.6, color=QColor(255, 255, 255)):
    rnd = random.Random(seed)
    q.setPen(Qt.NoPen)
    for _ in range(n):
        x, y = rnd.random() * w, (top + rnd.random() ** 1.4 * (bottom - top)) * h
        r = rnd.choice((0.5, 0.6, 0.7, 0.9, 1.2))
        a = rnd.uniform(0.25, 0.9) * (1 - (y / h - top) / max(0.01, bottom - top) * 0.6)
        q.setBrush(_c(color.name(), a))
        q.drawEllipse(QPointF(x, y), r, r)


def _pine(q: QPainter, x, base, hgt, color, snow: QColor | None = None):
    """A simple layered pine tree silhouette, optionally with snow on its tiers."""
    tiers = 4
    w = hgt * 0.42
    q.setPen(Qt.NoPen)
    q.setBrush(color)
    q.drawRect(QRectF(x - hgt * 0.025, base - hgt * 0.12, hgt * 0.05, hgt * 0.14))
    for i in range(tiers):
        t0 = i / tiers
        top = base - hgt * (0.22 + 0.78 * (t0 + 1 / tiers))
        bot = base - hgt * (0.1 + 0.78 * t0)
        half = w * (1 - t0 * 0.62) / 2
        path = QPainterPath(QPointF(x, top))
        path.lineTo(x + half, bot)
        path.quadTo(x, bot - hgt * 0.05, x - half, bot)
        path.closeSubpath()
        q.setBrush(color)
        q.drawPath(path)
        if snow is not None:
            cap = QPainterPath(QPointF(x, top))
            cap.lineTo(x + half * 0.45, top + (bot - top) * 0.45)
            cap.quadTo(x, top + (bot - top) * 0.32, x - half * 0.45, top + (bot - top) * 0.45)
            cap.closeSubpath()
            q.setBrush(snow)
            q.drawPath(cap)


# ------------------------------------------------------------- base
class Scene:
    key = "midnight"
    name = "Midnight"
    blurb = "Clean and dark"
    accent = QColor(92, 140, 255)
    light = "#5c8cff"          # controller light bar colour
    art_alpha = 0.85           # how strongly the selected game's art shows behind the tiles
    particles = True           # the default floating specks
    live = False               # has its own moving scene

    def __init__(self):
        self._static: dict = {}
        self._soft: dict = {}

    # still layer, cached per size
    def static(self, w: int, h: int) -> QPixmap | None:
        key = (w, h)
        pm = self._static.get(key)
        if pm is None:
            img = QImage(max(1, w), max(1, h), QImage.Format_ARGB32_Premultiplied)
            img.fill(QColor(6, 8, 12))
            q = QPainter(img)
            q.setRenderHint(QPainter.Antialiasing)
            self.build(q, w, h, h / 1080)
            q.end()
            pm = QPixmap.fromImage(img)
            self._static = {key: pm}       # keep only the current size
        return pm

    def build(self, q: QPainter, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), QColor(6, 8, 12))

    def soft_layer(self, w, h, t, draw, slot="a", scale=4):
        """Draw something at a quarter of the size and stretch it up: cheap,
        and naturally soft (good for aurora, fog, nebula and light rays)."""
        sw, sh = max(8, w // scale), max(8, h // scale)
        img = self._soft.get((slot, sw, sh))
        if img is None:
            img = QImage(sw, sh, QImage.Format_ARGB32_Premultiplied)
            self._soft[(slot, sw, sh)] = img
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        draw(q, sw, sh, t)
        q.end()
        return img

    def back(self, p: QPainter, w, h, t, u):
        """Behind the tiles."""
        pm = self.static(w, h)
        p.drawPixmap(0, 0, pm)

    def front(self, p: QPainter, w, h, t, u):
        """In front of the tiles (keep it light)."""

    def thumb(self, w, h) -> QPixmap:
        img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        img.fill(QColor(6, 8, 12))
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        q.setRenderHint(QPainter.SmoothPixmapTransform)
        self.back(q, w, h, 6.0, h / 1080)
        q.setOpacity(1.0)
        self.front(q, w, h, 6.0, h / 1080)
        q.end()
        self._static.clear()
        self._soft.clear()
        return QPixmap.fromImage(img)


class Midnight(Scene):
    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), QColor(6, 8, 12))
        g = QRadialGradient(QPointF(w * 0.7, h * 0.15), w * 0.7)
        g.setColorAt(0, QColor(30, 44, 80, 90)); g.setColorAt(1, QColor(0, 0, 0, 0))
        q.fillRect(QRectF(0, 0, w, h), g)


# ------------------------------------------------------------- winter
class Christmas(Scene):
    key, name, blurb = "christmas", "Christmas", "Live snow, twinkling lights"
    accent = QColor(255, 92, 92)
    light = "#ff3b3b"
    art_alpha = 0.12
    particles = False
    live = True

    def __init__(self):
        super().__init__()
        rnd = random.Random(12)
        # three depths of snow: far (small, slow, faint), middle, near (front layer)
        self.layers = []
        for depth, n, size, speed, alpha in ((0, 170, (1.2, 2.4), (0.018, 0.035), (0.35, 0.6)),
                                             (1, 90, (2.6, 4.4), (0.04, 0.065), (0.55, 0.85)),
                                             (2, 16, (9, 16), (0.08, 0.12), (0.18, 0.32))):
            self.layers.append([(rnd.random(), rnd.random(), rnd.uniform(*size), rnd.uniform(*speed),
                                 rnd.uniform(*alpha), rnd.uniform(0, TAU), rnd.uniform(0.3, 1.0)) for _ in range(n)])
        self.bulbs = ["#ff4d4d", "#ffd36b", "#5be38a", "#6fb7ff", "#ff9de0"]

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(4, 10, 26)), (0.55, QColor(10, 26, 44)),
                                               (1, QColor(18, 34, 50))], h))
        moon = QRadialGradient(QPointF(w * 0.82, h * 0.2), h * 0.42)
        moon.setColorAt(0, QColor(170, 200, 255, 70)); moon.setColorAt(1, QColor(0, 0, 0, 0))
        q.fillRect(QRectF(0, 0, w, h), moon)
        q.setPen(Qt.NoPen); q.setBrush(QColor(236, 242, 255, 235))
        q.drawEllipse(QPointF(w * 0.82, h * 0.2), 34 * u, 34 * u)
        _stars(q, w, h, int(260 * w / 1920), 3, 0, 0.55)
        # far snowy hills with a pine forest, then the near snow bank
        _ridge(q, w, h, h * 0.74, 50 * u, 21, QColor(30, 48, 70))
        rnd = random.Random(8)
        for i in range(70):
            x = rnd.random() * w
            base = h * 0.74 + 30 * u * math.sin(x / w * 7) + rnd.uniform(0, 30) * u
            _pine(q, x, base, rnd.uniform(60, 120) * u, QColor(14, 30, 40), QColor(210, 228, 245, 200))
        _ridge(q, w, h, h * 0.86, 34 * u, 5, QColor(186, 206, 228))
        g = QLinearGradient(0, h * 0.8, 0, h)
        g.setColorAt(0, QColor(220, 234, 250, 0)); g.setColorAt(1, QColor(120, 150, 190, 120))
        q.fillRect(QRectF(0, h * 0.8, w, h * 0.2), g)
        for i in range(9):
            x = rnd.uniform(0.05, 0.95) * w
            _pine(q, x, h * 0.88 + rnd.uniform(0, 40) * u, rnd.uniform(170, 260) * u, QColor(10, 24, 30),
                  QColor(235, 244, 255, 235))
        # the wire for the string lights
        q.setPen(QPen(QColor(10, 14, 20, 220), 2.2 * u))
        q.setBrush(Qt.NoBrush)
        for path in self._wires(w, h, u):
            q.drawPath(path)

    def _wires(self, w, h, u):
        out = []
        spans = 4
        for i in range(spans):
            x0, x1 = w * i / spans, w * (i + 1) / spans
            path = QPainterPath(QPointF(x0, -4 * u))
            path.quadTo(QPointF((x0 + x1) / 2, 120 * u), QPointF(x1, -4 * u))
            out.append(path)
        return out

    def _flake(self):
        def draw(q, s):
            g = QRadialGradient(QPointF(s / 2, s / 2), s / 2)
            g.setColorAt(0, QColor(255, 255, 255, 255)); g.setColorAt(0.35, QColor(240, 246, 255, 200))
            g.setColorAt(1, QColor(255, 255, 255, 0))
            q.setPen(Qt.NoPen); q.setBrush(g); q.drawEllipse(QRectF(0, 0, s, s))
        return _sprite("flake", 32, draw)

    def _snow(self, p, w, h, t, u, layer):
        pm = self._flake()
        base = p.opacity()
        wind = math.sin(t * 0.15) * 0.02
        for (x, y, size, speed, alpha, ph, sway) in self.layers[layer]:
            yy = (y + t * speed) % 1.08 - 0.04
            xx = (x + wind * (layer + 1) * t * 0.2 + 0.018 * sway * math.sin(t * (0.6 + sway) + ph)) % 1.0
            _put(p, pm, xx * w, yy * h, size * 2.4 * u, alpha * base)
        p.setOpacity(base)

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        base = p.opacity()
        self._snow(p, w, h, t, u, 0)
        # string lights: slow twinkle and a gentle chase along the line
        p.save()
        p.setCompositionMode(ADD)
        n = 0
        for path in self._wires(w, h, u):
            for k in range(1, 12):
                pt = path.pointAtPercent(k / 12)
                col = QColor(self.bulbs[n % len(self.bulbs)])
                tw = 0.55 + 0.45 * math.sin(t * 1.7 + n * 1.3) * math.sin(t * 0.4 + n)
                chase = 0.5 + 0.5 * math.cos((n * 0.35 - t * 1.6))
                a = max(0.15, min(1.0, 0.35 + 0.4 * tw + 0.35 * chase ** 6))
                _put(p, glow(col, 32), pt.x(), pt.y() + 9 * u, 70 * u, a * 0.6 * base)
                _put(p, glow(col, 16, 0.2), pt.x(), pt.y() + 9 * u, 16 * u, min(1, a * 1.3) * base)
                n += 1
        p.restore()
        p.setOpacity(base)
        self._snow(p, w, h, t, u, 1)

    def front(self, p, w, h, t, u):
        self._snow(p, w, h, t, u, 2)


class Aurora(Scene):
    key, name, blurb = "aurora", "Aurora", "Northern lights over the mountains"
    accent = QColor(80, 240, 190)
    light = "#2bf0b0"
    art_alpha = 0.12
    particles = False
    live = True

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(2, 6, 16)), (0.6, QColor(6, 22, 34)),
                                               (1, QColor(4, 12, 20))], h))
        _stars(q, w, h, int(340 * w / 1920), 7, 0, 0.7)
        _ridge(q, w, h, h * 0.7, 120 * u, 33, QColor(14, 30, 44), sharp=True)
        _ridge(q, w, h, h * 0.78, 80 * u, 34, QColor(8, 18, 28), sharp=True)
        # a still lake that catches a little of the light
        g = QLinearGradient(0, h * 0.84, 0, h)
        g.setColorAt(0, QColor(30, 90, 90, 60)); g.setColorAt(1, QColor(2, 6, 12, 255))
        q.fillRect(QRectF(0, h * 0.84, w, h * 0.16), g)
        _ridge(q, w, h, h * 0.86, 10 * u, 2, QColor(4, 10, 16))

    def _curtains(self, q, w, h, t):
        q.setCompositionMode(ADD)
        bands = ((QColor(60, 255, 170), 0.42, 0.06, 0.26, 0.0),
                 (QColor(40, 200, 255), 0.34, 0.05, 0.2, 1.9),
                 (QColor(170, 90, 255), 0.28, 0.04, 0.16, 3.7))
        for col, y0, amp, height, ph in bands:
            steps = 90
            pts = []
            for i in range(steps + 1):
                x = i / steps
                y = y0 + amp * math.sin(x * 5.2 + t * 0.23 + ph) + amp * 0.6 * math.sin(x * 11 - t * 0.37 + ph * 2)
                hh = height * (0.65 + 0.35 * math.sin(x * 7 + t * 0.5 + ph))
                pts.append((x * w, y * h, hh * h))
            for i in range(steps):
                (x0, y0p, h0), (x1, y1p, h1) = pts[i], pts[i + 1]
                xm = (i + 0.5) / steps
                flick = 0.55 + 0.3 * math.sin(xm * 23 + t * 0.9 + ph) + 0.15 * math.sin(xm * 61 - t * 1.7)
                g = QLinearGradient(0, y0p - h0, 0, y0p + h * 0.012)
                c0 = QColor(col); c0.setAlpha(0)
                c1 = QColor(col); c1.setAlpha(int(120 * flick))
                c2 = QColor(col.lighter(130)); c2.setAlpha(int(200 * flick))
                g.setColorAt(0, c0); g.setColorAt(0.8, c1); g.setColorAt(1, c2)
                path = QPainterPath(QPointF(x0 - 0.5, y0p))
                path.lineTo(x1 + 0.5, y1p); path.lineTo(x1 + 0.5, y1p - h1); path.lineTo(x0 - 0.5, y0p - h0)
                path.closeSubpath()
                q.fillPath(path, g)

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        img = self.soft_layer(w, h, t, self._curtains)
        p.save()
        p.setCompositionMode(ADD)
        p.drawImage(QRectF(0, 0, w, h), img)
        # its reflection in the lake, faint and upside down
        p.setOpacity(p.opacity() * 0.25)
        p.setTransform(QTransform().translate(0, h * 0.86 * 2).scale(1, -1), True)
        p.setClipRect(QRectF(0, 0, w, h * 0.86))
        p.drawImage(QRectF(0, h * 0.5, w, h * 0.36), img, QRectF(0, img.height() * 0.5, img.width(), img.height() * 0.36))
        p.restore()


# ------------------------------------------------------------- nature
class Sakura(Scene):
    key, name, blurb = "sakura", "Blossom", "Falling petals at dusk"
    accent = QColor(255, 150, 190)
    light = "#ff7ab0"
    art_alpha = 0.12
    particles = False
    live = True

    def __init__(self):
        super().__init__()
        rnd = random.Random(4)
        self.petals = [(rnd.random(), rnd.random(), rnd.uniform(10, 20), rnd.uniform(0.03, 0.06), rnd.uniform(0, TAU),
                        rnd.uniform(20, 70), rnd.uniform(0.8, 2.2), rnd.randrange(3)) for _ in range(70)]
        self.near = [(rnd.random(), rnd.random(), rnd.uniform(28, 40), rnd.uniform(0.07, 0.1), rnd.uniform(0, TAU),
                      rnd.uniform(20, 50), rnd.uniform(0.8, 1.6), rnd.randrange(3)) for _ in range(7)]

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(26, 14, 40)), (0.45, QColor(70, 30, 70)),
                                               (0.75, QColor(200, 100, 120)), (1, QColor(255, 170, 140))], h))
        sun = QRadialGradient(QPointF(w * 0.62, h * 0.7), h * 0.5)
        sun.setColorAt(0, QColor(255, 210, 170, 200)); sun.setColorAt(0.2, QColor(255, 160, 150, 90))
        sun.setColorAt(1, QColor(0, 0, 0, 0))
        q.fillRect(QRectF(0, 0, w, h), sun)
        _ridge(q, w, h, h * 0.8, 40 * u, 9, QColor(110, 50, 80, 200))
        _ridge(q, w, h, h * 0.88, 30 * u, 10, QColor(60, 24, 50))
        # a blossoming branch reaching in from the top right
        rnd = random.Random(15)
        blossoms = []

        def branch(x, y, ang, length, width, depth):
            if depth == 0 or length < 8 * u:
                blossoms.append((x, y))
                return
            x2, y2 = x + math.cos(ang) * length, y + math.sin(ang) * length
            q.setPen(QPen(QColor(46, 18, 32), max(1.2 * u, width), Qt.SolidLine, Qt.RoundCap))
            path = QPainterPath(QPointF(x, y))
            path.quadTo(QPointF((x + x2) / 2 + rnd.uniform(-1, 1) * length * 0.15,
                                (y + y2) / 2 + rnd.uniform(-1, 1) * length * 0.15), QPointF(x2, y2))
            q.drawPath(path)
            if depth < 4:
                blossoms.append((x2, y2))
            for _ in range(2 if depth > 2 else rnd.choice((2, 3))):
                branch(x2, y2, ang + rnd.uniform(-0.65, 0.65), length * rnd.uniform(0.62, 0.78), width * 0.68, depth - 1)

        branch(w + 20 * u, h * 0.03, math.pi * 0.9, 300 * u, 24 * u, 6)
        branch(w + 20 * u, h * 0.22, math.pi * 0.97, 200 * u, 16 * u, 5)
        q.setPen(Qt.NoPen)
        for (x, y) in blossoms:
            for _ in range(3):
                bx, by = x + rnd.gauss(0, 9 * u), y + rnd.gauss(0, 9 * u)
                r = rnd.uniform(3.5, 8) * u
                g = QRadialGradient(QPointF(bx, by), r)
                g.setColorAt(0, QColor(255, 225, 235, 240)); g.setColorAt(0.7, QColor(255, 160, 195, 220))
                g.setColorAt(1, QColor(255, 140, 180, 0))
                q.setBrush(g)
                q.drawEllipse(QPointF(bx, by), r, r)

    def _petal(self, kind):
        def draw(q, s):
            path = QPainterPath(QPointF(s * 0.5, s * 0.08))
            path.cubicTo(QPointF(s * 0.95, s * 0.2), QPointF(s * 0.85, s * 0.8), QPointF(s * 0.5, s * 0.92))
            path.cubicTo(QPointF(s * 0.15, s * 0.8), QPointF(s * 0.05, s * 0.2), QPointF(s * 0.5, s * 0.08))
            g = QLinearGradient(0, 0, s, s)
            tones = (("#ffe3ec", "#ff9cc0"), ("#ffd1e1", "#ff7eaa"), ("#fff0f5", "#ffb3cd"))[kind]
            g.setColorAt(0, QColor(tones[0])); g.setColorAt(1, QColor(tones[1]))
            q.setPen(Qt.NoPen); q.setBrush(g); q.drawPath(path)
            if kind == 1:
                q.setCompositionMode(QPainter.CompositionMode_Clear)
                q.drawEllipse(QPointF(s * 0.5, s * 0.06), s * 0.08, s * 0.08)
        return _sprite(("petal", kind), 48, draw)

    def _fall(self, p, w, h, t, u, items, alpha):
        base = p.opacity()
        for (x, y, size, speed, ph, rot, flip, kind) in items:
            yy = (y + t * speed) % 1.1 - 0.05
            xx = (x - t * speed * 0.55 + 0.03 * math.sin(t * 0.7 + ph)) % 1.0
            _put(p, self._petal(kind), xx * w, yy * h, size * u, alpha * base,
                 angle=(t * rot + ph * 57) % 360, flip=math.cos(t * flip + ph))
        p.setOpacity(base)

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        self._fall(p, w, h, t, u, self.petals, 0.85)

    def front(self, p, w, h, t, u):
        self._fall(p, w, h, t, u, self.near, 0.55)


class Autumn(Scene):
    key, name, blurb = "autumn", "Autumn", "Tumbling leaves in golden light"
    accent = QColor(255, 160, 70)
    light = "#ff8a1e"
    art_alpha = 0.12
    particles = False
    live = True

    def __init__(self):
        super().__init__()
        rnd = random.Random(9)
        self.leaves = [(rnd.random(), rnd.random(), rnd.uniform(16, 30), rnd.uniform(0.035, 0.07), rnd.uniform(0, TAU),
                        rnd.uniform(30, 120), rnd.uniform(0.6, 2.0), rnd.randrange(4)) for _ in range(46)]
        self.near = [(rnd.random(), rnd.random(), rnd.uniform(40, 60), rnd.uniform(0.08, 0.11), rnd.uniform(0, TAU),
                      rnd.uniform(30, 90), rnd.uniform(0.6, 1.4), rnd.randrange(4)) for _ in range(5)]

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(30, 14, 10)), (0.5, QColor(90, 40, 16)),
                                               (0.8, QColor(200, 110, 40)), (1, QColor(240, 170, 80))], h))
        sun = QRadialGradient(QPointF(w * 0.3, h * 0.72), h * 0.55)
        sun.setColorAt(0, QColor(255, 220, 150, 170)); sun.setColorAt(1, QColor(0, 0, 0, 0))
        q.fillRect(QRectF(0, 0, w, h), sun)
        rnd = random.Random(3)
        for layer, (base, col) in enumerate(((0.78, QColor(120, 50, 24, 180)), (0.86, QColor(70, 26, 14, 230)),
                                             (0.95, QColor(36, 14, 8)))):
            _ridge(q, w, h, h * base, 30 * u, 40 + layer, col)
            for i in range(14 - layer * 3):
                x = rnd.random() * w
                y = h * base - rnd.uniform(0, 20) * u
                r = rnd.uniform(40, 90) * u * (1 + layer * 0.4)
                q.setBrush(col)
                q.drawRect(QRectF(x - r * 0.06, y - r * 1.2, r * 0.12, r * 1.4))
                for _ in range(6):
                    q.drawEllipse(QPointF(x + rnd.gauss(0, r * 0.35), y - r * 1.25 + rnd.gauss(0, r * 0.25)),
                                  r * rnd.uniform(0.3, 0.5), r * rnd.uniform(0.25, 0.4))

    def _leaf(self, kind):
        def draw(q, s):
            c = s / 2
            path = QPainterPath()
            pts = 5 if kind != 3 else 1
            if pts == 1:   # a simple oval leaf
                path.moveTo(c, s * 0.08)
                path.cubicTo(QPointF(s * 0.9, s * 0.3), QPointF(s * 0.8, s * 0.8), QPointF(c, s * 0.95))
                path.cubicTo(QPointF(s * 0.2, s * 0.8), QPointF(s * 0.1, s * 0.3), QPointF(c, s * 0.08))
            else:          # a lobed leaf
                n = pts * 2
                ring = []
                for i in range(n):
                    a = -math.pi / 2 + i * TAU / n
                    r = s * (0.45 if i % 2 == 0 else 0.3)
                    ring.append(QPointF(c + math.cos(a) * r, c + math.sin(a) * r))
                path.moveTo((ring[0] + ring[1]) / 2)
                for i in range(n):
                    a, b = ring[(i + 1) % n], ring[(i + 2) % n]
                    path.quadTo(a, (a + b) / 2)
                path.closeSubpath()
            tones = (("#ffb347", "#d2491b"), ("#ff7b3a", "#9e1f10"), ("#ffd166", "#e08a1e"), ("#e2a24a", "#8a4a1a"))[kind]
            g = QLinearGradient(0, 0, s, s)
            g.setColorAt(0, QColor(tones[0])); g.setColorAt(1, QColor(tones[1]))
            q.setPen(QPen(QColor(90, 30, 10, 160), s * 0.02)); q.setBrush(g); q.drawPath(path)
            q.drawLine(QPointF(c, c), QPointF(c, s * 0.98))
        return _sprite(("leaf", kind), 64, draw)

    def _fall(self, p, w, h, t, u, items, alpha):
        base = p.opacity()
        for (x, y, size, speed, ph, rot, flip, kind) in items:
            yy = (y + t * speed) % 1.12 - 0.06
            xx = (x + 0.05 * math.sin(t * 0.5 + ph) + t * 0.01) % 1.0
            _put(p, self._leaf(kind), xx * w, yy * h, size * u, alpha * base,
                 angle=(math.sin(t * 0.9 + ph) * rot + ph * 40), flip=math.cos(t * flip + ph))
        p.setOpacity(base)

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        self._fall(p, w, h, t, u, self.leaves, 0.9)

    def front(self, p, w, h, t, u):
        self._fall(p, w, h, t, u, self.near, 0.5)


class Fireflies(Scene):
    key, name, blurb = "fireflies", "Fireflies", "A quiet forest at night"
    accent = QColor(210, 255, 120)
    light = "#b6ff3b"
    art_alpha = 0.12
    particles = False
    live = True

    def __init__(self):
        super().__init__()
        rnd = random.Random(21)
        self.flies = [(rnd.random(), rnd.uniform(0.35, 0.95), rnd.uniform(0, TAU), rnd.uniform(0.6, 1.4),
                       rnd.uniform(0.6, 1.0)) for _ in range(60)]

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(2, 8, 12)), (0.6, QColor(6, 22, 20)),
                                               (1, QColor(2, 10, 8))], h))
        moon = QRadialGradient(QPointF(w * 0.72, h * 0.18), h * 0.35)
        moon.setColorAt(0, QColor(200, 230, 200, 70)); moon.setColorAt(1, QColor(0, 0, 0, 0))
        q.fillRect(QRectF(0, 0, w, h), moon)
        q.setPen(Qt.NoPen); q.setBrush(QColor(235, 245, 225, 230))
        q.drawEllipse(QPointF(w * 0.72, h * 0.18), 40 * u, 40 * u)
        _stars(q, w, h, int(160 * w / 1920), 11, 0, 0.4)
        rnd = random.Random(5)
        for layer, col in enumerate((QColor(14, 36, 32), QColor(8, 24, 22), QColor(3, 12, 10))):
            base = h * (0.72 + layer * 0.1)
            _ridge(q, w, h, base, 20 * u, 60 + layer, col)
            for i in range(26 - layer * 6):
                x = rnd.random() * w
                hh = rnd.uniform(260, 460) * u * (1 + layer * 0.35)
                _pine(q, x, base + 10 * u, hh, col)
        # grass tufts along the bottom
        q.setPen(QPen(QColor(2, 10, 8), 2 * u))
        for i in range(int(400 * w / 1920)):
            x = rnd.random() * w
            q.drawLine(QPointF(x, h), QPointF(x + rnd.uniform(-8, 8) * u, h - rnd.uniform(12, 40) * u))

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        base = p.opacity()
        p.save()
        p.setCompositionMode(ADD)
        warm = glow(QColor(220, 255, 120, 255), 32, 0.12)
        for i, (x, y, ph, sp, size) in enumerate(self.flies):
            xx = (x + 0.06 * math.sin(t * 0.21 * sp + ph) + 0.03 * math.sin(t * 0.53 * sp + ph * 2)) % 1.0
            yy = y + 0.04 * math.sin(t * 0.33 * sp + ph * 1.5) + 0.02 * math.sin(t * 0.9 + ph)
            blink = max(0.0, math.sin(t * 1.1 * sp + ph * 3)) ** 3
            a = 0.08 + 0.92 * blink
            _put(p, warm, xx * w, yy * h, (26 + 28 * blink) * size * u, a * base)
        p.restore()
        p.setOpacity(base)


class DeepSea(Scene):
    key, name, blurb = "deepsea", "Deep sea", "Light rays and rising bubbles"
    accent = QColor(70, 200, 255)
    light = "#1fb6ff"
    art_alpha = 0.12
    particles = False
    live = True

    def __init__(self):
        super().__init__()
        rnd = random.Random(31)
        self.bubbles = [(rnd.random(), rnd.random(), rnd.uniform(4, 14), rnd.uniform(0.03, 0.08), rnd.uniform(0, TAU))
                        for _ in range(40)]
        self.motes = [(rnd.random(), rnd.random(), rnd.uniform(0, TAU)) for _ in range(90)]

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(10, 80, 120)), (0.35, QColor(4, 40, 70)),
                                               (1, QColor(0, 6, 14))], h))
        _ridge(q, w, h, h * 0.9, 30 * u, 70, QColor(2, 14, 22))
        rnd = random.Random(2)
        q.setBrush(Qt.NoBrush)
        for i in range(18):   # swaying kelp, drawn still here
            x = rnd.random() * w
            hh = rnd.uniform(150, 380) * u
            path = QPainterPath(QPointF(x, h))
            for k in range(1, 9):
                path.lineTo(x + math.sin(k * 0.9 + i) * 14 * u, h - hh * k / 8)
            q.setPen(QPen(QColor(4, 28, 30, 230), rnd.uniform(5, 10) * u, Qt.SolidLine, Qt.RoundCap))
            q.drawPath(path)

    def _rays(self, q, w, h, t):
        q.setCompositionMode(ADD)
        for i in range(7):
            x = w * (0.08 + i * 0.14) + math.sin(t * 0.2 + i) * w * 0.03
            spread = w * (0.05 + 0.03 * math.sin(t * 0.3 + i * 2))
            a = int(28 + 22 * math.sin(t * 0.45 + i * 1.7))
            g = QLinearGradient(0, 0, 0, h)
            g.setColorAt(0, QColor(140, 230, 255, a)); g.setColorAt(1, QColor(140, 230, 255, 0))
            path = QPainterPath(QPointF(x - spread * 0.3, 0))
            path.lineTo(x + spread * 0.3, 0)
            path.lineTo(x + spread * 2.2 + w * 0.08, h)
            path.lineTo(x - spread * 0.6 + w * 0.08, h)
            path.closeSubpath()
            q.fillPath(path, g)
        # rippling surface light
        for i in range(12):
            x = (i / 12 + math.sin(t * 0.15 + i) * 0.02) * w
            g = QRadialGradient(QPointF(x, 0), w * 0.06)
            g.setColorAt(0, QColor(180, 240, 255, int(40 + 30 * math.sin(t + i * 2)))); g.setColorAt(1, QColor(0, 0, 0, 0))
            q.fillRect(QRectF(x - w * 0.06, 0, w * 0.12, h * 0.12), g)

    def _bubble(self):
        def draw(q, s):
            q.setPen(QPen(QColor(200, 240, 255, 200), s * 0.06)); q.setBrush(QColor(160, 220, 255, 30))
            q.drawEllipse(QRectF(s * 0.06, s * 0.06, s * 0.88, s * 0.88))
            q.setPen(Qt.NoPen); q.setBrush(QColor(255, 255, 255, 210))
            q.drawEllipse(QPointF(s * 0.34, s * 0.32), s * 0.1, s * 0.07)
        return _sprite("bubble", 48, draw)

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        p.save()
        p.setCompositionMode(ADD)
        p.drawImage(QRectF(0, 0, w, h), self.soft_layer(w, h, t, self._rays))
        p.restore()
        base = p.opacity()
        p.setPen(Qt.NoPen)
        for (x, y, ph) in self.motes:
            xx = (x + 0.01 * math.sin(t * 0.3 + ph) - t * 0.002) % 1.0
            yy = (y + 0.01 * math.sin(t * 0.2 + ph * 2)) % 1.0
            p.setBrush(QColor(170, 230, 255, int(60 + 50 * math.sin(t + ph))))
            p.drawEllipse(QPointF(xx * w, yy * h), 1.4 * u, 1.4 * u)
        pm = self._bubble()
        for (x, y, size, speed, ph) in self.bubbles:
            yy = 1.05 - ((y + t * speed) % 1.1)
            xx = x + 0.012 * math.sin(t * 2 + ph)
            _put(p, pm, xx * w, yy * h, size * 2 * u, 0.7 * base)
        p.setOpacity(base)


# ------------------------------------------------------------- space and city
class Nebula(Scene):
    key, name, blurb = "nebula", "Nebula", "Drifting through deep space"
    accent = QColor(190, 120, 255)
    light = "#9b5cff"
    art_alpha = 0.14
    particles = False
    live = True

    def __init__(self):
        super().__init__()
        rnd = random.Random(44)
        self.stars = [(rnd.random(), rnd.random(), rnd.choice((0.4, 0.6, 1.0)), rnd.uniform(0, TAU)) for _ in range(260)]
        self._cloud = None

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(4, 2, 12)), (1, QColor(2, 4, 10))], h))

    def cloud(self):
        if self._cloud is None:
            s = 512
            img = QImage(s, s, QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            q = QPainter(img)
            q.setRenderHint(QPainter.Antialiasing)
            q.setCompositionMode(ADD)
            rnd = random.Random(8)
            cols = [QColor(255, 60, 170), QColor(90, 120, 255), QColor(60, 220, 255), QColor(170, 80, 255)]
            for i in range(220):
                ang, rad = rnd.uniform(0, TAU), abs(rnd.gauss(0, 0.2))
                x, y = s / 2 + math.cos(ang) * rad * s * 1.1, s / 2 + math.sin(ang) * rad * s * 0.55
                r = rnd.uniform(0.03, 0.12) * s
                c = QColor(cols[(i // 11) % len(cols)])
                c.setAlpha(rnd.randint(6, 16))
                g = QRadialGradient(QPointF(x, y), r)
                g.setColorAt(0, c); g.setColorAt(1, QColor(0, 0, 0, 0))
                q.setPen(Qt.NoPen); q.setBrush(g)
                q.drawEllipse(QPointF(x, y), r, r)
            q.end()
            self._cloud = QPixmap.fromImage(img)
        return self._cloud

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        base = p.opacity()
        p.save()
        p.setCompositionMode(ADD)
        cl = self.cloud()
        for i, (cx, cy, sc, sp) in enumerate(((0.65, 0.4, 1.5, 0.004), (0.25, 0.65, 1.1, -0.006), (0.8, 0.8, 0.9, 0.008))):
            p.save()
            p.translate(cx * w + math.sin(t * 0.05 + i) * 30 * u, cy * h)
            p.rotate(t * sp * 57)
            s = w * 0.55 * sc
            p.setOpacity(base * (0.85 - i * 0.15))
            p.drawPixmap(QRectF(-s / 2, -s / 2, s, s), cl, QRectF(cl.rect()))
            p.restore()
        p.restore()
        p.setPen(Qt.NoPen)
        for (x, y, depth, ph) in self.stars:
            xx = (x - t * 0.004 * depth) % 1.0
            a = (0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * (0.8 + depth) + ph))) * depth
            p.setBrush(QColor(255, 255, 255, int(255 * min(1, a))))
            r = (0.6 + depth * 1.1) * u
            p.drawEllipse(QPointF(xx * w, y * h), r, r)
        # a shooting star every few seconds
        cyc = t % 9.0
        if cyc < 0.9:
            k = cyc / 0.9
            seed = int(t // 9.0)
            rnd = random.Random(seed)
            x0, y0 = rnd.uniform(0.3, 0.9) * w, rnd.uniform(0.05, 0.35) * h
            x1, y1 = x0 - 320 * u * k, y0 + 140 * u * k
            g = QLinearGradient(QPointF(x1, y1), QPointF(x1 + 160 * u, y1 - 70 * u))
            g.setColorAt(0, QColor(255, 255, 255, int(230 * (1 - k)))); g.setColorAt(1, QColor(255, 255, 255, 0))
            p.setPen(QPen(g, 2.2 * u, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x1, y1), QPointF(x1 + 160 * u, y1 - 70 * u))
        p.setOpacity(base)


class NeonRain(Scene):
    key, name, blurb = "neonrain", "Neon rain", "A rainy city at night"
    accent = QColor(255, 70, 200)
    light = "#ff2bd6"
    art_alpha = 0.12
    particles = False
    live = True

    def __init__(self):
        super().__init__()
        rnd = random.Random(52)
        self.drops = [(rnd.random(), rnd.random(), rnd.uniform(0.9, 1.5), rnd.uniform(0.25, 0.6)) for _ in range(240)]
        self.near = [(rnd.random(), rnd.random(), rnd.uniform(1.6, 2.4)) for _ in range(14)]
        self.splashes = [(rnd.random(), rnd.uniform(0, 1)) for _ in range(30)]

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(8, 4, 20)), (0.6, QColor(30, 10, 50)),
                                               (1, QColor(10, 6, 20))], h))
        rnd = random.Random(17)
        q.setCompositionMode(ADD)
        for i in range(60):   # far city lights, out of focus
            col = QColor(rnd.choice(("#ff3cac", "#2bd2ff", "#ffb13b", "#7a5cff", "#3bffa8")))
            col.setAlpha(rnd.randint(30, 80))
            _put(q, glow(col, 32), rnd.random() * w, rnd.uniform(0.3, 0.75) * h, rnd.uniform(40, 120) * u, 1.0)
        q.setOpacity(1.0)
        q.setCompositionMode(QPainter.CompositionMode_SourceOver)
        for layer, (col, top, bottom) in enumerate(((QColor(38, 18, 64), 0.32, 0.62), (QColor(12, 6, 24), 0.16, 0.42))):
            if layer == 1:   # haze and neon glow between the far and near buildings
                hz = QLinearGradient(0, h * 0.35, 0, h)
                hz.setColorAt(0, QColor(255, 60, 200, 0)); hz.setColorAt(0.6, QColor(140, 60, 255, 70))
                hz.setColorAt(1, QColor(255, 60, 200, 40))
                q.fillRect(QRectF(0, h * 0.35, w, h * 0.65), hz)
                q.setCompositionMode(ADD)
                for i in range(18):
                    col2 = QColor(rnd.choice(("#ff3cac", "#2bd2ff", "#7a5cff")))
                    col2.setAlpha(rnd.randint(50, 110))
                    _put(q, glow(col2, 32), rnd.random() * w, rnd.uniform(0.5, 0.8) * h, rnd.uniform(80, 200) * u, 1.0)
                q.setOpacity(1.0)
                q.setCompositionMode(QPainter.CompositionMode_SourceOver)
            x = 0.0
            while x < w:
                bw = rnd.uniform(60, 150) * u
                bh = rnd.uniform(top, bottom) * h
                q.setPen(Qt.NoPen); q.setBrush(col)
                q.drawRect(QRectF(x, h - bh, bw, bh))
                if rnd.random() < 0.22:   # a neon strip on the roof edge
                    nc = QColor(rnd.choice(("#ff3cac", "#2bd2ff", "#ffb13b")))
                    q.setPen(QPen(nc, 2 * u)); q.drawLine(QPointF(x + 2 * u, h - bh), QPointF(x + bw - 2 * u, h - bh))
                    nc.setAlpha(60); q.setPen(QPen(nc, 8 * u)); q.drawLine(QPointF(x + 2 * u, h - bh), QPointF(x + bw - 2 * u, h - bh))
                    q.setPen(Qt.NoPen)
                for _ in range(int(bw * bh / (900 * u * u) * 0.22)):   # lit windows
                    wx, wy = x + rnd.uniform(6, bw - 10) * 1, h - bh + rnd.uniform(10, bh - 10)
                    wc = QColor(rnd.choice(("#ffd27a", "#8fe9ff", "#ff9be4")))
                    wc.setAlpha(rnd.randint(60, 160))
                    q.setBrush(wc)
                    q.drawRect(QRectF(wx, wy, 5 * u, 7 * u))
                x += bw + rnd.uniform(0, 12) * u
        # wet street reflecting the neon
        g = QLinearGradient(0, h * 0.9, 0, h)
        g.setColorAt(0, QColor(255, 60, 200, 0)); g.setColorAt(1, QColor(80, 40, 160, 120))
        q.fillRect(QRectF(0, h * 0.9, w, h * 0.1), g)

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        base = p.opacity()
        slant = 0.18
        p.setPen(Qt.NoPen)
        for (x, y, sp, a) in self.drops:
            yy = (y + t * sp) % 1.0
            xx = (x + yy * slant * 0.3) % 1.0
            L = 26 * u * sp
            g = QLinearGradient(QPointF(xx * w, yy * h), QPointF(xx * w - L * slant, yy * h - L))
            g.setColorAt(0, QColor(200, 210, 255, int(150 * a))); g.setColorAt(1, QColor(200, 210, 255, 0))
            p.setPen(QPen(g, 1.3 * u))
            p.drawLine(QPointF(xx * w, yy * h), QPointF(xx * w - L * slant, yy * h - L))
        p.setPen(Qt.NoPen)
        for (x, ph) in self.splashes:   # little rings where drops hit the street
            k = (t * 1.3 + ph) % 1.0
            p.setPen(QPen(QColor(200, 200, 255, int(120 * (1 - k))), 1.2 * u))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(x * w, h * 0.965), 14 * u * k, 4 * u * k)
        p.setOpacity(base)

    def front(self, p, w, h, t, u):
        for (x, y, sp) in self.near:
            yy = (y + t * sp * 0.9) % 1.0
            L = 90 * u
            g = QLinearGradient(QPointF(x * w, yy * h), QPointF(x * w - L * 0.18, yy * h - L))
            g.setColorAt(0, QColor(220, 225, 255, 70)); g.setColorAt(1, QColor(220, 225, 255, 0))
            p.setPen(QPen(g, 3 * u, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x * w, yy * h), QPointF(x * w - L * 0.18, yy * h - L))


class Synthwave(Scene):
    key, name, blurb = "synthwave", "Sunset drive", "A glowing grid toward the sun"
    accent = QColor(255, 90, 180)
    light = "#ff3d9a"
    art_alpha = 0.12
    particles = False
    live = True

    def build(self, q, w, h, u):
        hz = h * 0.62
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(14, 4, 34)), (0.4, QColor(60, 10, 80)),
                                               (0.62, QColor(255, 80, 140)), (0.621, QColor(18, 4, 30)),
                                               (1, QColor(8, 2, 18))], h))
        _stars(q, w, h, int(120 * w / 1920), 13, 0, 0.4)
        # the striped sun
        r = h * 0.2
        sun = QPainterPath()
        sun.addEllipse(QPointF(w * 0.6, hz - r * 0.55), r, r)
        cut = QPainterPath()
        for i in range(6):
            yy = hz - r * 0.55 + r * (0.05 + i * 0.16)
            cut.addRect(QRectF(0, yy, w, r * 0.03 + i * r * 0.018))
        sun = sun.subtracted(cut)
        g = QLinearGradient(0, hz - r * 1.55, 0, hz + r * 0.45)
        g.setColorAt(0, QColor(255, 230, 120)); g.setColorAt(1, QColor(255, 60, 160))
        halo = QRadialGradient(QPointF(w * 0.6, hz - r * 0.55), r * 2.2)
        halo.setColorAt(0, QColor(255, 100, 170, 110)); halo.setColorAt(1, QColor(0, 0, 0, 0))
        q.fillRect(QRectF(0, 0, w, hz), halo)
        q.save(); q.setClipRect(QRectF(0, 0, w, hz)); q.fillPath(sun, g); q.restore()
        mtn = _ridge(q, w, hz + 2, hz + 2, 90 * u, 77, QColor(30, 6, 50), sharp=True)
        q.setPen(QPen(QColor(255, 80, 200, 150), 1.6 * u)); q.setBrush(Qt.NoBrush)
        q.save(); q.setClipRect(QRectF(0, 0, w, hz)); q.drawPath(mtn); q.restore()

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        hz = h * 0.62
        vx = w * 0.6
        p.save()
        p.setClipRect(QRectF(0, hz, w, h - hz))
        p.setCompositionMode(ADD)
        pen = QPen(QColor(255, 60, 200, 150), 1.6 * u)
        p.setPen(pen)
        for i in range(-22, 23):   # lines running to the horizon
            p.drawLine(QPointF(vx + i * w * 0.012, hz), QPointF(vx + i * w * 0.14, h))
        speed = 0.35
        for i in range(16):        # lines coming toward you
            z = ((i + (t * speed) % 1.0) / 16)
            y = hz + (h - hz) * z ** 2.4
            a = int(40 + 180 * z)
            p.setPen(QPen(QColor(255, 80, 210, a), (0.8 + 2 * z) * u))
            p.drawLine(QPointF(0, y), QPointF(w, y))
        g = QLinearGradient(0, hz, 0, hz + h * 0.08)
        g.setColorAt(0, QColor(255, 80, 180, 90)); g.setColorAt(1, QColor(255, 80, 180, 0))
        p.fillRect(QRectF(0, hz, w, h * 0.08), g)
        p.restore()


class Ember(Scene):
    key, name, blurb = "ember", "Ember", "Slow glowing shapes and sparks"
    accent = QColor(255, 120, 60)
    light = "#ff5a1e"
    art_alpha = 0.14
    particles = False
    live = True

    def __init__(self):
        super().__init__()
        rnd = random.Random(61)
        self.blobs = [(rnd.uniform(0.1, 0.9), rnd.uniform(0.1, 0.9), rnd.uniform(0.15, 0.3), rnd.uniform(0.05, 0.12),
                       rnd.uniform(0, TAU), QColor(rnd.choice(("#ff5a1e", "#ff2d6f", "#ffb02e", "#c22dff"))))
                      for _ in range(8)]
        self.sparks = [(rnd.random(), rnd.random(), rnd.uniform(0.04, 0.1), rnd.uniform(0, TAU)) for _ in range(70)]

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(12, 4, 8)), (1, QColor(30, 8, 10))], h))

    def _blobs(self, q, w, h, t):
        q.setCompositionMode(ADD)
        for (x, y, r, sp, ph, col) in self.blobs:
            cx = (x + 0.18 * math.sin(t * sp + ph)) * w
            cy = (y + 0.16 * math.cos(t * sp * 1.3 + ph * 2)) * h
            rr = r * w * (0.9 + 0.1 * math.sin(t * 0.4 + ph))
            g = QRadialGradient(QPointF(cx, cy), rr)
            c0 = QColor(col); c0.setAlpha(110)
            g.setColorAt(0, c0); g.setColorAt(1, QColor(0, 0, 0, 0))
            q.setPen(Qt.NoPen); q.setBrush(g)
            q.drawEllipse(QPointF(cx, cy), rr, rr)

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        p.save()
        p.setCompositionMode(ADD)
        p.drawImage(QRectF(0, 0, w, h), self.soft_layer(w, h, t, self._blobs, scale=6))
        base = p.opacity()
        spark = glow(QColor(255, 170, 80, 255), 16, 0.15)
        for (x, y, sp, ph) in self.sparks:
            yy = 1.05 - ((y + t * sp) % 1.1)
            xx = x + 0.02 * math.sin(t * 1.5 + ph)
            fl = 0.5 + 0.5 * math.sin(t * 7 + ph * 5)
            _put(p, spark, xx * w, yy * h, (8 + 6 * fl) * u, base * (0.3 + 0.6 * fl) * min(1.0, yy * 1.5))
        p.restore()


class Spooky(Scene):
    key, name, blurb = "spooky", "Moonlit fog", "Big moon, drifting fog"
    accent = QColor(140, 255, 200)
    light = "#7cffc4"
    art_alpha = 0.12
    particles = False
    live = True

    def __init__(self):
        super().__init__()
        rnd = random.Random(71)
        self.wisps = [(rnd.random(), rnd.uniform(0.55, 0.9), rnd.uniform(0, TAU)) for _ in range(9)]

    def build(self, q, w, h, u):
        q.fillRect(QRectF(0, 0, w, h), _vgrad([(0, QColor(6, 10, 22)), (0.6, QColor(20, 30, 46)),
                                               (1, QColor(8, 12, 18))], h))
        halo = QRadialGradient(QPointF(w * 0.7, h * 0.3), h * 0.55)
        halo.setColorAt(0, QColor(200, 230, 220, 90)); halo.setColorAt(1, QColor(0, 0, 0, 0))
        q.fillRect(QRectF(0, 0, w, h), halo)
        r = h * 0.17
        g = QRadialGradient(QPointF(w * 0.7 - r * 0.3, h * 0.3 - r * 0.3), r * 1.4)
        g.setColorAt(0, QColor(250, 250, 235)); g.setColorAt(1, QColor(200, 210, 200))
        q.setPen(Qt.NoPen); q.setBrush(g); q.drawEllipse(QPointF(w * 0.7, h * 0.3), r, r)
        rnd = random.Random(4)
        for _ in range(9):   # soft craters
            a, d = rnd.uniform(0, TAU), rnd.uniform(0, r * 0.7)
            q.setBrush(QColor(170, 180, 170, 50))
            q.drawEllipse(QPointF(w * 0.7 + math.cos(a) * d, h * 0.3 + math.sin(a) * d), r * rnd.uniform(0.06, 0.16),
                          r * rnd.uniform(0.06, 0.16))
        _ridge(q, w, h, h * 0.8, 40 * u, 80, QColor(14, 20, 30))
        _ridge(q, w, h, h * 0.9, 30 * u, 81, QColor(6, 8, 12))
        # a bare tree on the hill

        def limb(x, y, ang, length, width, depth):
            if depth == 0:
                return
            x2, y2 = x + math.cos(ang) * length, y + math.sin(ang) * length
            q.setPen(QPen(QColor(6, 8, 12), width, Qt.SolidLine, Qt.RoundCap))
            q.drawLine(QPointF(x, y), QPointF(x2, y2))
            for _ in range(2):
                limb(x2, y2, ang + rnd.uniform(-0.7, 0.7), length * 0.7, width * 0.62, depth - 1)
        limb(w * 0.2, h * 0.86, -math.pi / 2, 150 * u, 22 * u, 7)
        # a small house with one warm window
        q.setPen(Qt.NoPen); q.setBrush(QColor(6, 8, 12))
        hx, hy = w * 0.84, h * 0.83
        q.drawRect(QRectF(hx, hy - 60 * u, 90 * u, 60 * u))
        roof = QPainterPath(QPointF(hx - 10 * u, hy - 58 * u)); roof.lineTo(hx + 45 * u, hy - 100 * u)
        roof.lineTo(hx + 100 * u, hy - 58 * u); roof.closeSubpath(); q.drawPath(roof)
        q.setBrush(QColor(255, 190, 90)); q.drawRect(QRectF(hx + 54 * u, hy - 44 * u, 18 * u, 18 * u))
        wg = QRadialGradient(QPointF(hx + 63 * u, hy - 35 * u), 60 * u)
        wg.setColorAt(0, QColor(255, 180, 80, 90)); wg.setColorAt(1, QColor(0, 0, 0, 0))
        q.fillRect(QRectF(hx, hy - 100 * u, 130 * u, 130 * u), wg)

    def _fog(self, q, w, h, t):
        for i in range(10):
            x = ((i / 10 + t * (0.006 + i % 3 * 0.003)) % 1.3 - 0.15) * w
            y = h * (0.72 + (i % 4) * 0.07)
            g = QRadialGradient(QPointF(x, y), w * 0.22)
            g.setColorAt(0, QColor(170, 200, 210, 70)); g.setColorAt(1, QColor(170, 200, 210, 0))
            q.setPen(Qt.NoPen); q.setBrush(g)
            q.drawEllipse(QPointF(x, y), w * 0.22, h * 0.1)

    def back(self, p, w, h, t, u):
        p.drawPixmap(0, 0, self.static(w, h))
        base = p.opacity()
        p.save()
        p.setCompositionMode(ADD)
        wisp = glow(QColor(120, 255, 200, 255), 24, 0.15)
        for (x, y, ph) in self.wisps:
            xx = (x + 0.05 * math.sin(t * 0.2 + ph)) % 1.0
            yy = y + 0.02 * math.sin(t * 0.7 + ph)
            _put(p, wisp, xx * w, yy * h, (20 + 8 * math.sin(t * 2 + ph)) * u, base * 0.7)
        p.restore()
        p.setOpacity(base)
        # bats crossing the moon now and then
        cyc = t % 14.0
        if cyc < 6:
            k = cyc / 6
            p.setPen(Qt.NoPen); p.setBrush(QColor(4, 6, 10))
            for j in range(3):
                bx = w * (1.05 - k * 1.2) + j * 60 * u
                by = h * (0.32 + 0.05 * math.sin(k * 9 + j)) + j * 22 * u
                flap = math.sin(t * 14 + j) * 0.6
                s = (14 - j * 2) * u
                path = QPainterPath(QPointF(bx, by))
                path.quadTo(QPointF(bx - s, by - s * flap - s * 0.3), QPointF(bx - s * 2, by - s * flap * 0.4))
                path.quadTo(QPointF(bx - s, by + s * 0.1), QPointF(bx, by + s * 0.25))
                path.quadTo(QPointF(bx + s, by + s * 0.1), QPointF(bx + s * 2, by - s * flap * 0.4))
                path.quadTo(QPointF(bx + s, by - s * flap - s * 0.3), QPointF(bx, by))
                p.drawPath(path)
        p.drawImage(QRectF(0, 0, w, h), self.soft_layer(w, h, t, self._fog, scale=5))


# ------------------------------------------------------------- list
SCENES = [Midnight(), Christmas(), Aurora(), Sakura(), Autumn(), Fireflies(), DeepSea(), Nebula(), NeonRain(),
          Synthwave(), Ember(), Spooky()]
BY_KEY = {s.key: s for s in SCENES}


def seasonal(today: date | None = None) -> str:
    """The theme for the time of year."""
    d = today or date.today()
    if d.month == 12 or (d.month == 1 and d.day <= 6):
        return "christmas"
    if d.month == 10:
        return "spooky"
    if d.month in (9, 11):
        return "autumn"
    if d.month in (3, 4, 5):
        return "sakura"
    if d.month in (6, 7, 8):
        return "synthwave"
    return "aurora"


def get(key: str) -> Scene:
    if key == "seasonal":
        key = seasonal()
    return BY_KEY.get(key, SCENES[0])


def choices() -> list[tuple[str, str, str]]:
    """(key, name, blurb) for the picker, with Seasonal first."""
    now = BY_KEY[seasonal()].name
    return [("seasonal", "Seasonal", f"Changes with the time of year (now {now})")] + \
        [(s.key, s.name, s.blurb) for s in SCENES]
