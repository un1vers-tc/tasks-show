"""Particle system. Positions are in cells; vertical motion has gravity."""

from __future__ import annotations

import math
import random


class Particles:
    def __init__(self, limit: int = 220):
        self.items: list[list[float]] = []  # x, y, vx, vy, age, life, hue
        self.limit = limit

    def burst(self, x: float, y: float, count: int, speed: float = 18.0) -> None:
        for _ in range(min(count, self.limit - len(self.items))):
            angle, force = random.uniform(0, 2 * math.pi), random.uniform(0.2, 1) * speed
            self.items.append(
                [x, y, math.cos(angle) * force * 2, math.sin(angle) * force * 0.6, 0.0, random.uniform(0.4, 1.1), random.random()]
            )

    def update(self, dt: float) -> None:
        drag = math.exp(-1.8 * dt)
        for p in self.items:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[2] *= drag
            p[3] = p[3] * drag + 9 * dt
            p[4] += dt
        self.items = [p for p in self.items if p[4] < p[5]]

    def cells(self):
        """Yield (x, y, character, strength 0..1, hue 0..1)."""
        for x, y, _, _, age, life, hue in self.items:
            fade = 1 - age / life
            yield int(x), int(y), "·" if fade < 0.4 else "●" if fade > 0.8 else "◆", fade, hue
