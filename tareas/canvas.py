"""A grid of character cells, and the conversion of its lines into Textual strips.

Each row is three parallel lists (characters, foregrounds, backgrounds). That keeps
drawing, comparing and copying rows fast enough for animation in pure Python.
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache

from rich.color import Color
from rich.segment import Segment
from rich.style import Style
from textual.strip import Strip

from .term import GLYPH_TABLES

CLEAR = -1  # "no background": effects may paint behind this cell
SEE_THROUGH = -2  # the terminal's own background: a picture shows through this cell
BOLD = 1 << 24  # flag added to a foreground colour
PIXEL = 1 << 25  # flag: this cell is a picture, so its colours must not be adjusted for reading


@lru_cache(maxsize=4096)
def _safe_char(char: str) -> str:
    """Replace characters that would break the one-cell grid (control, combining, wide)."""
    if unicodedata.category(char)[0] in "CM" or unicodedata.east_asian_width(char) in "WF":
        return "?"
    return char


def clean(text: str) -> str:
    """Make arbitrary text (process names, command lines) safe to draw."""
    return text if text.isascii() and text.isprintable() else "".join(map(_safe_char, text))


@lru_cache(maxsize=8192)
def to_256(color: int) -> int:
    """Nearest of the 256 standard colours, choosing between the colour cube and the greys."""
    rgb = color >> 16 & 255, color >> 8 & 255, color & 255
    steps = (0, 95, 135, 175, 215, 255)
    near = [min(range(6), key=lambda i: abs(steps[i] - part)) for part in rgb]
    grey = max(0, min(23, round((sum(rgb) / 3 - 8) / 10)))

    def distance(other) -> int:
        return sum((a - b) ** 2 for a, b in zip(rgb, other))

    if distance([steps[i] for i in near]) <= distance([8 + grey * 10] * 3):
        return 16 + near[0] * 36 + near[1] * 6 + near[2]
    return 232 + grey


class Canvas:
    plain = False  # set on terminals without block characters: large text is written normally

    def __init__(self, width: int, height: int):
        self.width, self.height = width, height
        self.ch = [[" "] * width for _ in range(height)]
        self.fg = [[0] * width for _ in range(height)]
        self.bg = [[CLEAR] * width for _ in range(height)]

    def copy(self) -> "Canvas":
        other = Canvas.__new__(Canvas)
        other.width, other.height = self.width, self.height
        other.ch = [row[:] for row in self.ch]
        other.fg = [row[:] for row in self.fg]
        other.bg = [row[:] for row in self.bg]
        return other

    def fill(self, x: int, y: int, w: int, h: int, bg: int = CLEAR) -> None:
        """Erase a rectangle."""
        x2, y2 = min(self.width, x + w), min(self.height, y + h)
        x, y = max(0, x), max(0, y)
        size = x2 - x
        if size <= 0:
            return
        for row in range(y, y2):
            self.ch[row][x:x2] = [" "] * size
            self.fg[row][x:x2] = [0] * size
            self.bg[row][x:x2] = [bg] * size

    def text(self, x: int, y: int, text: str, fg: int, bg: int | None = None, width: int | None = None) -> int:
        """Write text, clipped to the canvas (and to `width`). Returns the x after the text."""
        if width is not None and len(text) > width:
            text = text[: max(0, width - 1)] + "…" if width > 0 else ""
        end = x + len(text)
        if 0 <= y < self.height and end > 0 and x < self.width:
            if x < 0:
                text, x = text[-x:], 0
            text = text[: self.width - x]
            size = len(text)
            self.ch[y][x : x + size] = text
            self.fg[y][x : x + size] = [fg] * size
            if bg is not None:
                self.bg[y][x : x + size] = [bg] * size
        return end

    def put(self, x: int, y: int, char: str, fg: int, bg: int | None = None) -> None:
        if 0 <= y < self.height and 0 <= x < self.width:
            self.ch[y][x] = char
            self.fg[y][x] = fg
            if bg is not None:
                self.bg[y][x] = bg


# --- Colours and styles ------------------------------------------------------------------


class Encoder:
    """Turns rows of cells into strips for the terminal's colour and glyph capabilities."""

    def __init__(self, colors: str = "truecolor", glyphs: str = "full"):
        self.glyphs = glyphs
        self.table = GLYPH_TABLES.get(glyphs)
        self.basic = colors == "standard"
        self.indexed = colors == "256"
        self._styles: dict[tuple[int, int], Style] = {}

    def _style(self, fg: int, bg: int) -> Style:
        key = (fg, bg)
        style = self._styles.get(key)
        if style is None:
            if len(self._styles) > 20000:  # gradients create many pairs; keep memory bounded
                self._styles.clear()
            if self.basic and bg >= 0:
                style = self._basic(fg, bg)
            else:
                color, back = (
                    Color.default() if c < 0
                    else Color.from_ansi(to_256(c & 0xFFFFFF)) if self.indexed
                    else Color.from_rgb(c >> 16 & 255, c >> 8 & 255, c & 255)
                    for c in (fg, bg)
                )
                style = Style(color=color, bgcolor=back, bold=bool(fg & BOLD))
            self._styles[key] = style
        return style

    @staticmethod
    def _basic(fg: int, bg: int) -> Style:
        """8-colour terminals: keep hues, and never let text vanish into the background."""

        def hue(color: int) -> int:
            parts = color >> 16 & 255, color >> 8 & 255, color & 255
            high = max(parts)
            if high - min(parts) < high * 0.35:
                return 7
            return sum(1 << i for i, part in enumerate(parts) if part > high * 0.62)

        bright_bg = max(bg >> 16, bg >> 8 & 255, bg & 255) > 60
        back = hue(bg) if bright_bg else 0
        front = 0 if bright_bg else hue(fg)
        if fg & PIXEL:
            visible = max(fg >> 16 & 255, fg >> 8 & 255, fg & 255) > 60
            return Style(color=Color.from_ansi(hue(fg) if visible else 0), bgcolor=Color.from_ansi(back))
        light = max(fg >> 16 & 255, fg >> 8 & 255, fg & 255) > 200
        return Style(
            color=Color.from_ansi(front), bgcolor=Color.from_ansi(back), bold=bool(fg & BOLD) or (light and not bright_bg)
        )

    def strip(self, ch: list[str], fg: list[int], bg: list[int]) -> Strip:
        """Merge equal neighbours into segments. Blank cells ignore the foreground."""
        segments = []
        text = "".join(ch)
        if self.table:
            text = text.translate(self.table)
        start, run_fg, run_bg, size = 0, -1, bg[0], len(ch)
        for i in range(size):
            cell_bg = bg[i]
            if cell_bg != run_bg:
                segments.append(Segment(text[start:i], self._style(max(run_fg, 0), run_bg)))
                start, run_bg = i, cell_bg
                run_fg = fg[i] if ch[i] != " " else -1
            elif ch[i] != " " and fg[i] != run_fg:
                if run_fg == -1:
                    run_fg = fg[i]
                else:
                    segments.append(Segment(text[start:i], self._style(run_fg, run_bg)))
                    start, run_fg = i, fg[i]
        segments.append(Segment(text[start:], self._style(max(run_fg, 0), run_bg)))
        return Strip(segments, size)
