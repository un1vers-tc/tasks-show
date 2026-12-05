"""HUD panels painted as pixels. The same drawing code serves real images and coloured blocks.

Positions are in terminal cells. With blocks a cell is only 1x2 pixels, so small text is left as notes
that the style writes with the terminal's own letters.
"""

from __future__ import annotations

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from ..theme import Palette, mix
from . import font
from .city import rgb


def curve(history, count: int, steps: int, phase: float) -> list[float]:
    """The last `count` samples as a smooth line (Catmull-Rom), sliding as phase goes 0..1."""
    data = list(history)[-(count + 4) :]
    data = [data[0]] * (count + 4 - len(data)) + data
    points = []
    for i in range(steps + 1):
        position = 1 + phase + i / steps * (count - 0.001)
        k = min(int(position), len(data) - 3)
        u = position - k
        a, b, c, d = data[max(0, k - 1)], data[k], data[k + 1], data[k + 2]
        value = b + 0.5 * u * (c - a + u * (2 * a - 5 * b + 4 * c - d + u * (3 * (b - c) + d - a)))
        points.append(max(0.0, value))
    return points


class Ink:
    """One panel: a translucent picture plus the notes written over it."""

    def __init__(self, w: int, h: int, cell: tuple[int, int], p: Palette, back: int, blocks: bool):
        self.w, self.h, self.p, self.blocks = w, h, p, blocks
        self.cw, self.ch = cell
        self.k = max(1, round(self.ch / 10))
        self.back = back
        self.image = Image.new("RGBA", (w * self.cw, h * self.ch), (*rgb(back), 240 if blocks else 0))
        self.draw = ImageDraw.Draw(self.image)
        self.inset = 0 if blocks else self.k * 2  # air between panels
        if not blocks:
            self.draw.rectangle((0, self.inset, self.image.width - 1, self.image.height - 1 - self.inset), fill=(*rgb(back), 214))
        self.notes: list[tuple[int, int, str, int]] = []

    def frame(self, title: str, extra: str = "") -> None:
        w, h, p = self.image.width, self.image.height, self.p
        line = mix(self.back, p.accent, 0.42)
        if self.blocks:
            self.notes.append((0, 0, "┌" + "─" * (self.w - 2) + "┐", line))
            self.notes.append((0, self.h - 1, "└" + "─" * (self.w - 2) + "┘", line))
            for y in range(1, self.h - 1):
                self.notes += [(0, y, "│", line), (self.w - 1, y, "│", line)]
            self.notes.append((2, 0, f" {title} ", p.accent))
            if extra and len(extra) + len(title) + 8 < self.w:
                self.notes.append((self.w - len(extra) - 4, 0, f" {extra} ", p.dim))
            return
        k = self.k
        a, b = self.inset, h - 1 - self.inset
        self.draw.rectangle((0, a, w - 1, b), outline=(*rgb(line), 255), width=max(1, k // 2))
        tick = k * 5
        for x, y, dx, dy in (0, a, 1, 1), (w - 1, a, -1, 1), (0, b, 1, -1), (w - 1, b, -1, -1):
            for u, v in ((x + dx * tick, y + dy * (k - 1)), (x + dx * (k - 1), y + dy * tick)):
                self.draw.rectangle((min(x, u), min(y, v), max(x, u), max(y, v)), fill=(*rgb(p.accent), 255))
        # A small solid square, the title and a fine rule under them.
        self.draw.rectangle((k * 5, k * 7, k * 8 - 1, k * 12 - 1), fill=(*rgb(p.accent), 255))
        self._paint(k * 10, k * 7, font.mask(title, k, True), p.strong)
        if extra:
            mask = font.mask(extra, k, True)
            self._paint(w - k * 5 - mask.width, k * 7, mask, p.dim)

    def _paint(self, x: int, y: int, mask, color: int) -> None:
        self.image.paste((*rgb(color), 255), (round(x), round(y)), mask)

    def text(self, x: float, y: float, text: str, color: int, right: bool = False, small: bool = False, width: float = 99) -> None:
        """A line of text. With `right`, x is where it ends."""
        if self.blocks:
            width = int(min(width, x if right else self.w - 1 - x))
            text = text if len(text) <= width else text[: max(0, width - 1)] + "…"
            self.notes.append((int(x) - (len(text) if right else 0), int(y), text, color))
            return
        if not small:
            text = font.fit(text, round(width * self.cw), self.k)
        mask = font.mask(text, self.k, small)
        left = x * self.cw - (mask.width if right else 0)
        self._paint(left, y * self.ch + (self.ch - (5 if small else 7) * self.k) / 2, mask, color)

    def big(self, x: float, y: float, text: str, rows: float = 2, unit: str = "%") -> float:
        """Large digits with a vertical gradient. Returns the column after them."""
        scale = max(1, int(rows * self.ch / 5))
        mask = font.mask(text, scale, True)
        shade = Image.new("RGB", (1, 5))
        shade.putdata([rgb(mix(mix(self.p.hot, 0xFFFFFF, 0.3), self.p.accent, i / 4)) for i in range(5)])
        shade = shade.resize(mask.size, Image.NEAREST)
        self.image.paste(shade, (round(x * self.cw), round(y * self.ch)), mask)
        end = x + mask.width / self.cw
        if not unit:
            return end
        if self.blocks:
            self.notes.append((int(end) + 1, int(y), unit, self.p.accent))
            return end + 2
        sign = font.mask(unit, max(self.k, scale * 5 // 14))
        self._paint(end * self.cw + scale, y * self.ch, sign, self.p.accent)
        return end + (sign.width + scale) / self.cw

    def bar(self, x: float, y: float, w: float, fraction: float, color: int) -> None:
        """Segmented bar that brightens along its length."""
        if self.blocks:
            full = round(max(0.0, min(1.0, fraction)) * w)
            self.notes += [(int(x), int(y), "▬" * full, color), (int(x) + full, int(y), "▬" * (int(w) - full), mix(self.back, color, 0.25))]
            return
        k, left, top = self.k, x * self.cw, y * self.ch + self.ch * 0.22
        step = k * 4
        count = int(w * self.cw // step)
        lit = fraction * count
        for i in range(count):
            level = max(0.0, min(1.0, lit - i))
            tone = mix(mix(self.back, color, 0.18), mix(color, self.p.hot, i / count * 0.7), round(level, 2))
            self.draw.rectangle((left + i * step, top, left + i * step + k * 3 - 1, top + self.ch * 0.56), fill=(*rgb(tone), 255))

    def chart(self, x: float, y: float, w: float, h: float, points: list[float], color: int, fill: float = 0.5, grid: bool = True) -> None:
        """Antialiased line with a gradient underneath and a soft glow. Points go from 0 to 1."""
        left, top = round(x * self.cw), round(y * self.ch)
        width, height = round(w * self.cw), round(h * self.ch)
        if width < 2 or height < 2:
            return
        over = 4 if self.blocks else 2
        if grid and not self.blocks:
            faint = (*rgb(mix(self.back, color, 0.16)), 255)
            for i in range(5):
                gy = top + round(i * (height - 1) / 4)
                for gx in range(left, left + width, self.k * 4):
                    self.draw.rectangle((gx, gy, gx + self.k - 1, gy), fill=faint)
        big = width * over, height * over
        pad = over * (1 if self.blocks else self.k * 2)
        line = [(i * big[0] / (len(points) - 1), big[1] - pad - min(1.0, v) * (big[1] - pad * 2)) for i, v in enumerate(points)]
        area = Image.new("L", big)
        ImageDraw.Draw(area).polygon([(0, big[1]), *line, (big[0], big[1])], fill=255)
        area = area.resize((width, height), Image.BOX)
        slope = Image.linear_gradient("L").transpose(Image.FLIP_TOP_BOTTOM).resize((width, height))
        area = ImageChops.multiply(area, slope.point([round((12 + v * 0.95) * fill) for v in range(256)]))
        place = left, top
        self.image.paste((*rgb(color), 255), place, area)
        stroke = Image.new("L", big)
        pen = ImageDraw.Draw(stroke)
        thick = over if self.blocks else max(3, round(self.k * over * 0.9))
        pen.line(line, fill=255, width=thick, joint="curve")
        stroke = stroke.resize((width, height), Image.BOX)
        if not self.blocks:
            glow = stroke.filter(ImageFilter.GaussianBlur(self.k * 2.2)).point([min(255, v * 2) for v in range(256)])
            self.image.paste((*rgb(color), 255), place, glow)
        self.image.paste((*rgb(mix(color, self.p.hot, 0.45)), 255), place, stroke)
        if not self.blocks:  # the newest value
            cx, cy = left + width - 1, top + line[-1][1] / over
            r = self.k * 1.5
            self.draw.rectangle((cx - r, cy - r, cx + r, cy + r), fill=(*rgb(mix(self.p.hot, 0xFFFFFF, 0.5)), 255))
