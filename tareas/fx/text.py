"""Text effects: typewriter, decrypt and glow pulse."""

from __future__ import annotations

import math

from .shaders import hash_noise

_NOISE = "#%&@$*+=<>/0123456789"


def typewriter(text: str, elapsed: float, speed: float = 45.0, cursor: str = "█") -> str:
    """Text typed so far, with a block cursor while typing."""
    shown = int(elapsed * speed)
    return text if shown >= len(text) else text[: max(0, shown)] + cursor


def decrypt(text: str, t: float) -> str:
    """Characters settle from noise into the final text as t goes from 0 to 1."""
    if t >= 1:
        return text
    tick = int(t * 18)
    return "".join(
        char if char == " " or t > 0.25 + 0.75 * hash_noise(i, 3) * (i + 1) / len(text)
        else _NOISE[int(hash_noise(i, tick) * (len(_NOISE) - 1))]
        for i, char in enumerate(text)
    )


def pulse(t: float, period: float = 2.0) -> float:
    """Soft glow 0..1."""
    return 0.5 + 0.5 * math.sin(t / period * 2 * math.pi)
