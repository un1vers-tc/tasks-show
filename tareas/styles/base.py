"""What every style shares: panels, the process table and the bottom bar."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from ..canvas import BOLD, Canvas
from ..draw import chart, decimal, duration, size
from ..fx import transitions
from ..state import SORT_NAMES
from ..theme import mix, theme_seeds

STATES = {"R": "Activo", "S": "En espera", "D": "Disco", "I": "Inactivo", "T": "Detenido", "t": "Detenido", "Z": "Zombi"}


@dataclass
class Panel:
    name: str
    rect: tuple[int, int, int, int]
    draw: Callable[[Canvas, int, int, int, int], None]
    on: frozenset[str]  # what makes it redraw: "data", "ui", "clock", "chart" or a group of values


class Style:
    id = name = ""
    default_theme = "blue"
    tau = 0.12  # how quickly numbers and bars settle
    fps = 20
    live = False  # has a continuous background
    direct = False  # every cell changes all the time, so frames skip Textual on their way to the terminal
    seamless = False  # brings its own opening and arrival animations
    in_intro = False
    available = True
    picture = None  # an image to show under the cells
    wants_gpu = wants_connections = False
    transition = staticmethod(transitions.fade)
    reveal = staticmethod(transitions.reveal_fade)
    headers = ("PID", "USUARIO", "CPU%", "MEM%", "RSS", "E", "COMANDO")

    state_header = "ESTADO"

    def __init__(self, scene):
        self.s = scene
        self.panels: list[Panel] = []

    # --- For each style to define ---------------------------------------------------------------

    def build(self, w: int, h: int) -> None:
        """Lay out the panels for this terminal size."""
        raise NotImplementedError

    def start(self, animate: bool = True) -> None:
        """Called when the style appears (only for seamless styles)."""

    def skip(self) -> None:
        """Finish the style's own opening animation."""

    def effects(self, frame: Canvas) -> None:
        """Paint continuous effects behind the panels."""

    def intro(self, frame: Canvas, t: float) -> None:
        """Opening animation, t from 0 to 1."""

    # --- Shared pieces -----------------------------------------------------------------------------

    def panel(self, name: str, rect, draw, *on: str) -> None:
        self.panels.append(Panel(name, rect, draw, frozenset(on)))

    @property
    def clock(self) -> str:
        return time.strftime("%H:%M:%S")

    @property
    def uptime(self) -> str:
        return duration(time.time() - self.s.data.boot)

    def sensors(self) -> list[str]:
        """Frequency, temperature and load, whichever exist."""
        s = self.s.data.latest
        parts = [f"{decimal(s.freq / 1000)} GHz"] if s.freq else []
        if s.temp is not None:
            parts.append(f"{s.temp:.0f} °C")
        return parts + [f"carga {decimal(s.load[0])}"]

    def fit(self, parts: list[str], width: int, separator: str = " · ") -> str:
        """Join as many parts as fit."""
        text = ""
        for part in parts:
            longer = f"{text}{separator}{part}" if text else part
            if len(longer) > width:
                break
            text = longer
        return text

    def cpu_chart(self, c: Canvas, x: int, y: int, w: int, h: int, ramp: list[int]) -> None:
        """CPU history, labelled with the value its top edge stands for."""
        s = self.s
        chart(c, x, y, w, h, s.data.history["cpu"], s.springs["cpu.scale"], s.phase, ramp)
        if h >= 3:
            c.text(x, y, f"{s.springs['cpu.scale']:.0f}%", s.p.dim)

    def frame_box(self, c: Canvas, x: int, y: int, w: int, h: int, title: str) -> None:
        """Plain rounded panel border with its title."""
        p = self.s.p
        c.text(x, y, "╭" + "─" * (w - 2) + "╮", p.line)
        for row in range(y + 1, y + h - 1):
            c.put(x, row, "│", p.line)
            c.put(x + w - 1, row, "│", p.line)
        c.text(x, y + h - 1, "╰" + "─" * (w - 2) + "╯", p.line)
        c.text(x + 2, y, f" {title} ", p.text | BOLD)

    def table(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        """Process table: a header row and the visible processes."""
        s, p, items = self.s, self.s.p, self.s.list
        items.page = max(1, h - 1)
        items.scroll()
        roomy = w >= 96
        user_w, state_w = (10 if w >= 60 else 6), (9 if roomy else 1)
        pid_w = max(5, len(str(max((proc.pid for proc in items.rows), default=0))))
        # (title, width, align right, sort key)
        columns = [
            (self.headers[0], pid_w, True, "pid"), (self.headers[1], user_w, False, None), (self.headers[2], 6, True, "cpu"),
            (self.headers[3], 5, True, "mem"), (self.headers[4], 7, True, None),
            (self.state_header if roomy else self.headers[5], state_w, False, None),
        ]
        used = sum(col[1] + 1 for col in columns)
        columns.append((self.headers[6], w - used, False, "name"))
        left, starts = x, []
        for title, width, right, key in columns:
            active = key == items.sort
            text = title[:width]
            if active and len(text) + 1 <= width:
                text += "▴" if items.reverse == (key in ("cpu", "mem")) else "▾"
            c.text(left, y, f"{text:>{width}}" if right else text, (p.accent if active else p.dim) | BOLD)
            if key:
                s.hits.append((left, y, width, 1, ("table", ("sort", key))))
            starts.append(left)
            left += width + 1
        if not items.rows:
            message = f"Ningún proceso coincide con «{items.filter}»" if items.filter else "Leyendo procesos…"
            c.text(x + 2, y + 2, message, p.dim, width=w - 3)
            return
        position = s.springs["sel.pos"] if s.motion else items.index - items.offset
        for i, proc in enumerate(items.rows[items.offset : items.offset + items.page]):
            row = y + 1 + i
            glow = max(0.0, 1 - abs(i - position))
            if glow > 0.02:
                self.highlight(c, x, row, w, round(glow, 2))
            chosen = items.offset + i == items.index
            busy = proc.cpu >= 1
            quiet, normal = (p.strong, p.strong | BOLD) if chosen else (p.dim, p.text)
            state = STATES.get(proc.state, proc.state) if roomy else proc.state
            cells = (
                (str(proc.pid), quiet), (proc.user[: user_w - 1] + "…" if len(proc.user) > user_w else proc.user, quiet),
                (decimal(proc.cpu), normal if chosen else p.level(0.35 + min(1, proc.cpu / 100) * 0.6) if busy else p.dim),
                (decimal(proc.mem), normal if chosen or proc.mem >= 1 else p.dim),
                (size(proc.rss), quiet), (state, p.accent if proc.state == "R" and not chosen else quiet),
            )
            for (text, color), start, (_t, width, right, _k) in zip(cells, starts, columns):
                c.text(start, row, f"{text:>{width}}" if right else text[:width], color)
            name_w = columns[-1][1]
            self.command(c, starts[-1], row, name_w, proc, chosen)
            s.hits.append((x, row, w, 1, ("table", ("row", items.offset + i))))
        if len(items.rows) > items.page:  # scroll bar
            track = items.page
            thumb = max(1, track * items.page // len(items.rows))
            top = (track - thumb) * items.offset // max(1, len(items.rows) - items.page)
            for i in range(thumb):
                c.put(x + w, y + 1 + top + i, "┃", p.accent)

    def highlight(self, c: Canvas, x: int, y: int, w: int, glow: float) -> None:
        c.fill(x, y, w, 1, mix(self.s.p.bg, self.s.p.select, glow))

    def command(self, c: Canvas, x: int, y: int, w: int, proc, chosen: bool) -> None:
        """The program's name stands out from its path and arguments."""
        p = self.s.p
        text = proc.command
        program = text.split(" ", 1)[0]
        short = program.rsplit("/", 1)[-1]
        if short and program.startswith("/"):
            text = short + text[len(program) :]
        else:
            short = program
        c.text(x, y, text, p.strong if chosen else p.dim, width=w)
        c.text(x, y, text[: min(len(short), w - 1)], (p.strong | BOLD) if chosen else p.text)

    def table_title(self, base: str) -> str:
        items = self.s.list
        parts = [base, str(len(items.rows)), "por " + SORT_NAMES[items.sort]]
        if items.only_mine:
            parts.append("solo míos")
        if items.filter:
            parts.append(f"«{items.filter[:16]}»")
        return " · ".join(parts)

    # Bottom bar: the hint and the style name are always visible.

    HINT = "M: estilo · T: tema · :tema <nº o nombre>"
    # (key, label, priority): the least important disappear first on narrow terminals
    KEYS = (("s", "Orden", 2), ("r", "Invertir", 7), ("/", "Buscar", 1), ("u", "Míos", 6), ("k", "Terminar", 1),
            ("t", "Tema", 3), ("m", "Estilo", 3), ("p", "Pausa", 5), (":", "Comando", 8), ("h", "Ayuda", 0), ("q", "Salir", 0))

    def footer(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p = self.s, self.s.p
        c.fill(x, y, w, h, p.panel)
        end = c.text(x + 1, y, self.HINT, p.accent)
        interval = decimal(s.data.interval).removesuffix(",0")
        status = [f"Estilo: {self.name}", f"Tema: {theme_seeds(s.themes[self.id])[0]}", "EN PAUSA" if s.data.paused else f"cada {interval} s"]
        text = self.fit(status, w - end - 3)
        c.text(x + w - 1 - len(text), y, text, p.strong)
        if s.mode in ("search", "command"):
            label = "Buscar: " if s.mode == "search" else ":"
            left = c.text(x + 1, y + 1, label, p.accent | BOLD)
            left = c.text(left, y + 1, s.input[-(w - 40) :], p.strong)
            c.put(left, y + 1, "█", p.accent)
            tip = "Intro: aceptar · Esc: cancelar"
            c.text(x + w - 1 - len(tip), y + 1, tip, p.dim)
            return
        keys = sorted(self.KEYS, key=lambda k: k[2])
        while sum(len(label) + 6 for _, label, _ in keys) > w - 1:
            keys.pop()
        left = x + 1
        for key, label, _ in self.KEYS:
            if not any(key == k[0] for k in keys):
                continue
            start = left
            left = c.text(left, y + 1, f" {key} ", p.bg | BOLD, p.accent)
            left = c.text(left, y + 1, f" {label} ", p.text, p.track)
            s.hits.append((start, y + 1, left - start, 1, ("footer", ("key", key))))
            left += 1
