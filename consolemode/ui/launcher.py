"""The PS-button launcher: a full-screen, console-style home screen.

Drawing lives in LauncherView (no window), so it can render to a test image.
LauncherWindow hosts it, ideally on the GPU with vsync so motion stays fluid.
"""
from __future__ import annotations

import logging
import math
import time
from collections import OrderedDict
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QFileIconProvider, QWidget
from PySide6.QtCore import QFileInfo

from ..games import Item
from . import theme as T
from . import themes as TH
from .anim import Spring, Tween, clamp, ease_out_cubic, ease_out_expo, ease_in_out_sine, lerp

log = logging.getLogger(__name__)

TILE = 168          # base tile size at 1080p
RAIL = 104          # sidebar width when folded
RAIL_OPEN = 300     # sidebar width when you move into it
SEL_SCALE = 1.26
GAP = 22


class _Cache(OrderedDict):
    def __init__(self, limit):
        super().__init__()
        self.limit = limit

    def put(self, k, v):
        self[k] = v
        self.move_to_end(k)
        while len(self) > self.limit:
            self.popitem(last=False)


class LauncherView:
    def __init__(self):
        self.tabs: list[tuple[str, list[Item]]] = []
        self.tab = 0
        self.sel = [0, 0, 0]
        self.user_name = ""
        self.battery = "unknown"
        self.status = ""            # e.g. "Desktop controls paused"
        self.loading = False
        self.loading_t0 = 0.0
        self.version = ""
        self.back_label = ""        # "Back to Netflix" when home opens over an app
        self.w, self.h = 1920, 1080
        self.dpr = 1.0
        # motion
        self.scroll = Spring(0, 220, 1.0)
        self.tab_x = Spring(0, 300, 0.82)
        self.tab_w = Spring(60, 300, 0.82)
        self.scales: list[Spring] = []
        self.ring = Spring(0, 320, 0.78)       # ring 'pop' when selection lands
        self.intro = Tween(0.62, ease_out_expo)
        self.outro = Tween(0.2, ease_out_cubic)
        self.closing = False
        self.launching = Tween(0.42, ease_out_cubic)
        self.launch_item: Item | None = None
        self.label_t = Tween(0.34, ease_out_cubic)
        self.row_swap = Tween(0.38, ease_out_expo)
        self.row_dir = 1
        self.bg_fade = Tween(0.55, ease_in_out_sine)
        self.bg_cur = None
        self.bg_prev = None
        self.hold = Spring(0, 400, 1.0)      # hold-to-confirm progress on a tile
        self.hold_active = False
        self.hold_t0 = 0.0
        self.time = 0.0
        self.backdrop: QPixmap | None = None  # blurred snapshot of the desktop
        self.snapshot: QPixmap | None = None  # sharp snapshot, for the fade in/out
        self.tiles = _Cache(80)
        self.bgs = _Cache(6)
        self.icons = QFileIconProvider()
        self.brand_first = True     # use each brand's own icon before the Windows one
        # live theme behind everything, with a soft cross-fade when it changes
        self.scene = TH.get("midnight")
        self.scene_prev = None
        self.scene_fade = Tween(1.1, ease_in_out_sine)
        # the theme picker (a sheet that slides up from the bottom)
        self.picker = None                       # {"keys": [...], "sel": i, "orig": key, "applied": key}
        self.picker_show = Spring(0, 260, 0.9)
        self.picker_x = Spring(0, 260, 0.86)
        self.picker_scales: list[Spring] = []
        self.thumbs: dict = {}
        # a one-time tip card (title, lines) shown over the home screen
        self.notice = None
        self.notice_t = Tween(0.45, ease_out_expo)
        # sidebar
        self.focus = "row"                      # "row" or "rail"
        self.rail = Spring(0, 260, 0.9)         # 0 folded .. 1 open
        self.rail_y = Spring(0, 320, 0.85)      # highlight position in the sidebar
        # extra polish
        self.shine = Tween(0.9, ease_in_out_sine)
        self.ripple = Tween(0.6, ease_out_cubic)
        self.parallax = Spring(0, 60, 1.0)
        self.accent = QColor(255, 255, 255)
        self.accent_s = [Spring(255, 90, 1.0), Spring(255, 90, 1.0), Spring(255, 90, 1.0)]
        import random
        rnd = random.Random(5)
        self.particles = [(rnd.random(), rnd.random(), rnd.uniform(0.4, 1.6), rnd.uniform(0.004, 0.018),
                           rnd.uniform(0.15, 0.6), rnd.random() * 6.28) for _ in range(46)]

    # ------------------------------------------------------------- data
    def set_tabs(self, tabs):
        self.tabs = tabs
        self.sel = [min(s, max(0, len(t[1]) - 1)) for s, t in zip(self.sel + [0] * 3, tabs)]
        self._reset_row(snap=True)

    def items(self) -> list[Item]:
        return self.tabs[self.tab][1] if self.tabs else []

    def current(self) -> Item | None:
        it = self.items()
        return it[self.sel[self.tab]] if it else None

    def u(self) -> float:
        return self.h / 1080.0

    def left(self, u: float) -> float:
        return (RAIL + 72) * u

    # ------------------------------------------------------------ input
    def move(self, dx: int) -> bool:
        it = self.items()
        if not it:
            return False
        new = max(0, min(len(it) - 1, self.sel[self.tab] + dx))
        if new == self.sel[self.tab]:
            self.ring.velocity += 6 * dx  # tiny bump at the end of the row
            self.scroll.velocity += 90 * dx
            return False
        self.sel[self.tab] = new
        self._targets()
        self.label_t.start()
        self.shine.start()
        self.ring.snap(0.0); self.ring.set(1.0)
        self.cancel_hold()
        self._bg_changed()
        return True

    def switch_tab(self, d: int) -> bool:
        if not self.tabs:
            return False
        new = max(0, min(len(self.tabs) - 1, self.tab + d))
        if new == self.tab:
            return False
        self.row_dir = 1 if new > self.tab else -1
        self.tab = new
        self.cancel_hold()
        self._reset_row(snap=False)
        return True

    def enter_rail(self):
        self.focus = "rail"
        self.rail.set(1.0)
        self.cancel_hold()

    def leave_rail(self):
        self.focus = "row"
        self.rail.set(0.0)
        self.label_t.start()
        self.ring.snap(0.0); self.ring.set(1.0)

    def press_fx(self):
        """Visual answer to pressing Cross on a tile."""
        self.ripple.start()
        self.ring.velocity -= 8

    def start_hold(self):
        self.hold_active = True
        self.hold_t0 = self.time
        self.hold.snap(0)

    def cancel_hold(self):
        self.hold_active = False
        self.hold.set(0)

    def hold_fraction(self, need: float = 1.1) -> float:
        return clamp((self.time - self.hold_t0) / need) if self.hold_active else 0.0

    def open(self, snapshot: QPixmap | None):
        self.closing = False
        self.focus = "row"
        self.rail.snap(0.0)
        self.launch_item = None
        self.launching.t = self.launching.duration
        self.loading = False
        self.snapshot = snapshot
        self.backdrop = _blur(snapshot, self.w, self.h) if snapshot is not None else None
        self.intro.start()
        self._reset_row(snap=True)

    def close(self):
        if not self.closing:
            self.closing = True
            self.outro.start()

    def launch(self, item: Item, wait: bool = False):
        """The tile flies forward. With wait=True the screen then stays on a
        'Starting…' card until the app's window is up (like a console)."""
        self.launch_item = item
        self.launching.start()
        self.loading = wait
        self.loading_t0 = self.time

    def stop_loading(self):
        self.loading = False

    @property
    def finished_closing(self) -> bool:
        return (self.closing and not self.outro.moving) or \
            (self.launch_item is not None and not self.launching.moving and not self.loading)

    def _reset_row(self, snap: bool):
        n = len(self.items())
        self.scales = [Spring(1.0, 260, 0.9) for _ in range(n)]
        self._targets()
        if snap:
            self.scroll.snap(self.scroll.target)
            for s in self.scales:
                s.snap(s.target)
        else:
            self.scroll.snap(self.scroll.target)
            for s in self.scales:
                s.snap(s.target)
            self.row_swap.start()
        self.label_t.start()
        self.shine.start()
        self.ring.snap(0.0); self.ring.set(1.0)
        self.rail_y.set(self.tab)
        if snap:
            self.rail_y.snap(self.tab)
        self._bg_changed()

    def _targets(self):
        sel = self.sel[self.tab] if self.tabs else 0
        for i, s in enumerate(self.scales):
            s.set(SEL_SCALE if i == sel else 1.0)
        self.scroll.set(sel * (TILE + GAP))
        self.parallax.set(sel)

    def _bg_changed(self):
        self.bg_prev = self.bg_cur
        self.bg_cur = self.current()
        self.bg_fade.start()
        c = self._accent_for(self.bg_cur)
        for spring, v in zip(self.accent_s, (c.red(), c.green(), c.blue())):
            spring.set(v)

    def _accent_for(self, item):
        """A bright version of the tile's main colour, for the glow and highlights."""
        if item is None:
            return QColor(255, 255, 255)
        if "_accent" in item.extra:
            return item.extra["_accent"]
        pm = self.tiles.get((id(item), int(TILE * SEL_SCALE * self.u() * self.dpr * 1.05), item.image,
                             item.extra.get("logo"), item.extra.get("brand_logo"), "_icon" in item.extra))
        if pm is None:
            return QColor(255, 255, 255)
        c = _avg_color(pm.toImage(), QColor(255, 255, 255))
        out = QColor()
        out.setHsvF(max(0.0, c.hsvHueF()), min(0.55, c.hsvSaturationF() * 1.4 + 0.1), 1.0)
        item.extra["_accent"] = out
        return out

    # ----------------------------------------------------------- update
    def step(self, dt: float) -> None:
        dt = min(dt, 1 / 30)
        self.time += dt
        for s in (self.scroll, self.tab_x, self.tab_w, self.ring, self.hold, self.rail, self.rail_y, self.parallax,
                  self.picker_show, self.picker_x, *self.picker_scales, *self.accent_s):
            s.step(dt)
        self.accent = QColor(int(clamp(self.accent_s[0].value, 0, 255)), int(clamp(self.accent_s[1].value, 0, 255)),
                             int(clamp(self.accent_s[2].value, 0, 255)))
        for s in self.scales:
            s.step(dt)
        for t in (self.intro, self.outro, self.launching, self.label_t, self.row_swap, self.bg_fade, self.shine,
                  self.ripple, self.notice_t, self.scene_fade):
            t.step(dt)
        if self.hold_active:
            self.hold.set(self.hold_fraction())
        if self.scene_prev is not None and not self.scene_fade.moving:
            self.scene_prev = None

    # ---------------------------------------------------------- drawing
    def paint(self, p: QPainter) -> None:
        u = self.u()
        w, h = self.w, self.h
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.TextAntialiasing)

        intro = self.intro.value
        out = self.outro.value if self.closing else 0.0
        vis = intro * (1 - out)
        launch = self.launching.value if self.launch_item else 0.0

        # 1) what was on screen, so the launcher appears to grow out of the desktop
        if self.snapshot is not None and vis < 1:
            p.drawPixmap(QRectF(0, 0, w, h), self.snapshot, QRectF(self.snapshot.rect()))
        else:
            p.fillRect(QRectF(0, 0, w, h), T.BG)

        p.save()
        p.setOpacity(vis)
        zoom = lerp(1.035, 1.0, intro) + 0.012 * out
        p.translate(w / 2, h / 2); p.scale(zoom, zoom); p.translate(-w / 2, -h / 2)
        self._paint_background(p)
        if self.scene.particles:
            self._paint_particles(p, u)
        p.restore()

        pk = self.picker_show.value
        p.save()
        p.setOpacity(vis * (1 - launch) * (1 - 0.75 * clamp(pk, 0, 1)))
        p.translate(0, -60 * u * clamp(pk, 0, 1))
        self._paint_header(p, u, intro)
        self._paint_row(p, u, intro)
        if pk < 0.5:
            self._paint_hints(p, u)
        self._paint_sidebar(p, u, intro)
        p.restore()

        # the theme's light front layer (a few close snowflakes, petals or drops)
        p.save()
        p.setOpacity(vis * (1 - launch))
        self._each_scene(p, "front", u)
        p.restore()
        if pk > 0.01:
            p.save(); p.setOpacity(vis)
            self._paint_picker(p, u, clamp(pk, 0, 1.2))
            p.restore()

        if launch > 0:  # the chosen tile flies forward and the screen dims
            self._paint_launch(p, u, launch, vis)
        if self.notice:
            p.save(); p.setOpacity(vis)
            self._paint_notice(p, u)
            p.restore()

    def show_notice(self, title: str, lines: list[str]):
        self.notice = (title, lines)
        self.notice_t.start()

    def _paint_notice(self, p: QPainter, u: float) -> None:
        title, lines = self.notice
        t = self.notice_t.value
        p.fillRect(QRectF(0, 0, self.w, self.h), QColor(0, 0, 0, int(150 * t)))
        cw, ch = 720 * u, (190 + 34 * len(lines)) * u
        r = QRectF((self.w - cw) / 2, (self.h - ch) / 2 + (1 - t) * 30 * u, cw, ch)
        p.setOpacity(p.opacity() * t)
        p.setPen(Qt.NoPen); p.setBrush(QColor(20, 23, 32, 250))
        p.drawRoundedRect(r, 26 * u, 26 * u)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1)); p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 26 * u, 26 * u)
        x = r.left() + 40 * u
        p.setPen(T.TEXT); p.setFont(T.font(24 * u, 650))
        p.drawText(QPointF(x, r.top() + 58 * u), title)
        p.setFont(T.font(16 * u, 500))
        for i, line in enumerate(lines):
            p.setPen(T.TEXT if line[:2].rstrip(".").isdigit() else T.TEXT_DIM)
            p.drawText(QRectF(x, r.top() + (82 + 34 * i) * u, cw - 80 * u, 30 * u), Qt.AlignLeft | Qt.AlignVCenter, line)
        T.draw_hint(p, x, r.bottom() - 40 * u, "cross", "Got it", T.TEXT, 16 * u)

    def set_scene(self, scene, animate: bool = True) -> None:
        if scene is self.scene:
            return
        if animate and self.intro.value > 0:
            self.scene_prev = self.scene
            self.scene_fade.start()
        else:
            self.scene_prev = None
        self.scene = scene
        T.ACCENT = QColor(scene.accent)

    def _each_scene(self, p: QPainter, layer: str, u: float) -> None:
        """Draw the old theme and the new one on top while they cross-fade."""
        w, h = self.w, self.h
        base = p.opacity()
        f = self.scene_fade.value if self.scene_prev is not None else 1.0
        for sc, a in ((self.scene_prev, 1.0), (self.scene, f)):
            if sc is None or a <= 0.01:
                continue
            p.save()
            p.setOpacity(base * a)
            getattr(sc, layer)(p, w, h, self.time, u)
            p.restore()

    def _paint_background(self, p: QPainter) -> None:
        w, h = self.w, self.h
        p.fillRect(QRectF(0, 0, w, h), T.BG)
        live = self.scene.live or (self.scene_prev is not None and self.scene_prev.live)
        if self.backdrop is not None and not self.scene.live:
            p.drawPixmap(QRectF(0, 0, w, h), self.backdrop, QRectF(self.backdrop.rect()))
            p.fillRect(QRectF(0, 0, w, h), QColor(4, 6, 10, 170))
        if live or self.scene.key != "midnight":
            self._each_scene(p, "back", self.u())
        f = self.bg_fade.value
        base = p.opacity()
        art = self.scene.art_alpha / 0.85
        drift = 1.0 + 0.04 * (1 - f)
        for item, alpha in ((self.bg_prev, 1 - f), (self.bg_cur, f)):
            if item is None or alpha <= 0.01:
                continue
            if self.scene.live and not (item.hero or item.image):
                continue   # a live theme shows through; only real game art is laid over it
            pm = self._bg_for(item)
            if pm is None:
                continue
            p.save()
            p.setOpacity(base * alpha * 0.85 * art)
            s = (drift if item is self.bg_cur else 1.0) * 1.06
            rw, rh = w * s, h * s
            px = -((self.parallax.value % 12) - 6) * 0.004 * w   # background drifts gently as you move
            p.drawPixmap(QRectF((w - rw) / 2 + px, (h - rh) / 2, rw, rh), pm, QRectF(pm.rect()))
            p.restore()
        # legibility: darker on the left and bottom, soft vignette
        k = 0.55 if self.scene.live else 1.0   # live themes are meant to be seen: lighter shading
        g = QLinearGradient(0, 0, w, 0)
        g.setColorAt(0, QColor(4, 6, 10, int(215 * k))); g.setColorAt(0.55, QColor(4, 6, 10, int(90 * k * k)))
        g.setColorAt(1, QColor(4, 6, 10, int(40 * k * k)))
        p.fillRect(QRectF(0, 0, w, h), g)
        g2 = QLinearGradient(0, 0, 0, h)
        g2.setColorAt(0, QColor(4, 6, 10, int(120 * k))); g2.setColorAt(0.35, QColor(4, 6, 10, 0))
        g2.setColorAt(1, QColor(4, 6, 10, int(200 * k)))
        p.fillRect(QRectF(0, 0, w, h), g2)
        p.drawTiledPixmap(QRectF(0, 0, w, h), _grain())

    # ------------------------------------------------------- theme picker
    def open_picker(self, current_key: str) -> None:
        keys = [k for k, _, _ in TH.choices()]
        sel = keys.index(current_key) if current_key in keys else 0
        self.picker = {"keys": keys, "sel": sel, "orig": current_key, "applied": current_key,
                       "names": {k: (n, b) for k, n, b in TH.choices()}}
        self.picker_scales = [Spring(1.0, 300, 0.8) for _ in keys]
        self.picker_x.snap(sel)
        self.picker_show.set(1.0)
        self._picker_targets()

    def close_picker(self) -> None:
        self.picker_show.set(0.0)
        self.picker = None

    def picker_move(self, dx: int) -> bool:
        pk = self.picker
        if not pk:
            return False
        n = pk["sel"] + dx
        if not 0 <= n < len(pk["keys"]):
            return False
        pk["sel"] = n
        self._picker_targets()
        return True

    def picker_key(self) -> str | None:
        return self.picker["keys"][self.picker["sel"]] if self.picker else None

    def _picker_targets(self):
        sel = self.picker["sel"]
        self.picker_x.set(sel)
        for i, s in enumerate(self.picker_scales):
            s.set(1.1 if i == sel else 1.0)

    def _thumb(self, key: str, cw: int, ch: int) -> QPixmap:
        k = (key, cw, ch)
        pm = self.thumbs.get(k)
        if pm is None:
            sc = TH.get(key)
            pm = sc.thumb(cw, ch)
            self.thumbs[k] = pm
        return pm

    def _paint_picker(self, p: QPainter, u: float, t: float) -> None:
        w, h = self.w, self.h
        sheet_h = 380 * u
        top = h - sheet_h * min(1.0, t)
        g = QLinearGradient(0, top - 140 * u, 0, h)
        g.setColorAt(0, QColor(0, 0, 0, 0)); g.setColorAt(0.3, QColor(4, 6, 10, 170)); g.setColorAt(1, QColor(4, 6, 10, 235))
        p.fillRect(QRectF(0, top - 140 * u, w, h - top + 140 * u), g)
        pk = self.picker
        if pk is None:
            return
        name, blurb = pk["names"][self.picker_key()]
        x0 = self.left(u)
        p.setPen(T.TEXT); p.setFont(T.font(30 * u, 650))
        p.drawText(QPointF(x0, top + 30 * u), "Themes")
        p.setPen(T.TEXT_DIM); p.setFont(T.font(17 * u, 500))
        p.drawText(QPointF(x0, top + 62 * u), f"{name}  ·  {blurb}")
        cw, ch, gap = 250 * u, 141 * u, 30 * u
        cy = top + 92 * u
        tw, th = int(cw * self.dpr), int(ch * self.dpr)
        for i, key in enumerate(pk["keys"]):
            sc = self.picker_scales[i].value if i < len(self.picker_scales) else 1.0
            x = x0 + (i - self.picker_x.value) * (cw + gap) + 40 * u
            if x > w + cw or x < -cw * 1.5:
                continue
            rw, rh = cw * sc, ch * sc
            r = QRectF(x - (rw - cw) / 2, cy - (rh - ch) / 2, rw, rh)
            clip = QPainterPath(); clip.addRoundedRect(r, 16 * u, 16 * u)
            p.save()
            p.setClipPath(clip)
            p.drawPixmap(r, self._thumb(key, tw, th), QRectF(0, 0, tw, th))
            p.restore()
            on = i == pk["sel"]
            p.setBrush(Qt.NoBrush)
            if on:
                ring = QRectF(r).adjusted(-6 * u, -6 * u, 6 * u, 6 * u)
                p.setPen(QPen(T.with_alpha(T.ACCENT, 0.35), 8 * u)); p.drawRoundedRect(ring, 21 * u, 21 * u)
                p.setPen(QPen(QColor(255, 255, 255), 3 * u)); p.drawRoundedRect(ring, 21 * u, 21 * u)
            else:
                p.setPen(QPen(QColor(255, 255, 255, 30), 1)); p.drawRoundedRect(r, 16 * u, 16 * u)
            label = pk["names"][key][0]
            p.setFont(T.font(15 * u, 600 if on else 500))
            p.setPen(T.TEXT if on else T.TEXT_DIM)
            p.drawText(QRectF(r.left(), r.bottom() + 10 * u, r.width(), 24 * u), Qt.AlignHCenter | Qt.AlignTop, label)
            if key == pk["orig"]:   # the one in use: a small check badge
                bc = QPointF(r.right() - 18 * u, r.top() + 18 * u)
                p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 235)); p.drawEllipse(bc, 11 * u, 11 * u)
                p.setPen(QPen(QColor(10, 12, 18), 2.4 * u, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([QPointF(bc.x() - 5 * u, bc.y()), QPointF(bc.x() - 1 * u, bc.y() + 4 * u),
                                QPointF(bc.x() + 5.5 * u, bc.y() - 4 * u)])
        y = h - 54 * u
        size = 15 * u
        p.setFont(T.font(size, 500))
        x = w - 96 * u - 300 * u
        x += T.draw_hint(p, x, y, "cross", "Use this theme", T.TEXT, size) + 26 * u
        T.draw_hint(p, x, y, "circle", "Back", T.TEXT_DIM, size)

    def _paint_header(self, p: QPainter, u: float, intro: float) -> None:
        x0 = self.left(u)
        y = (70 - 14 * (1 - intro)) * u
        title = self.tabs[self.tab][0] if self.tabs else ""
        t = self.row_swap.value if self.row_swap.moving else 1.0
        p.save()
        p.setOpacity(p.opacity() * t)
        p.setFont(T.font(30 * u, 650, -0.3 * u))
        p.setPen(T.TEXT)
        p.drawText(QPointF(x0 + (1 - t) * 24 * u * self.row_dir, y), title)
        p.restore()
        now = datetime.now()
        if self.user_name:
            p.setFont(T.font(15 * u, 500))
            p.setPen(T.TEXT_FAINT)
            p.drawText(QPointF(x0, y + 34 * u), _greeting(now) + ", " + self.user_name)
        # right side: time and controller battery
        clock = now.strftime("%I:%M").lstrip("0") + " " + now.strftime("%p")
        p.setFont(T.font(22 * u, 500))
        fm = p.fontMetrics()
        cw = fm.horizontalAdvance(clock)
        rx = self.w - 96 * u
        p.setPen(T.TEXT)
        p.drawText(QPointF(rx - cw, y), clock)
        p.save()
        p.translate(rx - cw - 54 * u, y - 13 * u)
        p.scale(u, u)
        T.draw_battery(p, 0, 0, self.battery)
        p.restore()

    def _paint_sidebar(self, p: QPainter, u: float, intro: float) -> None:
        """Left rail: one icon per section; it widens with labels when you move into it."""
        o = self.rail.value
        width = lerp(RAIL, RAIL_OPEN, o) * u
        slide = (1 - ease_out_expo(clamp(self.intro.t / 0.5))) * -width
        p.save()
        p.translate(slide, 0)
        # glass panel
        g = QLinearGradient(0, 0, width, 0)
        g.setColorAt(0, QColor(10, 12, 18, int(215 + 35 * o)))
        g.setColorAt(1, QColor(10, 12, 18, int(150 + 95 * o)))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRect(QRectF(0, 0, width, self.h))
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.drawLine(QPointF(width, 0), QPointF(width, self.h))
        if o > 0.02:   # dim the rest while the rail is open
            p.fillRect(QRectF(width, 0, self.w, self.h), QColor(0, 0, 0, int(90 * o)))
        # avatar
        cx = RAIL * u / 2
        cy = 70 * u
        rad = 22 * u
        ag = QLinearGradient(cx - rad, cy - rad, cx + rad, cy + rad)
        ag.setColorAt(0, self.accent.lighter(105)); ag.setColorAt(1, T.ACCENT.darker(150))
        p.setPen(Qt.NoPen); p.setBrush(ag)
        p.drawEllipse(QPointF(cx, cy), rad, rad)
        p.setPen(T.BG)
        p.setFont(T.font(18 * u, 700))
        p.drawText(QRectF(cx - rad, cy - rad, 2 * rad, 2 * rad), Qt.AlignCenter, (self.user_name or "?")[:1].upper())
        if o > 0.05:
            p.save(); p.setOpacity(p.opacity() * o)
            p.setPen(T.TEXT); p.setFont(T.font(17 * u, 600))
            p.drawText(QPointF(cx + rad + 18 * u, cy + 6 * u), self.user_name or "You")
            p.restore()
        # section icons
        glyphs = {"Games": "gamepad", "Apps": "grid", "Controls": "sliders"}
        top = self.h / 2 - (len(self.tabs) * 76 * u) / 2
        hy = top + self.rail_y.value * 76 * u
        hl = QRectF(14 * u, hy + 6 * u, width - 28 * u, 64 * u)
        if self.focus == "rail":
            p.setPen(Qt.NoPen); p.setBrush(T.TEXT)
            p.drawRoundedRect(hl, 18 * u, 18 * u)
        else:
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 22))
            p.drawRoundedRect(QRectF(14 * u, hy + 6 * u, RAIL * u - 28 * u, 64 * u), 18 * u, 18 * u)
        for i, (title, _) in enumerate(self.tabs):
            y = top + i * 76 * u
            on_hl = self.focus == "rail" and abs(self.rail_y.value - i) < 0.5
            col = T.BG if on_hl else (T.TEXT if i == self.tab else T.TEXT_FAINT)
            T.draw_icon(p, glyphs.get(title, "grid"), QRectF(cx - 15 * u, y + 23 * u, 30 * u, 30 * u), col, 2.2 * u)
            if o > 0.05:
                p.save(); p.setOpacity(p.opacity() * clamp((o - 0.3) / 0.7))
                p.setPen(col); p.setFont(T.font(18 * u, 600))
                p.drawText(QPointF(cx + 34 * u, y + 45 * u), title)
                p.restore()
        p.restore()

    def _paint_particles(self, p: QPainter, u: float) -> None:
        """Slow floating specks of light, tinted by the selected tile."""
        p.save()
        p.setPen(Qt.NoPen)
        base = p.opacity()
        for (x, y, size, speed, alpha, phase) in self.particles:
            yy = (y - self.time * speed) % 1.0
            xx = (x + 0.015 * math.sin(self.time * 0.3 + phase) - self.parallax.value * 0.002 * size) % 1.0
            a = alpha * (0.55 + 0.45 * math.sin(self.time * 0.8 + phase)) * (1 - abs(yy - 0.5) * 1.4)
            if a <= 0.02:
                continue
            r = (1.2 + 2.2 * size) * u
            rg = QRadialGradient(QPointF(xx * self.w, yy * self.h), r * 3)
            c = T.with_alpha(self.accent, a * 0.5)
            rg.setColorAt(0, c); rg.setColorAt(1, QColor(0, 0, 0, 0))
            p.setOpacity(base)
            p.setBrush(rg)
            p.drawEllipse(QPointF(xx * self.w, yy * self.h), r * 3, r * 3)
        p.restore()

    def _row_geometry(self, u):
        """x positions for each tile, honouring each tile's current scale.
        The selected tile settles at the left margin, like a console home row."""
        xs, x = [], self.left(u) - self.scroll.value * u
        for s in self.scales:
            xs.append(x)
            x += (TILE * s.value + GAP) * u
        return xs

    def _paint_row(self, p: QPainter, u: float, intro: float) -> None:
        items = self.items()
        if not items:
            p.setFont(T.font(20 * u, 500)); p.setPen(T.TEXT_DIM)
            p.drawText(QPointF(self.left(u), 330 * u), "Nothing here yet")
            return
        top = 232 * u
        xs = self._row_geometry(u)
        sel = self.sel[self.tab]
        swap = self.row_swap.value if self.row_swap.moving else 1.0
        swap_dx = (1 - swap) * 70 * u * self.row_dir
        for i, item in enumerate(items):
            sc = self.scales[i].value
            size = TILE * sc * u
            x = xs[i]
            if x > self.w + 40 * u or x + size < -size:
                continue
            # entrance: each tile slides in a beat after the one before
            e = ease_out_expo(clamp((self.intro.t - 0.04 - i * 0.035) / 0.5)) if self.intro.moving else 1.0
            dx = (1 - e) * 90 * u + swap_dx * (1 + 0.15 * max(0, i - sel))
            alpha = e * (swap if self.row_swap.moving else 1.0)
            margin = self.left(u)
            if x < margin - 2:   # tiles that scroll past the left edge fade away before the sidebar
                alpha *= clamp((x - (margin - size * 0.9)) / (size * 0.9)) ** 2
            rect = QRectF(x + dx, top, size, size)
            p.save()
            p.setOpacity(p.opacity() * alpha * (1.0 if i == sel else 0.86))
            self._paint_tile(p, item, rect, u)
            p.restore()
            if i == sel:
                self._paint_shine(p, rect, u, alpha)
                if self.focus == "row":
                    self._paint_ring(p, rect, u, alpha)
                self._paint_label(p, item, rect, u, alpha)
                if self.ripple.moving:
                    self._paint_ripple(p, rect, u)

    def _paint_tile(self, p: QPainter, item: Item, rect: QRectF, u: float) -> None:
        pm = self._tile_pixmap(item, u)
        # soft drop shadow
        p.save()
        p.setPen(Qt.NoPen)
        for k in range(3):
            p.setBrush(QColor(0, 0, 0, 34 - k * 10))
            g = (k + 1) * 4 * u
            p.drawRoundedRect(rect.adjusted(-g / 2, g / 2, g / 2, g), 20 * u + g / 2, 20 * u + g / 2)
        p.restore()
        p.drawPixmap(rect, pm, QRectF(pm.rect()))

    def _paint_ring(self, p: QPainter, rect: QRectF, u: float, alpha: float) -> None:
        breathe = 0.78 + 0.22 * (0.5 + 0.5 * math.sin(self.time * 2 * math.pi * 0.55))
        pop = self.ring.value
        g = (1 - pop) * 10 * u
        r = rect.adjusted(-5 * u - g, -5 * u - g, 5 * u + g, 5 * u + g)
        rad = 24 * u + g
        p.save()
        p.setBrush(Qt.NoBrush)
        for k, a in ((18, 0.05), (10, 0.08), (6, 0.12), (3, 0.16)):  # glow in the tile's own colour
            p.setPen(QPen(T.with_alpha(self.accent, a * breathe * alpha * pop), k * u))
            p.drawRoundedRect(r, rad, rad)
        p.setPen(QPen(T.with_alpha(T.TEXT, 0.95 * alpha * pop), 2.6 * u))
        p.drawRoundedRect(r, rad, rad)
        if self.hold.value > 0.005:  # hold-to-confirm sweep around the tile
            path = QPainterPath()
            path.addRoundedRect(r, rad, rad)
            length = path.length()
            pen = QPen(T.ACCENT, 4 * u, Qt.SolidLine, Qt.RoundCap)
            pen.setDashPattern([max(0.01, self.hold.value * length / (4 * u)), 1e6])
            p.setPen(pen)
            p.drawPath(path)
        p.restore()

    def _paint_shine(self, p: QPainter, rect: QRectF, u: float, alpha: float) -> None:
        """A soft streak of light sweeps across the tile when it's selected."""
        if not self.shine.moving:
            return
        t = self.shine.value
        p.save()
        clip = QPainterPath(); clip.addRoundedRect(rect, 22 * u, 22 * u)
        p.setClipPath(clip)
        span = rect.width() * 2.4
        x = rect.left() - rect.width() + span * t
        g = QLinearGradient(x, rect.top(), x + rect.width() * 0.6, rect.bottom())
        g.setColorAt(0, QColor(255, 255, 255, 0))
        g.setColorAt(0.5, QColor(255, 255, 255, int(70 * alpha * (1 - abs(2 * t - 1) * 0.5))))
        g.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(rect, g)
        p.restore()

    def _paint_ripple(self, p: QPainter, rect: QRectF, u: float) -> None:
        t = self.ripple.value
        g = t * 60 * u
        p.save()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(T.with_alpha(self.accent, 0.6 * (1 - t)), (3 - 2 * t) * u))
        p.drawRoundedRect(rect.adjusted(-g, -g, g, g), 24 * u + g, 24 * u + g)
        p.restore()

    def _paint_label(self, p: QPainter, item: Item, rect: QRectF, u: float, alpha: float) -> None:
        t = self.label_t.value
        y = rect.bottom() + (46 + 10 * (1 - t)) * u
        p.save()
        p.setOpacity(p.opacity() * t * alpha)
        p.setFont(T.font(32 * u, 600, -0.2 * u))
        p.setPen(T.TEXT)
        name = p.fontMetrics().elidedText(item.name, Qt.ElideRight, int(self.w * 0.55))
        p.drawText(QPointF(rect.left(), y), name)
        sub = {"game": item.source or "Game", "app": "App" if item.source in ("", "Start menu", "Yours") else item.source,
               "action": item.extra.get("hint", "")}.get(item.kind, "")
        if sub:
            p.setFont(T.font(16 * u, 500)); p.setPen(T.TEXT_DIM)
            p.drawText(QPointF(rect.left(), y + 30 * u), sub)
        # 'Open' pill
        label = item.extra.get("verb", "Open")
        p.setFont(T.font(17 * u, 600))
        fm = p.fontMetrics()
        pw = fm.horizontalAdvance(label) + 56 * u
        pill = QRectF(rect.left(), y + 58 * u, pw, 44 * u)
        p.setPen(Qt.NoPen); p.setBrush(T.TEXT)
        p.drawRoundedRect(pill, 22 * u, 22 * u)
        T.draw_face_glyph(p, "cross", QPointF(pill.left() + 22 * u, pill.center().y()), 9 * u, T.BG)
        p.setPen(T.BG)
        p.drawText(QRectF(pill.left() + 36 * u, pill.top(), pw - 44 * u, pill.height()), Qt.AlignVCenter | Qt.AlignLeft, label)
        p.restore()

    def _paint_hints(self, p: QPainter, u: float) -> None:
        y = self.h - 64 * u
        if self.status:
            p.setFont(T.font(15 * u, 500)); p.setPen(T.TEXT_DIM)
            p.drawText(QPointF(self.left(u), y + 5 * u), self.status)
        elif self.version:
            p.setFont(T.font(13 * u, 500)); p.setPen(T.TEXT_FAINT)
            p.drawText(QPointF(self.left(u), y + 5 * u), f"Console Mode {self.version}")
        back = self.back_label or "Back"
        hints = ([("cross", "Choose"), ("circle", "Back")] if self.focus == "rail"
                 else [("cross", "Open"), ("circle", back), ("L1", ""), ("R1", "Switch"), ("≡", "Menu")])
        size = 15 * u
        p.setFont(T.font(size, 500))
        # measure right-to-left
        widths = []
        for k, lab in hints:
            widths.append(2 * size * 0.78 + (size * 0.5 + p.fontMetrics().horizontalAdvance(lab) if lab else 0))
        total = sum(widths) + 26 * u * (len(hints) - 1)
        x = self.w - 96 * u - total
        for (k, lab), wd in zip(hints, widths):
            T.draw_hint(p, x, y, k, lab, T.TEXT_DIM, size)
            x += wd + (8 * u if not lab else 26 * u)

    def _paint_launch(self, p: QPainter, u: float, t: float, vis: float) -> None:
        item = self.launch_item
        p.save()
        dim = 205 if self.loading else 255    # while an app starts, the theme glows faintly behind
        p.fillRect(QRectF(0, 0, self.w, self.h), QColor(0, 0, 0, int(dim * ease_out_cubic(clamp(t * 1.2)))))
        size = TILE * SEL_SCALE * u * lerp(1.0, 1.55, t)
        cx, cy = lerp(self.left(u) + TILE * SEL_SCALE * u / 2, self.w / 2, t), lerp(232 * u + TILE * SEL_SCALE * u / 2, self.h / 2, t)
        if not self.loading:
            p.setOpacity(1 - clamp((t - 0.55) / 0.45))
        r = QRectF(cx - size / 2, cy - size / 2, size, size)
        self._paint_tile(p, item, r, u)
        if self.loading and t > 0.6:
            a = clamp((self.time - self.loading_t0 - 0.35) / 0.4)
            p.setOpacity(a)
            # a soft glow and a turning arc around the tile while the app starts
            ring = r.adjusted(-14 * u, -14 * u, 14 * u, 14 * u)
            p.setPen(QPen(QColor(255, 255, 255, 30), 3 * u)); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(ring, 34 * u, 34 * u)
            path = QPainterPath(); path.addRoundedRect(ring, 34 * u, 34 * u)
            k = (self.time * 0.5) % 1.0
            pts = [path.pointAtPercent((k + i / 60 * 0.35) % 1.0) for i in range(61)]
            for i in range(60):
                f = i / 60
                c = QColor(255, 255, 255) if f > 0.8 else T.ACCENT.lighter(140)
                p.setPen(QPen(T.with_alpha(c, 0.15 + 0.85 * f), (2.5 + 3 * f) * u, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(pts[i], pts[i + 1])
            p.setPen(T.TEXT); p.setFont(T.font(30 * u, 650))
            p.drawText(QRectF(0, ring.bottom() + 30 * u, self.w, 42 * u), Qt.AlignHCenter, item.name)
            dots = "." * (1 + int(self.time * 2.2) % 3)
            p.setPen(T.TEXT_DIM); p.setFont(T.font(17 * u, 500))
            p.drawText(QRectF(0, ring.bottom() + 76 * u, self.w, 28 * u), Qt.AlignHCenter, "Starting" + dots)
            T.draw_hint(p, self.w - 260 * u, self.h - 64 * u, "circle", "Skip", T.TEXT_DIM, 15 * u)
        p.restore()

    # ------------------------------------------------------------- images
    def _tile_pixmap(self, item: Item, u: float) -> QPixmap:
        px = int(TILE * SEL_SCALE * u * self.dpr * 1.05)
        key = (id(item), px, item.image, item.extra.get("logo"), item.extra.get("brand_logo"), "_icon" in item.extra)
        pm = self.tiles.get(key)
        if pm is not None:
            return pm
        img = QImage(px, px, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing); q.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(0, 0, px, px)
        clip = QPainterPath(); clip.addRoundedRect(r, px * 0.13, px * 0.13)
        q.setClipPath(clip)
        art = QImage(item.image) if item.image else QImage()
        if not art.isNull():
            # square crop from the top-middle of the cover
            s = min(art.width(), art.height())
            src = QRectF((art.width() - s) / 2, max(0, (art.height() - s) * 0.18), s, s)
            q.drawImage(r, art, src)
        else:
            base = T.name_color(item.name) if item.kind != "action" else QColor(255, 255, 255, 22)
            icon = self._windows_icon(item, px)
            if icon is not None and not icon.isNull() and item.extra.get("_bleed"):
                q.drawImage(r, icon, QRectF(icon.rect()))   # the brand's own square icon, edge to edge
                icon, item_bleed = None, True
            else:
                item_bleed = False
            if icon is not None and not icon.isNull():
                base = _avg_color(icon, base)
            g = QLinearGradient(0, 0, px, px)
            g.setColorAt(0, base.lighter(125)); g.setColorAt(1, base.darker(160))
            if not item_bleed:
                q.fillRect(r, g if item.kind != "action" else QColor(255, 255, 255, 20))
            if item_bleed:
                pass
            elif icon is not None and not icon.isNull():
                # soft glow of the icon's colour behind it
                rg = QRadialGradient(QPointF(px / 2, px * 0.45), px * 0.6)
                rg.setColorAt(0, T.with_alpha(base.lighter(170), 0.55)); rg.setColorAt(1, QColor(0, 0, 0, 0))
                q.fillRect(r, rg)
                s = px * 0.56
                iw, ih = icon.width(), icon.height()
                k = s / max(iw, ih)
                q.drawImage(QRectF((px - iw * k) / 2, (px - ih * k) / 2, iw * k, ih * k), icon)
            elif item.glyph:
                T.draw_icon(q, item.glyph, QRectF(px * 0.3, px * 0.3, px * 0.4, px * 0.4), T.TEXT, px * 0.022)
            else:
                q.setPen(T.TEXT)
                q.setFont(T.font(px * 0.36, 600))
                q.drawText(r, Qt.AlignCenter, _monogram(item.name))
        # hairline edge
        q.setClipping(False)
        q.setPen(QPen(QColor(255, 255, 255, 26), max(1.0, px * 0.006)))
        q.setBrush(Qt.NoBrush)
        q.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), px * 0.13, px * 0.13)
        q.end()
        pm = QPixmap.fromImage(img)
        self.tiles.put(key, pm)
        return pm

    def _windows_icon(self, item: Item, px: int) -> QImage | None:
        """The app's real Windows icon, as large and sharp as Windows has it."""
        if "_icon" in item.extra:
            return item.extra["_icon"]
        brand = item.extra.get("brand_logo")
        first = [item.extra.get("logo")] + ([brand] if self.brand_first else [])
        for logo in first:
            img = self._logo_image(item, logo)
            if img is not None:
                return img
        local = self._local_icon(item)
        if (local is None or local.width() < 96) and brand and not self.brand_first:
            img = self._logo_image(item, brand)
            if img is not None:
                return img
        item.extra["_icon"] = local
        return local

    def _logo_image(self, item: Item, path: str | None) -> QImage | None:
        if not path:
            return None
        img = QImage(path)
        if img.isNull() or img.width() < 48:
            return None
        img = img.convertToFormat(QImage.Format_ARGB32)
        if _full_bleed(img):
            item.extra["_bleed"] = True   # a square app icon with its own background: fill the tile
            item.extra["_icon"] = img
        else:
            item.extra["_icon"] = _trim(img)
        return item.extra["_icon"]

    def _local_icon(self, item: Item) -> QImage | None:
        if not item.icon_from:
            return None
        img = None
        try:
            from .. import winapi
            got = winapi.shell_image(item.icon_from, 256)
            if got:
                w, hh, data = got
                img = _trim(QImage(data, w, hh, w * 4, QImage.Format_ARGB32_Premultiplied).copy())
            if img is not None and (img.isNull() or img.width() < 64):
                small, img = img, None   # try for a bigger one, keep this as a backup
            else:
                small = None
            h = 0 if img is not None else winapi.jumbo_icon(item.icon_from)
            if h:
                got = winapi.icon_pixels(h)
                winapi.destroy_icon(h)
                if got:
                    w, hh, data = got
                    img = _trim(QImage(data, w, hh, w * 4, QImage.Format_ARGB32).copy())
            if (img is None or img.isNull() or (small is not None and img.width() < small.width())) and small is not None:
                img = small
        except Exception:
            log.debug("icon failed", exc_info=True)
        if img is None or img.isNull():
            try:
                ic = self.icons.icon(QFileInfo(item.icon_from))
                sizes = ic.availableSizes()
                best = max(sizes, key=lambda s: s.width()) if sizes else QSize(256, 256)
                img = _trim(ic.pixmap(best).toImage().convertToFormat(QImage.Format_ARGB32))
            except Exception:
                img = None
        if img is not None and img.isNull():
            img = None
        return img

    def _bg_for(self, item: Item) -> QPixmap | None:
        key = (id(item), self.w, self.h, item.image, item.hero, item.extra.get("logo"))
        if key in self.bgs:
            return self.bgs[key]
        src = item.hero or item.image
        pm = None
        if src:
            img = QImage(src)
            if not img.isNull():
                pm = _blur(QPixmap.fromImage(img), self.w, self.h)
        elif item.kind != "action":
            qw, qh = max(64, self.w // 4), max(36, self.h // 4)
            img = QImage(qw, qh, QImage.Format_RGB32)
            img.fill(T.BG)
            q = QPainter(img)
            q.setRenderHint(QPainter.Antialiasing)
            ic = self._windows_icon(item, 64)
            c = _avg_color(ic, T.name_color(item.name)).lighter(130) if ic is not None else T.name_color(item.name)
            rg = QRadialGradient(QPointF(qw * 0.78, qh * 0.3), qw * 0.6)
            rg.setColorAt(0, c.lighter(115)); rg.setColorAt(0.5, T.with_alpha(c, 0.35)); rg.setColorAt(1, QColor(0, 0, 0, 0))
            q.fillRect(img.rect(), rg)
            q.end()
            pm = QPixmap.fromImage(img)
        self.bgs.put(key, pm)
        return pm


def _blur(pm: QPixmap | None, w: int, h: int, radius: float = 34) -> QPixmap | None:
    """Gaussian-quality blur, done once per picture at quarter size."""
    if pm is None or pm.isNull():
        return None
    from PySide6.QtWidgets import QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene
    img = pm.toImage()
    ar = w / h
    iw, ih = img.width(), img.height()
    if iw / ih > ar:   # crop to the screen's shape
        cw = int(ih * ar); img = img.copy((iw - cw) // 2, 0, cw, ih)
    else:
        ch = int(iw / ar); img = img.copy(0, (ih - ch) // 2, iw, ch)
    sw, sh = max(64, w // 4), max(36, h // 4)
    small = img.scaled(sw, sh, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    pad = int(radius * 2)
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(QPixmap.fromImage(small))
    fx = QGraphicsBlurEffect()
    fx.setBlurRadius(radius)
    fx.setBlurHints(QGraphicsBlurEffect.QualityHint)
    item.setGraphicsEffect(fx)
    scene.addItem(item)
    out = QImage(sw, sh, QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.black)
    q = QPainter(out)
    # render a slightly larger area so the edges don't fade to black
    scene.render(q, QRectF(-pad / 2, -pad / 2, sw + pad, sh + pad), QRectF(0, 0, sw, sh))
    q.end()
    return QPixmap.fromImage(out)


_GRAIN: QPixmap | None = None


def _grain() -> QPixmap:
    """A faint noise tile laid over gradients so they never show banding."""
    global _GRAIN
    if _GRAIN is None:
        import random
        rnd = random.Random(3)
        img = QImage(128, 128, QImage.Format_ARGB32_Premultiplied)
        for y in range(128):
            for x in range(128):
                v = rnd.randint(0, 255)
                a = 9
                img.setPixel(x, y, (a << 24) | ((v * a // 255) << 16) | ((v * a // 255) << 8) | (v * a // 255))
        _GRAIN = QPixmap.fromImage(img)
    return _GRAIN


def _trim(img: QImage) -> QImage:
    """Cut away empty transparent edges (Windows pads small icons inside big ones)."""
    if img.isNull():
        return img
    img = img.convertToFormat(QImage.Format_ARGB32)
    w, h = img.width(), img.height()
    bits = bytes(img.constBits())[: w * h * 4]
    bpl = img.bytesPerLine()
    rows = [y for y in range(h) if any(bits[y * bpl + 3: y * bpl + w * 4: 4])]
    if not rows:
        return img
    top, bottom = rows[0], rows[-1]
    left, right = w, 0
    for y in range(top, bottom + 1):
        a = bits[y * bpl + 3: y * bpl + w * 4: 4]
        nz = [i for i, v in enumerate(a) if v]
        if nz:
            left, right = min(left, nz[0]), max(right, nz[-1])
    side = max(right - left + 1, bottom - top + 1)
    cx, cy = (left + right) // 2, (top + bottom) // 2
    out = img.copy(cx - side // 2, cy - side // 2, side, side)
    return out


def _full_bleed(img: QImage) -> bool:
    """True for a square icon that paints its own background (like a phone app icon)."""
    w, h = img.width(), img.height()
    if w < 96 or abs(w - h) > max(2, w * 0.04):
        return False
    pts = [(2, h // 2), (w - 3, h // 2), (w // 2, 2), (w // 2, h - 3), (w // 6, h // 6), (w - w // 6, h - h // 6)]
    return all(img.pixelColor(x, y).alpha() > 245 for x, y in pts)


def _avg_color(img: QImage, fallback: QColor) -> QColor:
    small = img.scaled(8, 8, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_ARGB32)
    r = g = b = n = 0
    for y in range(8):
        for x in range(8):
            c = QColor.fromRgba(small.pixel(x, y))
            if c.alpha() > 128:
                r += c.red(); g += c.green(); b += c.blue(); n += 1
    if not n:
        return fallback
    c = QColor(r // n, g // n, b // n)
    hsv_h, s, v = c.hsvHueF(), c.hsvSaturationF(), c.valueF()
    out = QColor()
    out.setHsvF(max(0.0, hsv_h), min(0.55, s * 0.9), min(0.42, max(0.22, v * 0.5)))
    return out


def _monogram(name: str) -> str:
    words = [w for w in name.replace("-", " ").split() if w[:1].isalnum()]
    if not words:
        return name[:1].upper()
    return (words[0][0] + (words[1][0] if len(words) > 1 else "")).upper()


def _greeting(now: datetime) -> str:
    h = now.hour
    if 5 <= h < 12:
        return "Good morning"
    return "Good afternoon" if 12 <= h < 17 else "Good evening"


# ======================================================================
#  Window
# ======================================================================

def _make_surface_class(use_gl: bool):
    """GPU drawing when the graphics driver supports it, plain drawing otherwise."""
    if not use_gl:
        return QWidget
    try:
        from PySide6.QtGui import QOffscreenSurface, QOpenGLContext
        from PySide6.QtOpenGLWidgets import QOpenGLWidget
        ctx = QOpenGLContext()
        if not ctx.create():
            raise RuntimeError("no OpenGL context")
        surf = QOffscreenSurface()
        surf.create()
        if not ctx.makeCurrent(surf):
            raise RuntimeError("OpenGL context unusable")
        ctx.doneCurrent()
        return QOpenGLWidget
    except Exception as e:
        log.info("GPU drawing unavailable (%s); using standard drawing", e)
        return QWidget


def make_launcher(use_gl: bool = True):
    Base = _make_surface_class(use_gl)
    gl = Base is not QWidget

    class LauncherWindow(Base):
        activated = Signal(object)
        hidden = Signal()
        quit_requested = Signal()

        def __init__(self):
            super().__init__()
            self.view = LauncherView()
            # a normal top-level window, so the home screen shows in the taskbar like any app
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Window)
            self.setWindowTitle("Console Mode")
            self.setAttribute(Qt.WA_OpaquePaintEvent, True)
            self.setCursor(Qt.BlankCursor)
            self._last = time.perf_counter()
            self._running = False
            self.timer = QTimer(self)
            self.timer.setTimerType(Qt.PreciseTimer)
            self.timer.timeout.connect(self._frame)
            if gl:
                self.frameSwapped.connect(self._on_swapped)

        # GPU path: draw, swap (waits for vsync), schedule the next frame
        def paintGL(self):  # noqa: N802
            p = QPainter(self)
            self.view.paint(p)
            p.end()

        def paintEvent(self, e):  # noqa: N802
            if gl:
                return super().paintEvent(e)
            p = QPainter(self)
            self.view.paint(p)
            p.end()

        def _on_swapped(self):
            if self._running:
                self._advance()
                self.update()

        def _frame(self):
            # without GL this drives every frame; with GL it only rescues a stalled loop
            if self._running and (not gl or time.perf_counter() - self._last > 0.05):
                self._advance()
                self.update()

        def _advance(self):
            now = time.perf_counter()
            dt = now - self._last
            self._last = now
            self.view.step(dt)
            if self.view.finished_closing:
                self._running = False
                self.timer.stop()
                QTimer.singleShot(0, self._really_hide)

        def closeEvent(self, e):  # noqa: N802  (Alt+F4 or Close from the taskbar quits the app)
            e.ignore()
            self.quit_requested.emit()

        def _really_hide(self):
            self.hide()
            self.hidden.emit()

        def open_on(self, screen):
            geo = screen.geometry()
            snap = screen.grabWindow(0)
            self.view.w, self.view.h = geo.width(), geo.height()
            self.view.dpr = screen.devicePixelRatio()
            self.view.open(snap)
            self.setGeometry(geo)
            self._last = time.perf_counter()
            self._running = True
            self.show()
            self.raise_()
            self.timer.start(4 if not gl else 50)  # GL is paced by vsync; the timer is a safety net
            self.update()

        def close_animated(self):
            self.view.close()

        def is_open(self) -> bool:
            return self.isVisible() and not self.view.closing and self.view.launch_item is None

    return LauncherWindow


def render_preview(view: LauncherView, w: int, h: int, seconds: float = 1.2) -> QImage:
    """For tests and screenshots: run the animation offscreen and grab a frame."""
    view.w, view.h = w, h
    scratch = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    sp = QPainter(scratch); view.paint(sp); sp.end()
    steps = int(seconds / (1 / 120))
    for _ in range(steps):
        view.step(1 / 120)
    img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.black)
    p = QPainter(img)
    view.paint(p)
    p.end()
    return img
