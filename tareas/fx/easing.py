"""Easing curves and time-based animated values."""

from __future__ import annotations

import math


def linear(t: float) -> float:
    return t


def in_out(t: float) -> float:
    return t * t * (3 - 2 * t)


def out_cubic(t: float) -> float:
    return 1 - (1 - t) ** 3


def elastic(t: float) -> float:
    if t <= 0 or t >= 1:
        return max(0.0, min(1.0, t))
    return 2 ** (-10 * t) * math.sin((t * 10 - 0.75) * 2 * math.pi / 3) + 1


def bounce(t: float) -> float:
    for limit, shift, base in ((1 / 2.75, 0, 0), (2 / 2.75, 1.5, 0.75), (2.5 / 2.75, 2.25, 0.9375)):
        if t < limit:
            t -= shift / 2.75
            return 7.5625 * t * t + base
    t -= 2.625 / 2.75
    return 7.5625 * t * t + 0.984375


def progress(elapsed: float, duration: float, ease=in_out) -> float:
    """Eased 0..1 progress of an animation that started `elapsed` seconds ago."""
    return ease(max(0.0, min(1.0, elapsed / duration))) if duration > 0 else 1.0


class Springs:
    """Named values that glide towards their targets: numbers, bars, selection..."""

    def __init__(self):
        self.value: dict[str, float] = {}
        self.target: dict[str, float] = {}
        self.enabled = True

    def set(self, name: str, target: float) -> None:
        self.target[name] = target
        if name not in self.value:
            self.value[name] = 0.0 if self.enabled else target

    def jump(self, name: str, value: float) -> None:
        self.value[name] = self.target[name] = value

    def __getitem__(self, name: str) -> float:
        return self.value.get(name, 0.0)

    def update(self, dt: float, tau: float = 0.12) -> set[str]:
        """Advance every value; returns the names that moved."""
        moved = set()
        keep = math.exp(-dt / tau) if self.enabled else 0.0
        for name, target in self.target.items():
            value = self.value[name]
            if value == target:
                continue
            value = target + (value - target) * keep
            if abs(value - target) <= max(0.002, abs(target) * 0.004):
                value = target
            self.value[name] = value
            moved.add(name)
        return moved
