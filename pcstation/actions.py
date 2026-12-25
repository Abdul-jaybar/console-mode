"""What a button does, and the tap / hold / repeat engine shared by the
controller and the media remote."""
from __future__ import annotations

import logging
import time
from typing import Callable, Optional, Protocol

from . import winapi

log = logging.getLogger(__name__)

REPEAT_KEYS = {"up", "down", "left", "right", "backspace", "delete", "del", "tab",
               "pageup", "pagedown", "volume_up", "volume_down"}
REPEAT_DELAY, REPEAT_EVERY = 0.40, 0.055


class AppHooks(Protocol):
    def open_launcher(self) -> None: ...
    def toggle_launcher(self) -> None: ...
    def toggle_keyboard(self) -> None: ...
    def toggle_pause(self) -> None: ...
    def toggle_remote_mouse(self) -> None: ...
    def show_hold(self, label: str, fraction: float) -> None: ...
    def hide_hold(self) -> None: ...
    def toast(self, text: str) -> None: ...


class Output:
    """Everything that touches the real PC goes through here (tests swap it out)."""

    def mouse_button(self, b, down): winapi.mouse_button(b, down)
    def key(self, vk, down): winapi.key(vk, down)
    def combo(self, vks): winapi.key_combo(vks)
    def text(self, s): winapi.type_text(s)
    def open(self, target): winapi.open_target(target)
    def sleep(self): winapi.sleep_pc()
    def lock(self): winapi.lock_pc()
    def screen_off(self): winapi.screen_off()


def parse_keys(spec: str) -> list[int]:
    out = []
    for part in spec.lower().replace(" ", "").split("+"):
        if part not in winapi.VK:
            raise ValueError(f"Unknown key name '{part}'")
        out.append(winapi.VK[part])
    return out


class Actions:
    def __init__(self, hooks: AppHooks | None, out: Output | None = None):
        self.hooks = hooks
        self.out = out or Output()

    def press(self, action: str) -> Optional[Callable[[], None]]:
        """Start an action. Returns a function to call when the button is let go
        (for things that stay held, like a mouse button), or None."""
        if not action or action == "none":
            return None
        kind, _, arg = action.partition(":")
        kind = kind.strip().lower()
        h = self.hooks
        if kind in ("launcher", "home", "quickmenu", "pause_controls", "keyboard"):
            log.info("Action: %s", action)
        try:
            if kind == "mouse":
                self.out.mouse_button(arg, True)
                return lambda: self.out.mouse_button(arg, False)
            if kind == "key":
                vk = parse_keys(arg)[0]
                self.out.key(vk, True)
                return lambda: self.out.key(vk, False)
            if kind == "keys":
                self.out.combo(parse_keys(arg))
            elif kind == "text":
                self.out.text(arg)
            elif kind in ("url", "run", "open"):
                self.out.open(arg)
            elif kind == "media":
                self.out.combo([winapi.VK["media_" + arg]])
            elif kind == "volume":
                self.out.combo([winapi.VK["volume_" + arg]])
            elif kind == "power":
                {"sleep": self.out.sleep, "lock": self.out.lock, "screenoff": self.out.screen_off}[arg]()
            elif kind == "taskview":
                self.out.combo([winapi.VK["win"], winapi.VK["tab"]])
            elif kind == "launcher" and h:
                h.toggle_launcher()
            elif kind == "home" and h:
                h.open_launcher()
            elif kind == "quickmenu" and h:
                h.toggle_quickmenu()
            elif kind == "keyboard" and h:
                h.toggle_keyboard()
            elif kind == "pause_controls" and h:
                h.toggle_pause()
            elif kind == "remote_mouse" and h:
                h.toggle_remote_mouse()
            else:
                log.warning("Unknown action '%s'", action)
        except (KeyError, ValueError) as e:
            log.warning("Bad action '%s': %s", action, e)
            if h:
                h.toast(f"Setting not understood: {action}")
        return None

    def run(self, action: str) -> None:
        rel = self.press(action)
        if rel:
            rel()

    @staticmethod
    def repeats(action: str) -> bool:
        kind, _, arg = (action or "").partition(":")
        if kind == "key":
            return arg.lower() in REPEAT_KEYS
        if kind == "volume":
            return arg in ("up", "down")
        return False


def normalize(binding) -> dict:
    if binding is None:
        return {"press": "none"}
    if isinstance(binding, str):
        return {"press": binding}
    b = dict(binding)
    if "press" not in b and "tap" not in b and "hold" not in b:
        b["press"] = "none"
    return b


class _Held:
    __slots__ = ("binding", "t0", "release", "next_repeat", "hold_done", "action")

    def __init__(self, binding, t0):
        self.binding, self.t0 = binding, t0
        self.release = None
        self.next_repeat = None
        self.hold_done = False
        self.action = None


class ButtonEngine:
    """Turns button down/up into actions.

    A binding is either an action string (fires on press, held actions like a
    mouse button stay down until release, arrow keys repeat), or a dict with
    "tap" (on a short press) and "hold" (after hold_time seconds). With
    "confirm", a progress ring shows while holding.
    """

    def __init__(self, actions: Actions, clock=time.monotonic):
        self.actions = actions
        self.clock = clock
        self.held: dict[str, _Held] = {}

    def down(self, name: str, binding) -> None:
        if name in self.held:
            return
        b = normalize(binding)
        now = self.clock()
        st = _Held(b, now)
        self.held[name] = st
        if "press" in b:
            st.action = b["press"]
            st.release = self.actions.press(st.action)
            if Actions.repeats(st.action):
                st.next_repeat = now + REPEAT_DELAY

    def up(self, name: str) -> None:
        st = self.held.pop(name, None)
        if not st:
            return
        b = st.binding
        if st.release:
            st.release()
        if b.get("confirm") and self.actions.hooks:
            self.actions.hooks.hide_hold()
        if "tap" in b and not st.hold_done:
            self.actions.run(b["tap"])

    def tick(self) -> None:
        now = self.clock()
        for name, st in list(self.held.items()):
            b = st.binding
            if st.next_repeat is not None and now >= st.next_repeat:
                # Windows does not auto-repeat injected keys, so we do it.
                if st.action.startswith("key:"):
                    self.actions.out.key(parse_keys(st.action[4:])[0], True)
                else:
                    self.actions.run(st.action)
                st.next_repeat = now + REPEAT_EVERY
            if "hold" in b and not st.hold_done:
                ht = float(b.get("hold_time", 0.8))
                frac = (now - st.t0) / ht if ht > 0 else 1.0
                if b.get("confirm") and self.actions.hooks and frac > 0.15:
                    self.actions.hooks.show_hold(b["confirm"], min(1.0, frac))
                if frac >= 1.0:
                    st.hold_done = True
                    if b.get("confirm") and self.actions.hooks:
                        self.actions.hooks.hide_hold()
                    self.actions.run(b["hold"])

    def release_all(self) -> None:
        for name in list(self.held):
            st = self.held.pop(name)
            if st.release:
                st.release()
