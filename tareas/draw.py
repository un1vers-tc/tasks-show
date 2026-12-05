"""Drawing toolkit shared by the styles: text formats, bars, charts, big digits and pixel art."""

from __future__ import annotations

from .canvas import BOLD, PIXEL, Canvas

# --- Formats (Spanish decimal comma) -------------------------------------------------------


def decimal(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def size(value: float) -> str:
    """Bytes as a short human figure: 512 B, 1,4 GB."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1000 or unit == "TB":
            return f"{decimal(value) if value < 10 and unit != 'B' else round(value)} {unit}"
        value /= 1024
    return ""


def duration(seconds: float) -> str:
    minutes = int(seconds) // 60
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    if days:
        return f"{days} d {hours} h"
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


# --- Bars ------------------------------------------------------------------------------------

_EIGHTHS = " ▏▎▍▌▋▊▉"


def thin_bar(c: Canvas, x: int, y: int, w: int, fraction: float, fg: int, track: int) -> None:
    """Elegant line bar with half-cell resolution."""
    halves = round(max(0.0, min(1.0, fraction)) * w * 2)
    full = halves // 2
    c.text(x, y, "━" * w, track)
    c.text(x, y, "━" * full, fg)
    if halves % 2:
        c.put(x + full, y, "╸", fg)


def block_bar(c: Canvas, x: int, y: int, w: int, fraction: float, ramp: list[int], track: int) -> None:
    """Solid bar with eighth-cell resolution and a gradient along its length."""
    eighths = round(max(0.0, min(1.0, fraction)) * w * 8)
    full, rest = eighths // 8, eighths % 8
    c.fill(x, y, w, 1, track)
    for i in range(full):
        c.put(x + i, y, "█", ramp[8 + i * 50 // w])
    if rest:
        c.put(x + full, y, _EIGHTHS[rest], ramp[8 + full * 50 // w], track)


def cell_bar(c: Canvas, x: int, y: int, w: int, fraction: float, fg: int, track: int) -> None:
    """Retro bar made of shaded cells."""
    full = round(max(0.0, min(1.0, fraction)) * w)
    c.text(x, y, "█" * full, fg)
    c.text(x + full, y, "░" * (w - full), track)


def core_row(c: Canvas, x: int, y: int, w: int, loads: list[float], ramp: list[int]) -> None:
    """Every core as one small column; cores are averaged if they do not fit."""
    if not loads or w <= 0:
        return
    if len(loads) > w:
        loads = [sum(part) / len(part) for part in (loads[i * len(loads) // w : (i + 1) * len(loads) // w] for i in range(w))]
    wide = max(1, min(3, (w + 1) // len(loads) - 1)) if w >= len(loads) * 2 - 1 else 1
    step = wide + 1 if w >= len(loads) * 2 - 1 else 1
    for i, load in enumerate(loads):
        level = max(0, min(7, int(load / 100 * 7.99)))
        c.text(x + i * step, y, "▁▂▃▄▅▆▇█"[level] * wide, ramp[10 + level * 6])


# --- Charts ------------------------------------------------------------------------------------

_LEFT = (0, 0x40, 0x44, 0x46, 0x47)
_RIGHT = (0, 0x80, 0xA0, 0xB0, 0xB8)


def sample_history(history, count: int, phase: float) -> list[float]:
    """`count` points (two per sample), oldest first, sliding smoothly as phase goes 0..1."""
    data = list(history)[-(count // 2 + 3) :]
    last = len(data) - 1
    out = []
    for i in range(count):
        pos = last - 1 + phase - (count - 1 - i) / 2
        if pos < 0:
            out.append(0.0)
            continue
        k = int(pos)
        a = data[min(k, last)]
        out.append(a + (data[min(k + 1, last)] - a) * (pos - k))
    return out


def chart(c: Canvas, x: int, y: int, w: int, h: int, history, top: float, phase: float, colors: list[int]) -> None:
    """Filled braille chart. Colour depends on height, so peaks glow."""
    if w <= 0 or h <= 0:
        return
    scale = h * 4 / max(top, 1e-9)
    dots = [min(h * 4, round(v * scale)) for v in sample_history(history, w * 2, phase)]
    for row in range(h):
        floor = (h - 1 - row) * 4
        line = []
        for i in range(0, w * 2, 2):
            a, b = dots[i] - floor, dots[i + 1] - floor
            bits = _LEFT[a if 0 < a < 4 else 4 if a >= 4 else 0] | _RIGHT[b if 0 < b < 4 else 4 if b >= 4 else 0]
            line.append(chr(0x2800 + bits) if bits else " ")
        if row == h - 1:  # a baseline keeps quiet charts visible
            line = ["⣀" if char == " " else char for char in line]
        c.text(x, y + row, "".join(line), colors[min(63, 12 + (h - row) * 50 // (h + 1))])


# --- Pixel art (two square pixels per cell) -------------------------------------------------------


class Pixels:
    """Pixel buffer drawn with half blocks. None is transparent."""

    def __init__(self, width: int, height: int):
        self.width, self.height = width, height + height % 2
        self.rows: list[list[int | None]] = [[None] * width for _ in range(self.height)]

    def set(self, x: int, y: int, color: int) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.rows[y][x] = color

    def blit(self, c: Canvas, x: int, y: int) -> None:
        for row in range(0, self.height, 2):
            for i, (top, bottom) in enumerate(zip(self.rows[row], self.rows[row + 1])):
                if top is not None and bottom is not None:
                    if top == bottom:
                        c.put(x + i, y + row // 2, "█", top | PIXEL, top)
                    else:
                        c.put(x + i, y + row // 2, "▀", top | PIXEL, bottom)
                elif top is not None:
                    c.put(x + i, y + row // 2, "▀", top)
                elif bottom is not None:
                    c.put(x + i, y + row // 2, "▄", bottom)


_FONT = {
    "0": "111101101101111", "1": "110010010010111", "2": "111001111100111",
    "3": "111001111001111", "4": "101101111001001", "5": "111100111001111", "6": "111100111101111",
    "7": "111001001001001", "8": "111101111101111", "9": "111101111001111", "%": "101001010100101",
    ",": "00011", "T": "111010010010010", "A": "111101111101101", "R": "111101110101101",
    "E": "111100110100111", "S": "111100111001111", " ": "000000000000000",
}


def big_width(text: str, scale: int = 1) -> int:
    return sum(len(_FONT[char]) // 5 + 1 for char in text) * scale - scale


def big_text(c: Canvas, x: int, y: int, text: str, colors: list[int], scale: int = 1) -> int:
    """Large 3x5-pixel text, coloured along its width. Takes 3 rows at scale 1."""
    if c.plain:
        return c.text(x, y + 1, text, colors[0] | BOLD)
    width = big_width(text, scale)
    pixels = Pixels(width, 5 * scale)
    left = 0
    for char in text:
        glyph = _FONT[char]
        columns = len(glyph) // 5
        for i, bit in enumerate(glyph):
            if bit == "1":
                px, py = left + i % columns * scale, i // columns * scale
                for dx in range(scale):
                    color = colors[(px + dx) * (len(colors) - 1) // max(1, width)]
                    for dy in range(scale):
                        pixels.set(px + dx, py + dy, color)
        left += (columns + 1) * scale
    pixels.blit(c, x, y)
    return x + width


def prism(pixels: Pixels, x: int, base: int, half: int, height: int, top: int, left: int, right: int) -> None:
    """Isometric block: a lit top and two shaded faces. `base` is the lowest pixel row."""
    for dx in range(half * 2):
        depth = (dx if dx < half else half * 2 - 1 - dx) // 2  # the 2:1 isometric slope
        low = base - (half - 1) // 2 + depth
        roof = low - height
        for y in range(roof + 1, low + 1):
            pixels.set(x + dx, y, left if dx < half else right)
        for y in range(roof - depth * 2, roof + 1):
            pixels.set(x + dx, y, top)
