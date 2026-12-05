"""Full-screen transitions from a frozen frame to the live one, and panel reveals."""

from __future__ import annotations

from ..canvas import BOLD, Canvas
from ..theme import mix
from .shaders import hash_noise

_NOISE = "01<>/#%&=+*:"


def fade(new: Canvas, old: Canvas, t: float, background: int, _edge: list[int]) -> None:
    """Calm cross-fade through the background colour."""
    source, amount = (old, t * 2) if t < 0.5 else (new, 2 - t * 2)
    amount = round(amount, 2)
    for y in range(new.height):
        new.ch[y] = source.ch[y][:]
        new.fg[y] = [mix(c & 0xFFFFFF, background, amount) | c & BOLD for c in source.fg[y]]
        new.bg[y] = [mix(c, background, amount) for c in source.bg[y]]


def wipe(new: Canvas, old: Canvas, t: float, _background: int, edge: list[int]) -> None:
    """Diagonal sweep with a bright gradient edge."""
    band = len(edge)
    reach = new.width + new.height * 2 + band
    for y in range(new.height):
        front = int(t * reach) - y * 2
        start = max(0, min(new.width, front))
        new.ch[y][start:] = old.ch[y][start:]
        new.fg[y][start:] = old.fg[y][start:]
        new.bg[y][start:] = old.bg[y][start:]
        for k in range(band):
            x = front - k
            if 0 <= x < new.width:
                new.ch[y][x], new.fg[y][x], new.bg[y][x] = "▌", edge[k], edge[min(k + 1, band - 1)]


def glitch(new: Canvas, old: Canvas, t: float, background: int, edge: list[int]) -> None:
    """The old screen breaks into noise, which settles into the new one."""
    tick = int(t * 16)
    count, colors = len(_NOISE), len(edge)
    for y in range(new.height):
        shift = int((hash_noise(y // 2, tick) - 0.5) * 14 * (1 - t)) if hash_noise(y // 2, tick, 5) > 0.6 else 0
        new_ch, new_fg, new_bg = new.ch[y], new.fg[y], new.bg[y]
        old_ch, old_fg, old_bg = old.ch[y], old.fg[y], old.bg[y]
        for x in range(new.width):
            settle = hash_noise(x, y) * 0.6 + 0.2
            if t < settle - 0.16:
                new_ch[x], new_fg[x], new_bg[x] = old_ch[x], old_fg[x], old_bg[x]
            elif t < settle:
                value = hash_noise(x, y, tick)
                new_ch[x], new_fg[x], new_bg[x] = _NOISE[int(value * (count - 1))], edge[int(value * (colors - 1))], background
        if shift:
            for row in (new_ch, new_fg, new_bg):
                row[:] = row[-shift:] + row[:-shift]


# --- Reveals: how a panel appears. `rect` is x, y, w, h and t goes from 0 to 1. -----------


def reveal_fade(frame: Canvas, rect, t: float, background: int, _edge: list[int]) -> None:
    x, y, w, h = rect
    amount = round(1 - t, 2)
    for row in range(y, min(y + h, frame.height)):
        frame.fg[row][x : x + w] = [mix(c & 0xFFFFFF, background, amount) | c & BOLD for c in frame.fg[row][x : x + w]]
        frame.bg[row][x : x + w] = [mix(c, background, amount) for c in frame.bg[row][x : x + w]]


def reveal_build(frame: Canvas, rect, t: float, background: int, edge: list[int]) -> None:
    """The panel is drawn column by column behind a glowing edge."""
    x, y, w, h = rect
    front = x + int(w * t)
    for row in range(y, min(y + h, frame.height)):
        size = x + w - front
        frame.ch[row][front : x + w] = [" "] * size
        frame.bg[row][front : x + w] = [background] * size
        for k in range(3):
            if x <= front - k < x + w:
                frame.ch[row][front - k] = "█▓▒"[k]
                frame.fg[row][front - k] = edge[min(k * 2, len(edge) - 1)]


def reveal_type(frame: Canvas, rect, t: float, background: int, edge: list[int]) -> None:
    """The panel's characters are typed line by line."""
    x, y, w, h = rect
    shown = int(w * h * t)
    for k, row in enumerate(range(y, min(y + h, frame.height))):
        visible = max(0, min(w, shown - k * w))
        if visible < w:
            frame.ch[row][x + visible : x + w] = [" "] * (w - visible)
            frame.bg[row][x + visible : x + w] = [background] * (w - visible)
            if visible:
                frame.ch[row][x + visible] = "█"
                frame.fg[row][x + visible] = edge[0]
