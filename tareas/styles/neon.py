"""Neón: living gradients, isometric cores and a small robot that reacts to the load."""

from __future__ import annotations

import math

from ..canvas import BOLD, CLEAR, Canvas
from ..draw import Pixels, big_text, big_width, block_bar, chart, decimal, prism, size
from ..fx import transitions
from ..fx.easing import bounce, elastic, in_out, out_cubic, progress
from ..fx.shaders import plasma_row
from ..fx.text import decrypt, pulse
from ..theme import gradient, mix
from .base import Style

# Original mascot. A: antenna and ears, L: lit edge, B: body, D: shade, F: face screen.
_ROBOT = (
    ".....AA.....",
    "..LLLLLLLL..",
    ".LBBBBBBBBD.",
    ".BFFFFFFFFD.",
    "ABFFFFFFFFDA",
    "ABFFFFFFFFDA",
    ".BFFFFFFFFD.",
    "..DDDDDDDD..",
    "...D....D...",
)


class Neon(Style):
    id, name = "neon", "Neón"
    default_theme = "purple"
    live = True
    fps = 24
    wants_gpu = True
    transition = staticmethod(transitions.wipe)
    reveal = staticmethod(transitions.reveal_build)

    def __init__(self, scene):
        super().__init__(scene)
        self._status, self._status_since = "", 0.0

    def build(self, w: int, h: int) -> None:
        self.panels = []
        self.head = 5 if h < 34 else 7
        cards = max(9, min(16, int(h * 0.36)))
        y = self.head
        self.gpu_panel = bool(self.s.data.gpu.value) and w >= 112
        parts = 4 if self.gpu_panel else 3
        cpu = int(w * (0.40 if parts == 4 else 0.46))
        rest = (w - cpu) // (parts - 1)
        self.panel("top", (0, 0, w, self.head), self.top, "clock", "data")
        self.panel("cpu", (0, y, cpu, cards), self.cpu, "cpu", "core", "chart")
        self.panel("mem", (cpu, y, rest, cards), self.memory, "mem", "chart", "gpu")
        if self.gpu_panel:
            self.panel("gpu", (cpu + rest, y, rest, cards), self.gpu, "gpu", "data", "chart")
        left = cpu + rest * (parts - 2)
        self.panel("net", (left, y, w - left, cards), self.network, "net", "chart")
        self.panel("table", (0, y + cards, w, h - y - cards - 2), self.processes, "data", "ui", "sel")
        self.panel("footer", (0, h - 2, w, 2), self.footer, "ui")

    def hud(self, c: Canvas, x: int, y: int, w: int, h: int, title: str, extra: str = "") -> None:
        """Panel with a gradient border, solid corners and a glowing title."""
        p = self.s.p
        colors = gradient([p.accent, mix(p.accent, p.bg, 0.45), p.accent2], w)
        for i, color in enumerate(colors):
            c.put(x + i, y, "─", color)
            c.put(x + i, y + h - 1, "─", color)
        for row in range(y + 1, y + h - 1):
            c.put(x, row, "│", colors[0])
            c.put(x + w - 1, row, "│", colors[-1])
        for cx, cy, char in ((x, y, "╭"), (x + w - 1, y, "╮"), (x, y + h - 1, "╰"), (x + w - 1, y + h - 1, "╯")):
            c.put(cx, cy, char, p.hot | BOLD)
        c.text(x + 2, y, f" {title} "[: w - 4], p.bg | BOLD, p.accent)
        if extra and len(title) + len(extra) + 8 <= w:
            c.text(x + w - 4 - len(extra), y, f" {extra} ", p.hot | BOLD)

    def mood(self) -> tuple[str, str]:
        s = self.s.data.latest
        if s.mem > 88:
            return "MEMORIA AL LÍMITE", "normal"
        if s.cpu >= 80:
            return "MODO LEYENDA", "cool"
        if s.cpu >= 55:
            return "A TODA MÁQUINA", "normal"
        if s.cpu >= 25:
            return "BUEN RITMO", "normal"
        return "TODO EN CALMA", "calm"

    def top(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        p, d = self.s.p, self.s.data
        row = (h - 5) // 2
        big_text(c, 17, row, "TAREAS", gradient([p.hot, p.hot, p.accent2], 24))
        c.text(17, row + 4, self.fit([d.host, d.distro, d.kernel, f"activo {self.uptime}"], w - 19), p.strong)
        chips = f" {len(d.latest.processes)} PROC "
        c.text(w - 10, row, self.clock, p.hot | BOLD)
        left = w - 2 - len(chips)
        c.text(left, row + 2, chips, p.bg | BOLD, p.hot)
        c.text(left - 8, row + 2, " READY ", p.bg | BOLD, p.accent)

    def effects(self, frame: Canvas) -> None:
        s, p, w = self.s, self.s.p, frame.width
        t = s.t if s.motion else 4.0
        if s.basic:  # few colours: a calm solid header reads better
            for y in range(self.head):
                frame.bg[y] = [p.deep if b == CLEAR else b for b in frame.bg[y]]
        else:
            # 32 shades at 12 steps a second look just as fluid and send far less to the terminal.
            shades = gradient([p.bg, mix(p.bg, p.accent, 0.5), mix(p.bg, p.accent2, 0.62), mix(p.bg, p.accent, 0.3), p.bg], 32)
            colors, flow = [shades[i // 2] for i in range(64)], int(t * 12) / 12
            for y in range(self.head):
                # Half blocks give two plasma rows per text row.
                upper = [color for v in plasma_row(w, y, flow) for color in (colors[v], colors[v])]
                lower = [color for v in plasma_row(w, y + 0.5, flow) for color in (colors[v], colors[v])]
                ch, fg, bg = frame.ch[y], frame.fg[y], frame.bg[y]
                for i in range(w):
                    if bg[i] == CLEAR:
                        bg[i] = lower[i]
                        if ch[i] == " ":
                            ch[i], fg[i] = "▀", upper[i]
        self.glow_borders(frame, t)
        self.robot(frame, 2, (self.head - 5) // 2, t)
        status, _ = self.mood()
        if status != self._status:
            self._status, self._status_since = status, s.t
        text = decrypt(status, (s.t - self._status_since) / 0.8 if s.motion else 1)
        glow = mix(p.accent, p.hot, round(pulse(t, 2.4), 1))
        frame.text(w - 2 - len(text), (self.head - 5) // 2 + 1, text, glow | BOLD)

    def glow_borders(self, frame: Canvas, t: float) -> None:
        """Light travels along the panel borders."""
        p = self.s.p
        ring = gradient([p.accent, p.accent2, mix(p.accent2, p.bg, 0.6), mix(p.accent, p.bg, 0.6), p.hot, p.accent], 48)
        shift = int(t * 6)
        for panel in self.panels[1:-1]:
            x, y, w, h = panel.rect
            for row in (y, y + h - 1):
                ch, fg = frame.ch[row], frame.fg[row]
                for i in range(x, x + w):
                    if ch[i] == "─":
                        fg[i] = ring[(i // 3 - shift) % 48]
            for row in range(y + 1, y + h - 1):
                frame.fg[row][x] = ring[(x // 3 - shift - (row - y)) % 48]
                frame.fg[row][x + w - 1] = ring[((x + w) // 3 - shift + (row - y)) % 48]

    def robot(self, frame: Canvas, x: int, y: int, t: float) -> None:
        p, load = self.s.p, self.s.springs["cpu.total"]
        mood = self.mood()[1]
        bob = int(load > 40 and math.sin(t * (4 + load / 14)) > 0)
        paint = {
            "A": mix(p.accent, p.hot, round(pulse(t, 1.4), 1)), "L": mix(p.accent, p.hot, 0.6),
            "B": p.accent, "D": mix(p.accent, p.bg, 0.45), "F": mix(p.bg, p.accent, 0.08),
        }
        pixels = Pixels(12, 10)
        for j, line in enumerate(_ROBOT):
            for i, char in enumerate(line):
                if char != ".":
                    pixels.set(i, j + bob, paint[char])
        eye, dark = p.hot, 0x050505
        blink = t % 3.7 < 0.14
        if mood == "cool":  # sunglasses, with a moving glint
            for i in range(2, 10):
                pixels.set(i, 4 + bob, dark)
                if i not in (5, 6):
                    pixels.set(i, 5 + bob, dark)
            glint = int(t * 5) % 14
            pixels.set(2 + glint if glint < 8 else 3, 4 + bob, p.hot)
        elif not blink:
            for i in (3, 4, 7, 8):
                pixels.set(i, 4 + bob, eye)
                if mood != "calm":
                    pixels.set(i, 5 + bob, eye)
        for i in (5, 6) if mood != "calm" else (4, 5, 6, 7):
            pixels.set(i, 6 + bob, p.accent2)
        pixels.blit(frame, x, y)

    def cpu(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p = self.s, self.s.p
        sensors = self.fit(self.sensors(), w - 22)
        self.hud(c, x, y, w, h, f"CPU {s.springs['cpu.total']:.0f}%", sensors)
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        trend = 2 if h < 10 else 3
        self.blocks(c, x, y, w, h - trend)
        self.cpu_chart(c, x, y + h - trend, w, trend, p.ramp)

    def blocks(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        """One isometric block per core, in staggered rows."""
        p, cores = self.s.p, self.s.cores
        if not cores:
            return
        # Each row of blocks has its own lane; choose the split that gives the largest blocks.
        best = (0.0, 1, 1, 1)
        for rows in range(1, 5):
            per_row = -(-len(cores) // rows)
            pitch, lane = min(14, w // per_row), h * 2 // rows
            half = (pitch - 1) // 2 if pitch >= 5 else pitch // 2
            if half >= 2 and lane >= 4 and (score := min(half * 2, lane * 0.8)) > best[0]:
                best = (score, rows, per_row, pitch)
        score, rows, per_row, pitch = best
        if not score:  # too many cores to draw one by one: average neighbours
            count = min(len(cores), max(1, w // 5))
            cores = [sum(g) / len(g) for g in (cores[i * len(cores) // count : (i + 1) * len(cores) // count] for i in range(count))]
            per_row, pitch = count, min(14, w // count)
        half, lane = max(2, (pitch - 1) // 2 if pitch >= 5 else pitch // 2), h * 2 // rows
        half = min(half, lane)
        slope = (half - 1) // 2
        tallest = max(2, lane - slope * 2 - 2)
        pixels = Pixels(w, h * 2)
        margin = (w - per_row * pitch) // 2
        for i, load in enumerate(cores):
            row, column = divmod(i, per_row)
            color = p.ramp[int(6 + load / 100 * 42)]
            prism(pixels, margin + column * pitch, (row + 1) * lane - 1, half, 2 + round(load / 100 * (tallest - 2)),
                  mix(color, p.hot, 0.35), color, mix(color, p.bg, 0.5))
            if pitch == half * 2:  # keep a gap between small blocks
                for line in pixels.rows:
                    line[min(w, margin + (column + 1) * pitch) - 1] = None
        pixels.blit(c, x, y)

    def memory(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p, now = self.s, self.s.p, self.s.data.latest
        self.hud(c, x, y, w, h, f"RAM {s.springs['mem.mem']:.0f}%")
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        c.text(x, y, f"{size(now.mem_used)} de {size(now.mem_total)}", p.strong, width=w)
        block_bar(c, x, y + 1, w, s.springs["mem.mem"] / 100, p.ramp, p.track)
        rows = [("SWAP", s.springs["mem.swap"]), ("DISCO", s.springs["mem.disk"])]
        gpu = s.data.gpu.value
        if gpu and not self.gpu_panel:
            heat = f" {gpu['temp']:.0f}°" if gpu["temp"] is not None else ""
            rows.append((f"GPU{heat}", s.springs["gpu.usage"]))
        bottom = y + h - len(rows)
        chart(c, x, y + 2, w, h - 2 - len(rows), s.data.history["mem"], 100, s.phase, p.ramp)
        for i, (label, value) in enumerate(rows):
            c.text(x, bottom + i, label, p.text | BOLD)
            block_bar(c, x + 8, bottom + i, w - 13, value / 100, p.ramp, p.track)
            c.text(x + w - 4, bottom + i, f"{value:3.0f}%", p.strong)

    def gpu(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p, gpu = self.s, self.s.p, self.s.data.gpu.value
        if not gpu:  # the reading can disappear, for example when the card sleeps
            return
        self.hud(c, x, y, w, h, "GPU", gpu["name"])
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        big_text(c, x, y + 1, f"{s.springs['gpu.usage']:.0f}%", [p.hot, p.accent])
        if gpu["temp"] is not None:
            c.text(x + w - 5, y + 1, f"{gpu['temp']:.0f} °C", p.hot | BOLD)
        block_bar(c, x, y + 5, w, s.springs["gpu.usage"] / 100, p.ramp, p.track)
        if gpu["total"] and h >= 7:
            c.text(x, y + 6, f"VRAM {decimal(gpu['used'] / 1024)} de {decimal(gpu['total'] / 1024)} GB", p.text, width=w)
        chart(c, x, y + 8, w, h - 8, s.data.history["gpu"], 100, s.phase, p.ramp)

    def network(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p = self.s, self.s.p
        self.hud(c, x, y, w, h, "RED")
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        each = (h - 2) // 2
        for i, (key, arrow) in enumerate((("down", "↓ BAJADA"), ("up", "↑ SUBIDA"))):
            top = y + i * (each + 1)
            c.text(x, top, arrow, p.text | BOLD)
            speed = f"{size(s.springs[f'net.{key}'])}/s"
            c.text(x + w - len(speed), top, speed, p.hot | BOLD)
            tall = each if i == 0 else h - each - 2
            chart(c, x, top + 1, w, tall, s.data.history[key], s.springs["net.scale"], s.phase, p.ramp)

    def processes(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        # The GPU reader needs a moment after start: rebuild once it has data.
        if self.s.data.gpu.value and not self.gpu_panel and self.s.width >= 112:
            self.build(self.s.width, self.s.height)
            self.s.dirty.add("all")
        self.hud(c, x, y, w, h, self.table_title("PROCESOS"))
        self.table(c, x + 2, y + 1, w - 4, h - 2)

    def highlight(self, c: Canvas, x: int, y: int, w: int, glow: float) -> None:
        p = self.s.p
        if self.s.basic:
            super().highlight(c, x, y, w, glow)
            return
        colors = gradient([mix(p.bg, p.accent, 0.55), mix(p.bg, p.accent2, 0.22)], 16)
        for i in range(16):
            a, b = i * w // 16, (i + 1) * w // 16
            c.fill(x + a, y, b - a, 1, mix(p.bg, colors[i], glow))

    def intro(self, frame: Canvas, t: float) -> None:
        """Plasma opens from the centre, the robot drops in and the name lands letter by letter."""
        s, p, w, h = self.s, self.s.p, frame.width, frame.height
        opened = progress(t, 0.35, out_cubic) * (h / 2 + 1)
        dim = progress(t - 0.8, 0.2, in_out) * 0.9
        if not s.basic:
            colors = [mix(color, p.bg, round(dim, 2)) for color in gradient(
                [p.bg, mix(p.bg, p.accent, 0.5), mix(p.bg, p.accent2, 0.6), p.bg], 64)]
            for y in range(h):
                if abs(y - h / 2) <= opened:
                    frame.bg[y] = [color for v in plasma_row(w, y * 0.6, s.t * 1.6, 4) for color in (colors[v],) * 4][:w]
        scale = 3 if w >= 100 and h >= 30 else 2
        x, y = (w - big_width("TAREAS", scale)) // 2, h // 2 - 1
        for i, letter in enumerate("TAREAS"):
            land = progress(t - 0.22 - i * 0.05, 0.25, bounce)
            if land > 0:
                inks = gradient([p.hot, p.accent2, p.hot], 24)[i * 4 : i * 4 + 4]
                big_text(frame, x + i * 4 * scale, round(y - (1 - land) * (h / 2)), letter, inks, scale)
        drop = progress(t - 0.1, 0.4, elastic)
        self.robot(frame, w // 2 - 6, round(-5 + drop * (h // 2 - 2)), s.t)
        if 0.6 < t < 0.66 and len(s.particles.items) < 60:
            s.particles.burst(w / 2, h / 2, 60, 26)
        text = decrypt("gestor de tareas", (t - 0.55) / 0.3)
        if t > 0.55:
            frame.text((w - len(text)) // 2, y + (5 * scale + 1) // 2 + 1, text, p.hot | BOLD)
