"""Consola: a phosphor terminal with falling characters, a live event log and connections."""

from __future__ import annotations

import os
import time

from ..canvas import BOLD, CLEAR, Canvas
from ..draw import cell_bar, chart, core_row, decimal, size
from ..fx import transitions
from ..fx.shaders import Rain, hash_noise
from ..fx.text import typewriter
from ..theme import mix
from .base import Style


_SHORT = {"ESTABLISHED": "EST", "LISTEN": "LIS", "TIME_WAIT": "TW", "CLOSE_WAIT": "CW", "SYN_SENT": "SYN"}


class Console(Style):
    id, name = "console", "Consola"
    default_theme = "green"
    live = True
    wants_connections = True
    transition = staticmethod(transitions.glitch)
    reveal = staticmethod(transitions.reveal_type)
    headers = ("PID", "USER", "CPU%", "MEM%", "RSS", "S", "COMMAND")

    def build(self, w: int, h: int) -> None:
        self.panels = []
        self.rain = Rain(w, h - 2, 0.6)
        cards = max(8, min(13, int(h * 0.32)))
        cpu, mem = int(w * 0.40), int(w * 0.30)
        self.panel("top", (0, 0, w, 1), self.top, "clock", "data")
        self.panel("cpu", (0, 1, cpu, cards), self.cpu, "cpu", "core", "chart")
        self.panel("mem", (cpu, 1, mem, cards), self.memory, "mem", "chart")
        self.panel("net", (cpu + mem, 1, w - cpu - mem, cards), self.network, "net", "chart")
        y, tall = 1 + cards, h - cards - 3
        side = max(30, int(w * 0.36)) if w >= 96 else 30
        conn = tall // 2
        self.panel("table", (0, y, w - side, tall), self.processes, "data", "ui", "sel")
        self.panel("conn", (w - side, y, side, conn), self.connections, "data")
        self.panel("log", (w - side, y + conn, side, tall - conn), self.log, "data")
        self.panel("footer", (0, h - 2, w, 2), self.footer, "ui")

    def box(self, c: Canvas, x: int, y: int, w: int, h: int, title: str, extra: str = "") -> None:
        p = self.s.p
        c.text(x, y, "┌" + "─" * (w - 2) + "┐", p.line)
        for row in range(y + 1, y + h - 1):
            c.put(x, row, "│", p.line)
            c.put(x + w - 1, row, "│", p.line)
        c.text(x, y + h - 1, "└" + "─" * (w - 2) + "┘", p.line)
        end = c.text(x + 2, y, f"[{title}]"[: w - 4], p.accent | BOLD, p.bg)
        if extra and end + len(extra) + 3 <= x + w:
            c.text(x + w - 2 - len(extra), y, extra, p.strong | BOLD, p.bg)

    def top(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        p, d = self.s.p, self.s.data
        c.fill(x, y, w, 1, p.bg)
        right = f"[READY] [{len(d.latest.processes)} PROC] {self.clock}"
        c.text(w - len(right) - 3, y, right, p.accent | BOLD)
        end = c.text(x + 1, y, d.host, p.hot | BOLD, width=24)
        c.text(end + 2, y, self.fit([d.distro, d.kernel, f"UP {self.uptime}"], w - len(right) - end - 6, " | ").upper(), p.dim)

    def cpu(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p, now = self.s, self.s.p, self.s.data.latest
        self.box(c, x, y, w, h, "SYS.CPU", f"{s.springs['cpu.total']:5.1f}%".replace(".", ","))
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        c.fill(x - 1, y + h - 3, w + 2, 3, p.bg)
        self.cpu_chart(c, x, y, w, h - 3, p.ramp)
        core_row(c, x, y + h - 3, w, s.cores, p.ramp)
        c.text(x, y + h - 2, "LOAD " + " ".join(decimal(v, 2) for v in now.load), p.text, width=w)
        heat = [f"{now.freq:.0f} MHZ"] if now.freq else []
        heat += [f"TEMP {now.temp:.0f}°C"] if now.temp is not None else []
        c.text(x, y + h - 1, self.fit(heat + [f"{len(now.cores)} CORES"], w, " | "), p.dim)

    def memory(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p, now = self.s, self.s.p, self.s.data.latest
        self.box(c, x, y, w, h, "MEM.ALLOC", size(now.mem_used))
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        c.fill(x - 1, y + h - 3, w + 2, 3, p.bg)
        chart(c, x, y, w, h - 3, s.data.history["mem"], 100, s.phase, p.ramp)
        for i, (label, key) in enumerate((("RAM", "mem"), ("SWP", "swap"), ("DSK", "disk"))):
            value, row = s.springs[f"mem.{key}"], y + h - 3 + i
            c.text(x, row, label, p.text)
            cell_bar(c, x + 4, row, w - 9, value / 100, p.accent, p.line)
            c.text(x + w - 4, row, f"{value:3.0f}%", p.strong)

    def network(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p = self.s, self.s.p
        self.box(c, x, y, w, h, "NET.IO")
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        each = h // 2
        for i, (key, label) in enumerate((("down", "RX"), ("up", "TX"))):
            top = y + i * each
            speed = f"{size(s.springs[f'net.{key}'])}/S"
            c.fill(x - 1, top, w + 2, 1, p.bg)
            c.text(x, top, label, p.accent | BOLD)
            c.text(x + w - len(speed), top, speed, p.strong)
            chart(c, x, top + 1, w, each - 1, s.data.history[key], s.springs["net.scale"], s.phase, p.ramp)

    def processes(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        self.box(c, x, y, w, h, self.table_title("PROC.TABLE").upper())
        # Solid background: no falling characters next to real figures.
        c.fill(x + 1, y + 1, w - 2, h - 2, self.s.p.bg)
        self.table(c, x + 2, y + 1, w - 4, h - 2)

    def connections(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        p, d = self.s.p, self.s.data
        self.box(c, x, y, w, h, "NET.CONN", str(len(d.connections)))
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        if not d.connections:
            c.text(x, y, d.connections_note or "SIN CONEXIONES", p.dim, width=w)
            return
        # Local address (port only when narrow), remote address, state and process.
        state_w = 11 if w >= 56 else 3
        name_w = 14 if w >= 56 else 7 if w >= 34 else 5
        address = w - state_w - name_w - 2
        c.fill(x - 1, y, w + 2, min(h, len(d.connections)), p.bg)
        for i, conn in enumerate(d.connections[:h]):
            port = ":" + conn.local.rsplit(":", 1)[-1]
            local = conn.local if address >= 44 else port
            local_w = address // 2 if address >= 44 else 7
            c.text(x, y + i, local, p.text, width=local_w - 1)
            c.text(x + local_w, y + i, conn.remote, p.strong, width=address - local_w)
            c.text(x + address + 1, y + i, conn.status[:state_w] if state_w > 3 else _SHORT.get(conn.status, conn.status[:3]), p.accent if conn.status == "ESTABLISHED" else p.dim)
            owner = f"{conn.name} {conn.pid or ''}" if name_w >= 14 else conn.name
            c.text(x + address + state_w + 2, y + i, owner, p.dim, width=name_w)

    def log(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        p = self.s.p
        self.box(c, x, y, w, h, "SYS.LOG")
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        events = list(self.s.data.events)[-h:]
        c.fill(x - 1, y, w + 2, len(events), p.bg)
        for i, (stamp, kind, text) in enumerate(events):
            fresh = i == len(events) - 1
            c.text(x, y + i, time.strftime("%H:%M:%S", time.localtime(stamp)), p.dim)
            color = p.hot | BOLD if kind == "!" else p.strong if fresh else p.accent if kind == "+" else p.dim
            c.text(x + 9, y + i, text, color, width=w - 9)

    def effects(self, frame: Canvas) -> None:
        s, p, w, h = self.s, self.s.p, frame.width, frame.height
        cursor = not s.motion or s.t % 1 < 0.55
        frame.put(w - 2, 0, "█" if cursor else " ", p.accent)
        if not s.motion or s.basic:
            return
        # Rain falls only through empty cells, twelve steps a second.
        ch, fg, bg = frame.ch, frame.fg, frame.bg
        shades = [mix(p.bg, p.accent, 0.10 + i * 0.05) for i in range(9)]
        for x, y, char, light in self.rain.cells(int(s.t * 12) / 12):
            if ch[y][x] == " " and bg[y][x] == CLEAR:
                ch[y][x], fg[y][x] = char, shades[int(light * 8)]
        # A faint scanline travels down the screen.
        scan = int(s.t * 9) % (h + 20)
        if scan < h - 2:
            glow = mix(p.bg, p.accent, 0.07)
            bg[scan] = [glow if b in (CLEAR, p.bg) else b for b in bg[scan]]
        # Every few seconds, a very short glitch.
        slot = int(s.t / 0.1)
        if hash_noise(slot // 70, 1) * 70 // 1 == slot % 70:
            for k in range(2):
                y = 1 + int(hash_noise(slot, k) * (h - 4))
                for row in (ch[y], fg[y], bg[y]):
                    row[:] = row[2:] + row[:2]

    def intro(self, frame: Canvas, t: float) -> None:
        """Boot log with this machine's real details."""
        s, p, d = self.s, self.s.p, self.s.data
        now = d.latest
        lines = [
            "TAREAS SYS.MONITOR", "", f"HOST ......... {d.host}", f"SYS.OS ....... {d.distro}", f"SYS.KERNEL ... {d.kernel}",
            f"SYS.CPU ...... {os.cpu_count()} CORES", f"MEM.ALLOC .... {size(now.mem_total)}",
            f"PROC.TABLE ... {len(now.processes)} PROCESOS", "", "ACCESO CONCEDIDO",
        ]
        if not s.basic:
            for x, y, char, light in self.rain.cells(s.t):
                frame.put(x, y, char, mix(p.bg, p.accent, round(light * 0.35, 2)))
        x, y = max(2, frame.width // 2 - 24), max(1, frame.height // 2 - 6)
        typed = int(t * 1.25 * sum(len(line) + 3 for line in lines))
        for i, line in enumerate(lines):
            if typed <= 0:
                break
            frame.text(x, y + i, typewriter(line, typed, 1), (p.hot if i in (0, 9) else p.accent) | BOLD, p.bg)
            typed -= len(line) + 3
