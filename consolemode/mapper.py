"""Desktop control: turns DualSense touchpad, sticks and buttons into mouse
and keyboard input. Pure logic, so it can be tested without a controller."""
from __future__ import annotations

import math
import time

from . import winapi
from .actions import ButtonEngine

PAD_W, PAD_H = 1920.0, 1080.0   # DualSense touchpad resolution (approx.)
WHEEL_STEP = 10                  # send scroll in small chunks for smooth scrolling


class Pointer:
    def move(self, dx: int, dy: int) -> None: winapi.mouse_move(dx, dy)
    def wheel(self, v: int, h: int) -> None: winapi.mouse_wheel(v, h)


class DesktopMapper:
    def __init__(self, cfg: dict, engine: ButtonEngine, pointer: Pointer | None = None,
                 clock=time.monotonic):
        self.engine = engine
        self.pointer = pointer or Pointer()
        self.clock = clock
        self.fingers: dict[int, tuple[float, float]] = {}
        self.finger_start: dict[int, tuple[float, float, float]] = {}
        self.max_fingers = 0
        self.axes = {"leftx": 0.0, "lefty": 0.0, "rightx": 0.0, "righty": 0.0}
        self.trig = {"l2": False, "r2": False}
        self.paused = False
        self._acc = [0.0, 0.0]
        self._wacc = [0.0, 0.0]
        self._suppress_until = 0.0
        self._last_move_t = None
        self.set_config(cfg)

    def set_config(self, cfg: dict) -> None:
        c = cfg["controller"]
        self.cfg = c
        self.buttons = c["buttons"]

    # ---------------------------------------------------------------- buttons
    def button(self, name: str, down: bool) -> None:
        if self.paused and name not in ("ps", "options"):
            return
        if self.paused and name == "options":
            # in game mode a tap of Options belongs to the game (its pause menu);
            # holding it still brings up the quick menu
            binding = {"hold": "quickmenu", "hold_time": 0.6}
            self.engine.down(name, binding) if down else self.engine.up(name)
            return
        if name == "touchpad":
            name_key = "touchpad_click_two_fingers" if (down and len(self.fingers) >= 2) else "touchpad_click"
            # remember which one went down so the matching one comes up
            if down:
                self._tp_binding = name_key
                self._suppress_until = self.clock() + 0.08
                self.engine.down("touchpad", self.buttons.get(name_key))
            else:
                self.engine.up("touchpad")
                self._suppress_until = self.clock() + 0.06
            return
        self.engine.down(name, self.buttons.get(name)) if down else self.engine.up(name)

    def axis(self, name: str, value: float) -> None:
        if name in ("l2", "r2"):
            was = self.trig[name]
            now = value > (0.35 if was else 0.55)
            if now != was:
                self.trig[name] = now
                self.button(name, now)
            return
        self.axes[name] = value

    # --------------------------------------------------------------- touchpad
    def touch(self, finger: int, x: float, y: float, kind: str) -> None:
        px, py = x * PAD_W, y * PAD_H
        now = self.clock()
        if kind == "down":
            self.fingers[finger] = (px, py)
            self.finger_start[finger] = (px, py, now)
            self.max_fingers = max(self.max_fingers, len(self.fingers))
            self._last_move_t = now
            return
        if kind == "up":
            start = self.finger_start.pop(finger, None)
            self.fingers.pop(finger, None)
            if (self.cfg.get("tap_to_click") and not self.paused and start and not self.fingers):
                sx, sy, st = start
                if now - st < 0.18 and math.hypot(px - sx, py - sy) < 40:
                    b = "mouse:right" if self.max_fingers >= 2 else "mouse:left"
                    self.engine.actions.run(b)
            if not self.fingers:
                self.max_fingers = 0
            return
        # motion
        last = self.fingers.get(finger)
        self.fingers[finger] = (px, py)
        if last is None or self.paused or now < self._suppress_until:
            return
        dx, dy = px - last[0], py - last[1]
        if len(self.fingers) >= 2:
            # two fingers: scroll. Only the lowest-numbered finger drives it,
            # so we don't scroll twice per frame.
            if finger != min(self.fingers):
                return
            k = 0.9 * float(self.cfg.get("scroll_speed", 1.0))
            natural = self.cfg.get("natural_scroll", True)
            v = dy * k if natural else -dy * k
            h = -dx * k if natural else dx * k
            self._wheel(v, h)
            return
        dt = max(1e-3, now - (self._last_move_t or now))
        self._last_move_t = now
        speed = math.hypot(dx, dy) / dt                  # pad units per second
        accel = float(self.cfg.get("touchpad_acceleration", 1.0))
        gain = (0.75 + accel * min(1.6, speed / 2500.0)) * float(self.cfg.get("touchpad_speed", 1.0))
        self._move(dx * gain, dy * gain)

    # ------------------------------------------------------------------ ticks
    def tick(self, dt: float) -> None:
        self.engine.tick()
        if self.paused:
            return
        dz = float(self.cfg.get("stick_deadzone", 0.15))
        for side in ("left", "right"):
            mode = self.cfg.get(f"{side}_stick", "none")
            x, y = self.axes[f"{side}x"], self.axes[f"{side}y"]
            mag = math.hypot(x, y)
            if mag <= dz or mode == "none":
                continue
            m = min(1.0, (mag - dz) / (1 - dz))
            curve = m ** 2.0
            ux, uy = x / mag, y / mag
            if mode == "mouse":
                spd = 1800.0 * float(self.cfg.get("mouse_speed", 1.0)) * curve * dt
                self._move(ux * spd, uy * spd)
            elif mode == "scroll":
                spd = 1600.0 * float(self.cfg.get("scroll_speed", 1.0)) * curve * dt
                self._wheel(-uy * spd, ux * spd)

    def _move(self, dx: float, dy: float) -> None:
        self._acc[0] += dx
        self._acc[1] += dy
        ix, iy = int(self._acc[0]), int(self._acc[1])
        if ix or iy:
            self._acc[0] -= ix
            self._acc[1] -= iy
            self.pointer.move(ix, iy)

    def _wheel(self, v: float, h: float) -> None:
        self._wacc[0] += v
        self._wacc[1] += h
        out = [0, 0]
        for i in (0, 1):
            steps = int(self._wacc[i] / WHEEL_STEP)
            if steps:
                out[i] = steps * WHEEL_STEP
                self._wacc[i] -= out[i]
        if out[0] or out[1]:
            self.pointer.wheel(out[0], out[1])

    def release_all(self) -> None:
        self.engine.release_all()
        self.fingers.clear()
        self.finger_start.clear()
        self.axes = {k: 0.0 for k in self.axes}
