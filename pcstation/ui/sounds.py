"""UI sounds, synthesised on first run (original; no sound files shipped).

Soft bells with a touch of stereo space and a short room tail, so they feel
like part of the motion rather than beeps."""
from __future__ import annotations

import logging
import math
import random
import struct
import sys
import wave
from pathlib import Path

log = logging.getLogger(__name__)
RATE = 48000
VERSION = 6  # bump to regenerate


def _env(t, attack, decay):
    if t < 0:
        return 0.0
    a = min(1.0, t / attack) if attack > 0 else 1.0
    return a * math.exp(-t / decay)


def _bell(freq, t, decay, attack=0.002, bright=0.18):
    if t < 0:
        return 0.0
    e = _env(t, attack, decay)
    w = 2 * math.pi * freq * t
    return e * (math.sin(w) + bright * math.sin(2.003 * w) + 0.05 * math.sin(3.99 * w) * math.exp(-t / (decay * 0.4)))


def _glide(f0, f1, t, dur):
    """phase of a sine whose pitch slides from f0 to f1 over dur."""
    k = (f1 - f0) / dur
    tt = min(t, dur)
    return 2 * math.pi * (f0 * tt + 0.5 * k * tt * tt + f1 * max(0.0, t - dur))


_RND = random.Random(11)
_NOISE = [_RND.uniform(-1, 1) for _ in range(RATE)]


def _air(t, smooth=4):
    i = int(t * RATE) % RATE
    return sum(_NOISE[i - k] for k in range(smooth)) / smooth


def _render(dur, fn, amp, room=0.18, width=0.0006):
    n = int(RATE * dur)
    dry = [fn(i / RATE) for i in range(n)]
    peak = max(1e-9, max(abs(v) for v in dry))
    dry = [v / peak for v in dry]
    tail = int(RATE * 0.35) if room else int(RATE * 0.01)
    wet = dry + [0.0] * tail
    if room:  # short, quiet room made of a few feedback echoes
        out = list(wet)
        for delay, g in ((1557, 0.5), (1617, 0.48), (1491, 0.46), (1422, 0.44)):
            buf = [0.0] * len(wet)
            for i in range(len(wet)):
                buf[i] = wet[i] + (g * buf[i - delay] if i >= delay else 0.0)
            for i in range(len(wet)):
                out[i] += buf[i] * room * 0.25
        wet = out
    total = len(wet)
    fade = int(RATE * 0.03)
    d = int(RATE * width)   # tiny left/right offset gives width
    frames = []
    for i in range(total):
        g = min(1.0, (total - i) / fade)
        left = wet[i] * amp * g
        right = (wet[i - d] if i >= d else 0.0) * amp * g
        frames.append(int(max(-1, min(1, left)) * 32767))
        frames.append(int(max(-1, min(1, right)) * 32767))
    return frames


def _boot(t):
    pad = sum(math.sin(2 * math.pi * f * t + 0.3 * math.sin(2 * math.pi * 0.7 * t)) for f in (130.8, 196, 261.6, 329.6))
    pad *= min(1.0, t / 0.6) * math.exp(-max(0.0, t - 0.6) / 0.9) * 0.18
    notes = sum(0.9 * _bell(f, t - d, 0.6, 0.01) for f, d in ((523.3, 0.35), (659.3, 0.5), (784, 0.65), (1046.5, 0.8)))
    shimmer = 0.25 * _air(t, 3) * _env(t - 0.8, 0.2, 0.5) * (0.6 + 0.4 * math.sin(2 * math.pi * 9 * t))
    return pad + notes + shimmer


def _sounds():
    s = {}
    for k, f in enumerate((1568, 1661, 1480)):   # three slightly different ticks, so scrolling never drones
        s[f"move{k}"] = _render(0.06, lambda t, f=f: _bell(f, t, 0.012, 0.0007) + 0.45 * _bell(f / 2, t, 0.01), 0.42, 0.12)
    s["bump"] = _render(0.12, lambda t: _bell(196, t, 0.03, 0.002, 0.05) + 0.3 * _air(t, 12) * _env(t, 0.001, 0.01), 0.5, 0.05)
    s["tab"] = _render(0.22, lambda t: 0.6 * _air(t, 6) * _env(t, 0.02, 0.05)
                       + math.sin(_glide(700, 1400, t, 0.09)) * _env(t, 0.004, 0.045), 0.36, 0.15)
    s["select"] = _render(0.3, lambda t: _bell(1046.5, t, 0.06) + 0.9 * _bell(1568, t - 0.06, 0.1), 0.5)
    s["back"] = _render(0.26, lambda t: _bell(1318.5, t, 0.05) + 0.85 * _bell(880, t - 0.055, 0.08), 0.45)
    s["open"] = _render(0.8, lambda t: (0.35 * _air(t, 10) * _env(t, 0.12, 0.16)
                                        + _bell(659.3, t, 0.3, 0.05) + 0.8 * _bell(987.8, t - 0.06, 0.3, 0.04)
                                        + 0.6 * _bell(1318.5, t - 0.12, 0.32, 0.03)), 0.42, 0.25)
    s["close"] = _render(0.3, lambda t: math.sin(_glide(1100, 560, t, 0.16)) * _env(t, 0.004, 0.07)
                         + 0.35 * _air(t, 8) * _env(t, 0.01, 0.05), 0.34, 0.12)
    s["panel"] = _render(0.4, lambda t: 0.7 * _air(t, 14) * _env(t, 0.06, 0.08)
                         + 0.7 * math.sin(_glide(420, 840, t, 0.18)) * _env(t, 0.03, 0.09)
                         + 0.5 * _bell(1760, t - 0.12, 0.08), 0.38, 0.2)
    s["panel_close"] = _render(0.3, lambda t: 0.6 * _air(t, 14) * _env(t, 0.02, 0.06)
                               + 0.6 * math.sin(_glide(800, 400, t, 0.15)) * _env(t, 0.01, 0.07), 0.32, 0.15)
    s["type"] = _render(0.04, lambda t: _bell(2400, t, 0.004, 0.0003) + 0.5 * _air(t, 2) * _env(t, 0.0003, 0.0025), 0.3, 0.0)
    s["delete"] = _render(0.05, lambda t: _bell(1500, t, 0.006, 0.0003) + 0.4 * _air(t, 3) * _env(t, 0.0003, 0.003), 0.3, 0.0)
    s["toggle_on"] = _render(0.25, lambda t: _bell(1046.5, t, 0.04) + _bell(1396.9, t - 0.07, 0.06), 0.4)
    s["toggle_off"] = _render(0.25, lambda t: _bell(1396.9, t, 0.04) + _bell(1046.5, t - 0.07, 0.06), 0.4)
    s["toggle"] = s["toggle_on"]
    s["slider"] = _render(0.04, lambda t: _bell(2100, t, 0.006, 0.0004), 0.28, 0.0)
    s["error"] = _render(0.3, lambda t: _bell(330, t, 0.05) + _bell(311, t - 0.12, 0.06), 0.45)
    s["launch"] = _render(1.1, lambda t: (0.4 * _air(t, 12) * _env(t, 0.03, 0.2)
                                          + _bell(523.3, t, 0.25, 0.01) + 0.8 * _bell(784, t - 0.07, 0.3)
                                          + 0.7 * _bell(1046.5, t - 0.14, 0.4) + 0.5 * _bell(1568, t - 0.21, 0.5)), 0.5, 0.3)
    s["boot"] = _render(2.4, _boot, 0.5, 0.35, 0.0009)
    # a quick rising sparkle when a new theme takes over the screen
    notes = [880, 1108.7, 1318.5, 1760, 2217.5, 2637]
    s["theme"] = _render(1.2, lambda t: 0.3 * _air(t, 10) * _env(t, 0.2, 0.25)
                         + sum(0.7 * _bell(f, t - i * 0.045, 0.35, 0.003, 0.3) for i, f in enumerate(notes)), 0.45, 0.4)

    # little jingle bells: bright clustered tings in a shake rhythm
    def jingle(t):
        out = 0.0
        for k, start in enumerate((0.0, 0.13, 0.26, 0.45)):
            for j, f in enumerate((3520, 4186, 4699, 5274)):
                out += 0.5 * _bell(f * (1 + 0.004 * j), t - start - j * 0.008, 0.09, 0.0005, 0.4)
            out += 0.6 * _air(t, 2) * _env(t - start, 0.001, 0.03)
        return out + 0.6 * _bell(1318.5, t - 0.45, 0.5) + 0.5 * _bell(1975.5, t - 0.5, 0.6)
    s["jingle"] = _render(1.3, jingle, 0.42, 0.35)
    return s


NAMES = ["move0", "move1", "move2", "bump", "tab", "select", "back", "open", "close", "panel", "panel_close",
         "type", "delete", "toggle", "toggle_on", "toggle_off", "slider", "error", "launch", "boot",
         "theme", "jingle"]


def ensure_files(folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = folder / f".v{VERSION}"
    paths = {n: folder / f"{n}.wav" for n in NAMES}
    if not stamp.exists() or not all(p.exists() for p in paths.values()):
        for name, data in _sounds().items():
            with wave.open(str(paths[name]), "wb") as w:
                w.setnchannels(2)
                w.setsampwidth(2)
                w.setframerate(RATE)
                w.writeframes(struct.pack(f"<{len(data)}h", *data))
        for old in folder.glob(".v*"):
            old.unlink()
        stamp.write_text("ok")
    return paths


class Sounds:
    def __init__(self, folder: Path, enabled: bool = True, volume: float = 1.0):
        self.enabled = enabled
        self.effects = {}
        self.paths = {}
        self._move = 0
        if not enabled:
            return
        try:
            self.paths = ensure_files(folder)
        except OSError as e:
            log.warning("Sounds off: %s", e)
            self.enabled = False
            return
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QSoundEffect
            for name, path in self.paths.items():
                # a few players for quick repeated sounds, so fast scrolling never cuts a tick off
                pool = []
                for _ in range(3 if name.startswith(("move", "type", "slider", "delete")) else 1):
                    fx = QSoundEffect()
                    fx.setSource(QUrl.fromLocalFile(str(path)))
                    fx.setVolume(volume)
                    pool.append(fx)
                self.effects[name] = [pool, 0]
        except Exception as e:  # no QtMultimedia: fall back to winsound
            log.info("QtMultimedia unavailable (%s); using winsound", e)
            self.effects = {}

    def play(self, name: str) -> None:
        if not self.enabled:
            return
        if name == "move":
            self._move = (self._move + 1) % 3
            name = f"move{self._move}"
        entry = self.effects.get(name)
        if entry is not None:
            pool, i = entry
            fx = pool[i % len(pool)]
            entry[1] = i + 1
            try:
                if fx.status() == fx.Status.Error:
                    self._fallback(name)
                    return
            except AttributeError:
                pass
            fx.play()
            return
        self._fallback(name)

    def _fallback(self, name):
        if sys.platform == "win32" and name in self.paths:
            import winsound
            winsound.PlaySound(str(self.paths[name]), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
