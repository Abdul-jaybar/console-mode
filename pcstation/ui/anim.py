"""Small animation toolkit: springs and easing curves. Every moving thing in
the UI is a Spring, so motion stays smooth even when targets change mid-way."""
from __future__ import annotations

import math


class Spring:
    """Critically damped spring (no wobble unless you ask for it).

    stiffness ~ how fast it gets there; damping_ratio < 1 gives a tiny overshoot,
    which reads as 'alive' for selection highlights.
    """

    __slots__ = ("value", "target", "velocity", "k", "zeta")

    def __init__(self, value: float = 0.0, stiffness: float = 260.0, damping_ratio: float = 1.0):
        self.value = self.target = float(value)
        self.velocity = 0.0
        self.k = stiffness
        self.zeta = damping_ratio

    def set(self, target: float) -> None:
        self.target = float(target)

    def snap(self, value: float) -> None:
        self.value = self.target = float(value)
        self.velocity = 0.0

    def step(self, dt: float) -> float:
        # semi-implicit Euler in small sub-steps keeps it stable at any frame rate
        c = 2.0 * self.zeta * math.sqrt(self.k)
        n = max(1, int(dt / 0.004) + 1)
        h = dt / n
        for _ in range(n):
            a = -self.k * (self.value - self.target) - c * self.velocity
            self.velocity += a * h
            self.value += self.velocity * h
        if abs(self.value - self.target) < 1e-4 and abs(self.velocity) < 1e-3:
            self.value, self.velocity = self.target, 0.0
        return self.value

    @property
    def moving(self) -> bool:
        return self.value != self.target or self.velocity != 0.0


class Tween:
    """Time-based 0 -> 1 progress with an easing curve."""

    def __init__(self, duration: float, ease=None):
        self.duration = duration
        self.ease = ease or ease_out_cubic
        self.t = duration  # finished

    def start(self) -> None:
        self.t = 0.0

    def step(self, dt: float) -> float:
        self.t = min(self.duration, self.t + dt)
        return self.value

    @property
    def raw(self) -> float:
        return self.t / self.duration if self.duration else 1.0

    @property
    def value(self) -> float:
        return self.ease(self.raw)

    @property
    def moving(self) -> bool:
        return self.t < self.duration


def ease_out_cubic(t: float) -> float:
    return 1 - (1 - t) ** 3


def ease_out_expo(t: float) -> float:
    return 1.0 if t >= 1 else 1 - 2 ** (-10 * t)


def ease_in_out_sine(t: float) -> float:
    return -(math.cos(math.pi * t) - 1) / 2


def ease_out_back(t: float, s: float = 1.4) -> float:
    t -= 1
    return t * t * ((s + 1) * t + s) + 1


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else hi if x > hi else x
