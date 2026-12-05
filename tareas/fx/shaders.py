"""Per-character procedural backgrounds."""

from __future__ import annotations

import math
from random import Random

_SIN = [math.sin(i / 256 * 2 * math.pi) for i in range(256)]


def plasma_row(width: int, y: float, t: float, step: int = 2) -> list[int]:
    """One row of an organic plasma as values 0..63, one value per `step` columns.

    Three moving waves are added. Sine comes from a table, which keeps this cheap.
    """
    sin = _SIN
    a, b, c = t * 23, t * -17, t * 11
    row = sin[int(y * 13 + c) & 255] * 1.1
    warp = sin[int(y * 9 + b) & 255] * 22
    return [
        int((sin[int(x * 2.3 + a + warp) & 255] + sin[int(x * 1.1 + y * 11 + b) & 255] + row + 3.1) * 10.15)
        for x in range(0, width, step)
    ]


def hash_noise(x: int, y: int, seed: int = 0) -> float:
    """Stable pseudo-random value 0..1 for a cell."""
    n = (x * 374761393 + y * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    n = ((n ^ n >> 13) * 1274126177) & 0xFFFFFFFF
    return ((n ^ n >> 16) & 0xFFFF) / 65535


class Rain:
    """Sparse falling characters. Position depends only on time, so any fps looks the same."""

    GLYPHS = "01234567890123456789ABCDEF:<>=+*#"

    def __init__(self, width: int, height: int, density: float = 0.30):
        rng = Random(7)
        self.height = height
        self.drops = [
            (x, rng.uniform(4, 13), rng.uniform(0, 200), rng.randint(4, 11))
            for x in range(width)
            if rng.random() < density
        ]

    def cells(self, t: float):
        """Yield (x, y, character, brightness 0..1) for every visible cell."""
        glyphs, count = self.GLYPHS, len(self.GLYPHS)
        for x, speed, offset, length in self.drops:
            head = int(t * speed + offset) % (self.height + length + 14)
            for k in range(length):
                y = head - k
                if 0 <= y < self.height:
                    yield x, y, glyphs[(x * 7 + y * 13 + int(t * 2 + x)) % count], 1 - k / length
