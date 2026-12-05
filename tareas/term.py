"""Terminal capabilities: how many colours and which characters are safe to use."""

from __future__ import annotations

import os

# Terminals that support 24-bit colour but do not always export COLORTERM (ssh, sudo...).
_TRUECOLOR_TERMS = ("kitty", "alacritty", "foot", "ghostty", "wezterm", "direct", "contour")


def detect_colors(env=None) -> str:
    """Return "truecolor", "256" or "standard" (8/16 colours)."""
    env = os.environ if env is None else env
    term = env.get("TERM", "").lower()
    if term in ("linux", "dumb", "", "vt100", "vt220"):
        return "standard"
    if env.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return "truecolor"
    if any(name in term for name in _TRUECOLOR_TERMS):
        return "truecolor"
    if "256" in term or term.startswith(("tmux", "screen")):
        return "256"
    return "standard"


def detect_glyphs(env=None) -> str:
    """Return "full" (braille and eighth blocks), "tty" (Linux console font) or "ascii"."""
    env = os.environ if env is None else env
    charset = env.get("LC_ALL") or env.get("LC_CTYPE") or env.get("LANG") or ""
    # An empty locale (or C/POSIX) is common in containers, where UTF-8 still works.
    if charset and charset not in ("C", "POSIX") and "utf" not in charset.lower():
        return "ascii"
    return "tty" if env.get("TERM") == "linux" else "full"


def _table(source: str, target: str, dots: str) -> dict[int, str]:
    """Map each source character to its replacement; `dots` covers braille by density."""
    assert len(source) == len(target)
    table = {ord(a): b for a, b in zip(source, target)}
    table.update({0x2800 + code: dots[bin(code).count("1")] for code in range(256)})
    return table


# One-to-one substitutions, applied when a line is sent to the terminal.
GLYPH_TABLES = {
    # The Linux console font has box drawing and half blocks, but no braille or eighth blocks.
    "tty": _table(
        "▁▂▃▅▆▇" "▏▎▍▌▋▊▉" "╭╮╰╯━╸╺┃" "●○◆▸▾▴✓✕…↓↑",
        "__▄▄██" " ░░▒▒▓▓" "┌┐└┘─- │" "*o*>v^+x.v^",
        " ..░▒▒▓██",
    ),
    "ascii": _table(
        "▁▂▃▅▆▇" "▏▎▍▌▋▊▉" "█▓▒░▀▄" "╭╮╰╯┌┐└┘├┤┬┴┼" "─━═╸╺│┃║" "●○◆▸▾▴✓✕…↓↑·¿¡°»«áéíóúüñÁÉÍÓÚÜÑ",
        "__-=+#" " --==##" "##=.\"_" "+++++++++++++" "---- |||" "*o*>v^+x.v^-?!o><aeiouunAEIOUUN",
        " ..::++##",
    ),
}
