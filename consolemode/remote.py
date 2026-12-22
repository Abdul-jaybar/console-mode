"""PS5 Media Remote (and similar Bluetooth remotes).

Nobody documents what the remote sends to a PC, so the app learns each button
on your machine. Two ways a button can reach Windows:
  1. raw HID reports, read with the hidapi package;
  2. as an ordinary key (e.g. a media key), caught with a keyboard hook.
Learned buttons are saved in learned.json; what they do lives in config.json.
"""
from __future__ import annotations

import logging
import queue
import threading
import time

from . import winapi

log = logging.getLogger(__name__)

try:
    import hid  # from the 'hidapi' package
except ImportError:  # pragma: no cover
    hid = None

SONY = 0x054C
CONTROLLER_PIDS = {0x05C4, 0x09CC, 0x0BA0, 0x0CE6, 0x0DF2}  # DS4, DualSense, DualSense Edge

# Buttons the learn screen asks for, in order, with friendly names.
BUTTONS = [
    ("ps", "PS button"), ("up", "Up"), ("down", "Down"), ("left", "Left"), ("right", "Right"),
    ("enter", "Enter (middle of the arrows)"), ("back", "Back"), ("options", "Options"),
    ("mic", "Mic"), ("playpause", "Play / Pause"), ("rewind", "Rewind"), ("fastforward", "Fast-forward"),
    ("netflix", "Netflix"), ("youtube", "YouTube"), ("spotify", "Spotify"), ("disney", "Disney+"),
    ("volume_up", "TV volume up"), ("volume_down", "TV volume down"), ("mute", "TV mute"),
    ("tv_power", "TV power"),
]
NAV = {"up", "down", "left", "right", "enter", "back"}


def dev_key(info: dict) -> str:
    return f"{info['vendor_id']:04X}:{info['product_id']:04X}:{info.get('usage_page', 0):04X}:{info.get('usage', 0):04X}"


def hexs(data) -> str:
    return " ".join(f"{b:02X}" for b in data)


# --------------------------------------------------------------- matching

def match(report: list[int], sigs: dict[str, dict]) -> set[str]:
    """Names of learned buttons whose bytes all appear in this report."""
    hits = {}
    for name, s in sigs.items():
        b = s["bytes"]
        if not report or report[0] != s.get("rid", report[0]):
            continue
        if b and all(int(i) < len(report) and report[int(i)] == v for i, v in b.items()):
            hits[name] = b
    # when one button's bytes are a subset of another's, the bigger match wins
    out = set(hits)
    for a, ba in hits.items():
        for c, bc in hits.items():
            if a != c and set(ba.items()) < set(bc.items()):
                out.discard(a)
    return out


def make_signature(press: list[int], release: list[int] | None, idle: list[int] | None,
                   noisy: set[int]) -> dict:
    ref = release if release is not None else (idle if idle is not None else [0] * len(press))
    b = {}
    for i in range(1, len(press)):
        if i in noisy:
            continue
        r = ref[i] if i < len(ref) else 0
        if press[i] != r:
            b[str(i)] = press[i]
    return {"rid": press[0] if press else 0, "bytes": b}


# ---------------------------------------------------------------- reading

class _DeviceThread(threading.Thread):
    def __init__(self, info, out: queue.Queue):
        super().__init__(daemon=True)
        self.info, self.out = info, out
        self.key = dev_key(info)
        self.stop_flag = False

    def run(self):
        d = hid.device()
        try:
            d.open_path(self.info["path"])
        except (OSError, IOError) as e:
            log.debug("Cannot open %s (%s): %s", self.key, self.info.get("product_string"), e)
            self.out.put(("closed", self.key, None))
            return
        log.info("Listening to %s %s", self.key, self.info.get("product_string") or "")
        try:
            while not self.stop_flag:
                data = d.read(78, 250)
                if data:
                    self.out.put(("report", self.key, list(data)))
        except (OSError, IOError, ValueError):
            pass
        finally:
            try:
                d.close()
            except Exception:
                pass
            self.out.put(("closed", self.key, None))


class RemoteInput:
    """Collects remote events. Call poll() from the UI thread; it calls
    on_button(name, down) and, in learn mode, on_raw(kind, key, data)."""

    def __init__(self, cfg: dict, learned: dict, on_button, block_key=None):
        self.cfg = cfg
        self.learned = learned
        self.on_button = on_button
        self.block_key = block_key or (lambda name: True)
        self.on_raw = None
        self.q: queue.Queue = queue.Queue()
        self.threads: dict[str, _DeviceThread] = {}
        self.pressed: dict[str, set[str]] = {}
        self.key_pressed: set[str] = set()
        self.listen_all = False
        self._next_scan = 0.0
        self.hook = winapi.KeyboardHook(self._on_key)
        self.available = hid is not None

    # ------------------------------------------------------------- setup
    def start(self):
        if self.cfg["remote"].get("enabled", True):
            self.hook.start()
        self.scan()

    def stop(self):
        self.hook.stop()
        for t in self.threads.values():
            t.stop_flag = True

    def wanted(self, info) -> bool:
        vid, pid = info["vendor_id"], info["product_id"]
        if vid == SONY and pid in CONTROLLER_PIDS:
            return False
        if info.get("usage_page") == 1 and info.get("usage") in (2, 6):
            return False  # Windows keeps mice and keyboards to itself
        if self.listen_all:
            return True
        tag = f"{vid:04X}:{pid:04X}"
        if vid == SONY or tag in {d.upper() for d in self.cfg["remote"].get("extra_devices", [])}:
            return True
        return any(s.get("dev", "").startswith(tag) for s in self.learned["hid"].values())

    def scan(self):
        if hid is None or not self.cfg["remote"].get("enabled", True):
            return
        try:
            infos = hid.enumerate()
        except Exception as e:
            log.debug("hid.enumerate failed: %s", e)
            return
        for info in infos:
            k = dev_key(info) + "|" + repr(info.get("path"))
            if k in self.threads or not self.wanted(info):
                continue
            t = _DeviceThread(info, self.q)
            self.threads[k] = t
            t.start()

    # -------------------------------------------------------------- poll
    def poll(self):
        now = time.monotonic()
        if now >= self._next_scan:
            self._next_scan = now + 3.0
            # drop finished threads so a remote that went to sleep is picked up again
            for k in [k for k, t in self.threads.items() if not t.is_alive()]:
                self.threads.pop(k)
            self.scan()
        while True:
            try:
                kind, key, data = self.q.get_nowait()
            except queue.Empty:
                break
            if kind == "report":
                if self.on_raw:
                    self.on_raw("hid", key, data)
                self._report(key, data)
            elif kind == "key":
                name, down = data
                self.on_button(name, down)
            elif kind == "rawkey" and self.on_raw:
                self.on_raw("key", key, data)

    def _report(self, key: str, data: list[int]):
        sigs = {n: s for n, s in self.learned["hid"].items() if s.get("dev") == key}
        if not sigs:
            return
        now = match(data, sigs)
        before = self.pressed.get(key, set())
        for n in sorted(before - now):
            self.on_button(n, False)
        for n in sorted(now - before):
            self.on_button(n, True)
        self.pressed[key] = now

    # ------------------------------------------------------- keyboard path
    def _on_key(self, vk: int, scan: int, ext: bool, down: bool) -> bool:
        # runs inside the Windows hook: keep it quick, hand work to poll()
        if self.on_raw is not None:
            self.q.put(("rawkey", "keyboard", (vk, scan, ext, down)))
            return False
        for name, s in self.learned["keys"].items():
            if s.get("vk") == vk and bool(s.get("ext", False)) == ext:
                if down and name in self.key_pressed:
                    return self.block_key(name)  # Windows' own repeat
                if down:
                    self.key_pressed.add(name)
                else:
                    self.key_pressed.discard(name)
                self.q.put(("key", None, (name, down)))
                return self.block_key(name)
        return False


# ------------------------------------------------------------------ learn

class LearnSession:
    """Drives the learn screen: watch quietly, then catch one button at a time."""

    QUIET = 1.5      # seconds of hands-off watching to spot bytes that change on their own
    RELEASE_WAIT = 1.0

    def __init__(self, remote: RemoteInput):
        self.remote = remote
        self.idle: dict[str, list[int]] = {}
        self.noisy: dict[str, set[int]] = {}
        self.state = "quiet"
        self.t0 = time.monotonic()
        self.target: str | None = None
        self.press: tuple[str, list[int], float] | None = None
        self.result: dict | None = None    # {"type": "hid"|"key", ...}
        self.log: list[str] = []
        remote.on_raw = self.raw
        remote.listen_all = True
        remote.scan()

    def close(self):
        self.remote.on_raw = None
        self.remote.listen_all = False

    def arm(self, name: str):
        self.target = name
        self.press = None
        self.result = None
        if self.state != "quiet":
            self.state = "waiting"

    def tick(self):
        now = time.monotonic()
        if self.state == "quiet" and now - self.t0 > self.QUIET:
            self.state = "waiting" if self.target else "ready"
        if self.state == "caught" and self.press and now - self.press[2] > self.RELEASE_WAIT:
            key, p, _ = self.press
            self._finish_hid(key, p, None)

    def raw(self, kind, key, data):
        if kind == "hid":
            self.log.append(f"{key}  {hexs(data)}")
        else:
            vk, scan, ext, down = data
            self.log.append(f"key  {winapi.VK_NAMES.get(vk, hex(vk))}  {'down' if down else 'up'}")
        self.log = self.log[-60:]
        if kind == "hid":
            self._hid(key, data)
        elif kind == "key" and self.state == "waiting" and data[3]:
            vk, scan, ext, _ = data
            self.result = {"type": "key", "vk": vk, "ext": ext,
                           "label": winapi.VK_NAMES.get(vk, hex(vk))}
            self.state = "done"

    def _hid(self, key, data):
        last = self.idle.get(key)
        if self.state == "quiet":
            if last is not None:
                self.noisy.setdefault(key, set()).update(
                    i for i in range(1, min(len(last), len(data))) if last[i] != data[i])
            self.idle[key] = data
            return
        noisy = self.noisy.get(key, set())
        if self.state == "waiting":
            if last is not None and all(last[i] == data[i] for i in range(1, min(len(last), len(data))) if i not in noisy):
                self.idle[key] = data
                return
            self.press = (key, data, time.monotonic())
            self.state = "caught"
        elif self.state == "caught" and self.press and self.press[0] == key and data != self.press[1]:
            self._finish_hid(key, self.press[1], data)

    def _finish_hid(self, key, press, release):
        sig = make_signature(press, release, self.idle.get(key), self.noisy.get(key, set()))
        if release is not None:
            self.idle[key] = release
        if not sig["bytes"]:
            self.state = "waiting"
            self.press = None
            return
        sig["dev"] = key
        self.result = {"type": "hid", **sig, "label": f"{key} report {sig['rid']:02X} " +
                       ", ".join(f"byte {i}={v:02X}" for i, v in sig["bytes"].items())}
        self.state = "done"

    def save_result(self, name: str):
        if not self.result:
            return
        learned = self.remote.learned
        learned["hid"].pop(name, None)
        learned["keys"].pop(name, None)
        r = dict(self.result)
        kind = r.pop("type")
        r.pop("label", None)
        learned["hid" if kind == "hid" else "keys"][name] = r
