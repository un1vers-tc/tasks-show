"""Boxes drawn above any style: help, confirmation, notices and the small-terminal message."""

from __future__ import annotations

from .canvas import BOLD, Canvas
from .draw import size
from .theme import THEMES, Palette, make_palette, mix

_KEYS = (
    ("↑ ↓ RePág AvPág", "moverse"), ("Inicio Fin", "primero y último"), ("s", "cambiar orden"),
    ("r", "invertir orden"), ("/", "buscar procesos"), ("u", "solo mis procesos"),
    ("k", "terminar proceso"), ("K", "forzar cierre"), ("m  t", "elegir estilo · tema"), ("v", "girar la cámara"),
    ("+ -", "velocidad de datos"), ("p", "pausar"), ("a", "animaciones sí/no"),
    (":", "escribir un comando"), ("h  q", "ayuda · salir"),
)
_COMMANDS = (
    ("#", "Estilos"), (":estilo <nº>", "o su nombre"), ("", "1 Esencial  2 Neón"), ("", "3 Consola   4 Espectacular"),
    ("", ""), ("#", "Temas"), (":tema <nº>", "o su nombre"),
    *(("", " ".join(f"{i + 1} {seeds[0]}" for i, seeds in list(enumerate(THEMES.values()))[k : k + 3])) for k in (0, 3, 6)),
    (":color #ff7a3d", "tu color"), ("", ""), ("#", "Otros comandos"), (":ayuda  :salir", ""),
)


def box(c: Canvas, w: int, h: int, p: Palette, title: str) -> tuple[int, int]:
    """Centred dialog over a dimmed screen. Returns its top-left corner."""
    for y in range(c.height):
        c.fg[y] = [mix(color & 0xFFFFFF, p.bg, 0.65) for color in c.fg[y]]
        c.bg[y] = [mix(color, p.bg, 0.65) if color >= 0 else color for color in c.bg[y]]
    x, y = (c.width - w) // 2, (c.height - h) // 2
    back = mix(p.panel, p.accent, 0.05)
    c.fill(x, y, w, h, back)
    c.text(x, y, "╭" + "─" * (w - 2) + "╮", p.accent)
    for row in range(y + 1, y + h - 1):
        c.put(x, row, "│", p.accent)
        c.put(x + w - 1, row, "│", p.accent)
    c.text(x, y + h - 1, "╰" + "─" * (w - 2) + "╯", p.accent)
    c.text(x + 3, y, f" {title} ", p.hot | BOLD)
    return x, y


def draw_help(c: Canvas, p: Palette) -> None:
    x, y = box(c, 76, 20, p, "Ayuda")
    c.text(x + 3, y + 2, "Teclas", p.accent | BOLD)
    for i, (key, text) in enumerate(_KEYS):
        c.text(x + 3, y + 3 + i, key, p.strong | BOLD)
        c.text(x + 20, y + 3 + i, text, p.text)
    for i, (key, text) in enumerate(_COMMANDS):
        if key == "#":
            c.text(x + 43, y + 2 + i, text, p.accent | BOLD)
        else:
            c.text(x + 43, y + 2 + i, key, p.strong | BOLD)
            c.text(x + 43 + (17 if key else 0), y + 2 + i, text, p.text)
    c.text(x + 43, y + 17, "Cualquier tecla para cerrar", p.dim)


def draw_confirm(c: Canvas, p: Palette, confirm: tuple) -> None:
    process, _signal, forced = confirm
    x, y = box(c, 56, 9, p, "Forzar cierre" if forced else "Terminar proceso")
    c.text(x + 3, y + 2, process.name, p.strong | BOLD, width=36)
    c.text(x + 3, y + 3, f"PID {process.pid} · {process.user} · {size(process.rss)}", p.text, width=50)
    question = "¿Cerrarlo a la fuerza? Se pierde lo no guardado." if forced else "¿Pedirle que se cierre?"
    c.text(x + 3, y + 5, question, p.text)
    end = c.text(x + 3, y + 7, " Y ", p.bg | BOLD, p.accent)
    end = c.text(end + 1, y + 7, "Sí", p.strong)
    end = c.text(end + 4, y + 7, " N ", p.strong | BOLD, p.select)
    c.text(end + 1, y + 7, "No", p.strong)


PICKER = 2, 1, 36  # column, row and width


def draw_picker(c: Canvas, p: Palette, scene) -> None:
    """Numbered list at the side, so the rest of the screen previews the chosen option."""
    x, y, w = PICKER
    h = len(scene.options) + 5
    back = mix(p.bg, p.accent, 0.07)
    c.fill(x, y, w, h, back)
    c.text(x, y, "┌" + "─" * (w - 2) + "┐", p.accent)
    for row in range(y + 1, y + h - 1):
        c.put(x, row, "│", p.accent)
        c.put(x + w - 1, row, "│", p.accent)
    c.text(x, y + h - 1, "└" + "─" * (w - 2) + "┘", p.accent)
    c.text(x + 2, y, " ESTILO " if scene.mode == "styles" else " TEMA ", p.hot | BOLD)
    for i, (name, label) in enumerate(scene.options):
        row, chosen = y + 2 + i, i == scene.option
        if chosen:
            c.fill(x + 1, row, w - 2, 1, p.select)
        c.text(x + 3, row, str(i + 1), p.accent | BOLD)
        c.text(x + 6, row, label, (p.strong | BOLD) if chosen else p.text)
        if scene.mode == "themes":
            ramp = make_palette(name, scene.style.id).ramp
            for k in range(10):
                c.put(x + w - 13 + k, row, "█", ramp[k * 7])
    c.text(x + 3, y + h - 2, "↑↓ ver · nº o Intro · Esc volver", p.dim, width=w - 4)


def draw_toast(c: Canvas, p: Palette, text: str, shown: float) -> None:
    """Notice that slides in from the right edge."""
    text = f"  {text}  "[: c.width - 4]
    x = c.width - round((len(text) + 2) * shown)
    c.text(x, 2, text, p.bg | BOLD, p.accent)


def draw_too_small(c: Canvas, p: Palette, width: int, height: int) -> None:
    lines = ("Terminal pequeña", f"Mínimo {width}x{height}", f"Ahora {c.width}x{c.height}")
    for i, line in enumerate(lines):
        y = c.height // 2 - 1 + i
        c.text(max(0, (c.width - len(line)) // 2), y, line, p.accent | BOLD if i == 0 else p.text)
