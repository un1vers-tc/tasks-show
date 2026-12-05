"""Colour themes. Every colour on screen is derived from the active theme's few seeds.

Colours are plain ints (0xRRGGBB) because the renderer handles thousands per second.
"""

from __future__ import annotations

import colorsys
import re
import unicodedata
from functools import lru_cache

# name: (Spanish name, accent, second hue for gradients, hot highlight)
THEMES: dict[str, tuple[str, int, int, int]] = {
    "orange": ("naranja", 0xFF8A3D, 0xFF5C8A, 0xFFE6D0),
    "blue": ("azul", 0x4F9CFF, 0x7C6CFF, 0xDCEAFF),
    "green": ("verde", 0x2FE37A, 0x2FD9C0, 0xDCFFE8),
    "purple": ("morado", 0xA46BFF, 0xFF5FD2, 0xF4DEFF),
    "red": ("rojo", 0xFF4D5E, 0xFF8A4D, 0xFFDEDC),
    "cyan": ("cian", 0x2FD9E6, 0x4F8DFF, 0xD8FBFF),
    "pink": ("rosa", 0xFF6FB5, 0xB97BFF, 0xFFE0F0),
    "amber": ("ámbar", 0xFFB627, 0xFF7A2F, 0xFFF0C8),
}


def fold(text: str) -> str:
    """Lower case without accents, to compare names."""
    return "".join(c for c in unicodedata.normalize("NFD", text.strip().lower()) if not unicodedata.combining(c))


def resolve_color(text: str) -> str | None:
    """A custom colour such as "#ff7a3d", "ff7a3d" or "#f73", in its full form."""
    text = text.strip().lower().removeprefix("#")
    if re.fullmatch("[0-9a-f]{3}", text):
        text = "".join(c * 2 for c in text)
    return "#" + text if re.fullmatch("[0-9a-f]{6}", text) else None


def resolve_theme(text: str) -> str | None:
    """Accept the number, the English id, the Spanish name or a custom "#rrggbb" colour."""
    text = fold(text)
    if text.startswith("#"):
        return resolve_color(text)
    if text.isdecimal():
        return list(THEMES)[int(text) - 1] if 1 <= int(text) <= len(THEMES) else None
    return next((name for name, seeds in THEMES.items() if text in (name, fold(seeds[0]))), None)


@lru_cache(maxsize=64)
def theme_seeds(theme: str) -> tuple[str, int, int, int]:
    """The seeds of a named theme, or a whole theme worked out from one colour."""
    if theme in THEMES:
        return THEMES[theme]
    value = int(theme[1:], 16)
    hue, light, full = colorsys.rgb_to_hls(*((value >> shift & 255) / 255 for shift in (16, 8, 0)))

    def color(h: float, l: float, s: float) -> int:
        r, g, b = (round(part * 255) for part in colorsys.hls_to_rgb(h % 1, l, s))
        return r << 16 | g << 8 | b

    # Very dark or very light colours are brought to where they can be read and still shine.
    accent = value if 0.45 <= light <= 0.78 else color(hue, max(0.45, min(0.78, light)), full)
    return theme, accent, color(hue - 0.07, 0.64, full), color(hue, 0.92, full)


@lru_cache(maxsize=65536)
def mix(a: int, b: int, t: float) -> int:
    """Blend colour a towards b (t from 0 to 1)."""
    if t <= 0:
        return a
    if t >= 1:
        return b
    ar, ag, ab = a >> 16, a >> 8 & 255, a & 255
    br, bg, bb = b >> 16, b >> 8 & 255, b & 255
    return (
        int(ar + (br - ar) * t) << 16 | int(ag + (bg - ag) * t) << 8 | int(ab + (bb - ab) * t)
    )


def gradient(stops: list[int], size: int) -> list[int]:
    """Sample `size` colours evenly along the given colour stops."""
    last = len(stops) - 1
    out = []
    for i in range(size):
        pos = i / max(1, size - 1) * last
        k = min(int(pos), last - 1)
        out.append(mix(stops[k], stops[k + 1], round(pos - k, 3)))
    return out


# How strongly each style tints its neutral tones: (darkest tone, tint, text whiteness)
_BASES = {
    "essential": (0x0F1115, 0.025, 0xE8EAEE),
    "neon": (0x090612, 0.05, 0xF6F2FF),
    "console": (0x030504, 0.02, 0xE6F2EA),
    "spectacular": (0x0B0709, 0.04, 0xFFF4EA),
}


class Palette:
    """All colours a style needs, as attributes."""

    SLOTS = ("bg", "panel", "track", "line", "dim", "text", "strong", "accent", "accent2", "hot", "select", "deep")
    __slots__ = SLOTS + ("ramp",)

    def __init__(self, values: dict[str, int]):
        for name in self.SLOTS:
            setattr(self, name, values[name])
        # From quiet to hot: used for load levels and gradients.
        self.ramp = gradient([mix(self.accent, self.bg, 0.45), self.accent, self.accent2, self.hot], 64)

    def level(self, fraction: float) -> int:
        return self.ramp[max(0, min(63, int(fraction * 63)))]


def make_palette(theme: str, style: str) -> Palette:
    _, accent, accent2, hot = theme_seeds(theme)
    base, tint, white = _BASES[style]
    bg = mix(base, accent, tint)
    # Consola is monochrome phosphor, so its text takes much more of the accent.
    ink = {"essential": 0.06, "neon": 0.12, "console": 0.55, "spectacular": 0.10}[style]
    text = mix(white, accent, ink)
    return Palette(
        {
            "bg": bg,
            "panel": mix(bg, accent, 0.035),
            "track": mix(bg, accent if style != "essential" else text, 0.13),
            "line": mix(bg, accent if style != "essential" else text, 0.22 if style == "essential" else 0.38),
            "dim": mix(bg, text, 0.56),
            "text": mix(bg, text, 0.86),
            "strong": text,
            "accent": accent,
            "accent2": accent2 if style != "console" else mix(accent, hot, 0.45),
            "hot": hot,
            "select": mix(bg, accent, 0.30),
            "deep": mix(bg, accent, 0.10),
        }
    )


def blend_palettes(a: Palette, b: Palette, t: float) -> Palette:
    """Intermediate palette, so a theme change morphs instead of jumping."""
    t = round(t, 3)
    return Palette({name: mix(getattr(a, name), getattr(b, name), t) for name in Palette.SLOTS})
