"""Reads the DualSense through SDL (via pygame-ce): buttons, sticks, triggers
and the touchpad, over USB or Bluetooth."""
from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)

# SDL settings must be set before pygame is imported.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")   # keep working when another app has focus
os.environ.setdefault("SDL_JOYSTICK_HIDAPI_PS5", "1")
os.environ.setdefault("SDL_JOYSTICK_HIDAPI_PS5_RUMBLE", "1")         # full Bluetooth reports (needed for the touchpad)

import pygame  # noqa: E402

try:
    from pygame._sdl2 import controller as sdlc  # noqa: E402
except ImportError:  # pragma: no cover
    sdlc = None

# SDL game-controller button numbers -> PlayStation names
BUTTONS = {
    0: "cross", 1: "circle", 2: "square", 3: "triangle",
    4: "create", 5: "ps", 6: "options", 7: "l3", 8: "r3",
    9: "l1", 10: "r1", 11: "dpad_up", 12: "dpad_down", 13: "dpad_left", 14: "dpad_right",
    15: "mic", 20: "touchpad",
}
TOUCH = {pygame.CONTROLLERTOUCHPADDOWN: "down", pygame.CONTROLLERTOUCHPADMOTION: "move",
         pygame.CONTROLLERTOUCHPADUP: "up"}
AXES = {0: "leftx", 1: "lefty", 2: "rightx", 3: "righty", 4: "l2", 5: "r2"}


class PadReader:
    def __init__(self, sink):
        self.sink = sink
        self.controllers: dict[int, object] = {}
        self.ok = False

    def start(self) -> bool:
        if sdlc is None:
            log.error("pygame-ce with SDL game controller support is not installed")
            return False
        try:
            pygame.display.init()      # SDL needs this for its event queue; no window is shown
            pygame.joystick.init()
            sdlc.init()
        except pygame.error as e:
            log.error("Could not start SDL: %s", e)
            return False
        pygame.event.set_allowed(None)
        pygame.event.set_allowed([
            pygame.CONTROLLERDEVICEADDED, pygame.CONTROLLERDEVICEREMOVED,
            pygame.CONTROLLERBUTTONDOWN, pygame.CONTROLLERBUTTONUP, pygame.CONTROLLERAXISMOTION,
            pygame.CONTROLLERTOUCHPADDOWN, pygame.CONTROLLERTOUCHPADMOTION, pygame.CONTROLLERTOUCHPADUP,
        ])
        self.ok = True
        return True

    def poll(self) -> None:
        if not self.ok:
            return
        for e in pygame.event.get():
            t = e.type
            if t == pygame.CONTROLLERDEVICEADDED:
                self._add(e.device_index)
            elif t == pygame.CONTROLLERDEVICEREMOVED:
                c = self.controllers.pop(e.instance_id, None)
                if c is not None:
                    self.sink.pad_disconnected()
            elif t in (pygame.CONTROLLERBUTTONDOWN, pygame.CONTROLLERBUTTONUP):
                name = BUTTONS.get(e.button)
                if name:
                    self.sink.pad_button(name, t == pygame.CONTROLLERBUTTONDOWN)
            elif t == pygame.CONTROLLERAXISMOTION:
                name = AXES.get(e.axis)
                if name:
                    v = e.value / 32767.0
                    self.sink.pad_axis(name, max(-1.0, min(1.0, v)))
            elif t in TOUCH:
                finger = getattr(e, "finger_id", getattr(e, "finger", 0))
                self.sink.pad_touch(int(finger), float(e.x), float(e.y), TOUCH[t])

    def _add(self, index: int) -> None:
        try:
            c = sdlc.Controller(index)
        except pygame.error as e:
            log.warning("Could not open controller %s: %s", index, e)
            return
        js = c.as_joystick()
        iid = js.get_instance_id()
        if iid in self.controllers:
            return
        self.controllers[iid] = c
        name = js.get_name()
        log.info("Controller connected: %s", name)
        self.sink.pad_connected(name)

    # ------------------------------------------------------------- feedback
    def battery(self) -> str:
        for c in self.controllers.values():
            try:
                return c.as_joystick().get_power_level()
            except (pygame.error, AttributeError):
                pass
        return "unknown"

    def connected(self) -> bool:
        return bool(self.controllers)

    def rumble(self, low: float = 0.25, high: float = 0.35, ms: int = 90) -> None:
        for c in self.controllers.values():
            try:
                c.rumble(low, high, ms)
            except pygame.error:
                pass

    def set_light(self, hex_color: str) -> None:
        try:
            h = hex_color.lstrip("#")
            rgb = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except (ValueError, IndexError):
            return
        for c in self.controllers.values():
            try:
                c.set_led(rgb)
            except (pygame.error, AttributeError):
                pass
