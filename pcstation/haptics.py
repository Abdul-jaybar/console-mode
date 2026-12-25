"""Controller feel: short haptic patterns, light bar animations, player-light
sweeps and adaptive-trigger clicks on the DualSense.

Rumble and the light bar go through pygame. Triggers and player lights use
SDL's 'send effect' call on the same SDL library pygame loaded, and quietly do
nothing if that isn't available.
"""
from __future__ import annotations

import ctypes
import glob
import logging
import os
import time

from PySide6.QtCore import QObject, QTimer

log = logging.getLogger(__name__)

# name -> list of (start_ms, low, high, length_ms)
PATTERNS = {
    "tick":   [(0, 0.0, 0.16, 16)],
    "bump":   [(0, 0.28, 0.05, 34)],
    "tab":    [(0, 0.0, 0.2, 18), (55, 0.0, 0.14, 16)],
    "select": [(0, 0.12, 0.32, 26), (70, 0.0, 0.22, 22)],
    "back":   [(0, 0.08, 0.2, 22)],
    "open":   [(0, 0.05, 0.1, 30), (40, 0.1, 0.18, 30), (80, 0.16, 0.26, 40), (140, 0.0, 0.12, 30)],
    "close":  [(0, 0.12, 0.18, 30), (50, 0.04, 0.08, 30)],
    "panel":  [(0, 0.0, 0.14, 24), (45, 0.06, 0.2, 30)],
    "launch": [(0, 0.3, 0.45, 70), (110, 0.15, 0.25, 60), (210, 0.05, 0.12, 60)],
    "key":    [(0, 0.0, 0.11, 12)],
    "toggle": [(0, 0.15, 0.3, 30), (80, 0.15, 0.3, 30)],
    "boot":   [(0, 0.05, 0.08, 60), (120, 0.1, 0.16, 60), (260, 0.2, 0.3, 70), (420, 0.0, 0.18, 50)],
    "slider": [(0, 0.0, 0.1, 10)],
}


def _sdl_lib():
    """The SDL2 library pygame already loaded (same copy, same controllers)."""
    try:
        import pygame
        base = os.path.dirname(pygame.__file__)
        cands = glob.glob(os.path.join(base, "SDL2.dll")) + glob.glob(os.path.join(base, "..", "pygame_ce.libs", "libSDL2*")) \
            + glob.glob(os.path.join(base, ".dylibs", "libSDL2*"))
        for c in cands:
            try:
                lib = ctypes.CDLL(c)
                lib.SDL_GameControllerFromInstanceID.restype = ctypes.c_void_p
                lib.SDL_GameControllerFromInstanceID.argtypes = (ctypes.c_int32,)
                lib.SDL_GameControllerSendEffect.restype = ctypes.c_int
                lib.SDL_GameControllerSendEffect.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)
                return lib
            except (OSError, AttributeError):
                continue
    except Exception:
        pass
    return None


class Haptics(QObject):
    def __init__(self, pad, cfg: dict):
        super().__init__()
        self.pad = pad
        self.cfg = cfg
        self.sdl = _sdl_lib()
        self._light_anim = None
        self.base_light = cfg["controller"].get("lightbar", "#2f6bff")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._light_step)

    @property
    def on(self) -> bool:
        return bool(self.cfg["controller"].get("rumble", True)) and self.pad.connected()

    # ------------------------------------------------------------ rumble
    def play(self, name: str) -> None:
        if not self.on:
            return
        for start, low, high, ms in PATTERNS.get(name, []):
            if start == 0:
                self.pad.rumble(low, high, ms)
            else:
                QTimer.singleShot(start, lambda l=low, h=high, m=ms: self.pad.rumble(l, h, m))

    # -------------------------------------------------------- light bar
    def set_base(self, hex_color: str) -> None:
        self.base_light = hex_color
        if self._light_anim is None:
            self.pad.set_light(hex_color)

    def light_pulse(self, to_hex: str = "#ffffff", ms: int = 650) -> None:
        """Light bar glows toward a colour and eases back."""
        self._light_anim = (time.monotonic(), ms / 1000.0, _rgb(self.base_light), _rgb(to_hex))
        if not self.timer.isActive():
            self.timer.start(33)

    def _light_step(self):
        if self._light_anim is None:
            self.timer.stop()
            return
        t0, dur, a, b = self._light_anim
        x = (time.monotonic() - t0) / dur
        if x >= 1:
            self._light_anim = None
            self.pad.set_light(self.base_light)
            self.timer.stop()
            return
        k = (1 - abs(2 * x - 1)) ** 1.5   # up and back down
        c = tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))
        self.pad.set_light("#%02x%02x%02x" % c)

    # ------------------------------------------------ triggers and lights
    def _send(self, data: bytes) -> bool:
        if self.sdl is None:
            return False
        ok = False
        for iid in list(getattr(self.pad, "controllers", {}).keys()):
            ctl = self.sdl.SDL_GameControllerFromInstanceID(int(iid))
            if ctl:
                buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
                ok = self.sdl.SDL_GameControllerSendEffect(ctl, buf, len(data)) == 0 or ok
        return ok

    def triggers(self, mode: str) -> None:
        """'click' gives both triggers a light click partway down; 'off' frees them."""
        if not self.cfg["controller"].get("adaptive_triggers", True):
            mode = "off"
        eff = bytearray(47)
        eff[0] = 0x04 | 0x08          # we're setting both trigger effects
        if mode == "click":
            section = bytes([0x02, 0x50, 0xA0, 0x40])   # resistance between 30% and 60% travel
            eff[10:10 + len(section)] = section
            eff[21:21 + len(section)] = section
        self._send(bytes(eff))

    def player_sweep(self) -> None:
        """Player lights run across, then settle on the middle one."""
        frames = [0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b01000, 0b00100]
        for i, mask in enumerate(frames):
            QTimer.singleShot(i * 55, lambda m=mask: self._player(m))

    def _player(self, mask: int):
        eff = bytearray(47)
        eff[1] = 0x10                 # player lights
        eff[43] = mask
        self._send(bytes(eff))


def _rgb(h: str):
    h = h.lstrip("#")
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except (ValueError, IndexError):
        return 47, 107, 255
