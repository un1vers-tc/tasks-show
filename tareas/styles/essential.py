"""Esencial: calm, clear and light. Only values move."""

from __future__ import annotations

from ..canvas import BOLD, Canvas
from ..draw import big_text, big_width, chart, core_row, size, thin_bar
from ..fx.easing import in_out, out_cubic, progress
from ..theme import gradient, mix
from .base import Style


class Essential(Style):
    id, name = "essential", "Esencial"
    default_theme = "blue"
    tau = 0.10
    fps = 15
    headers = ("PID", "Usuario", "CPU%", "MEM%", "RSS", "E", "Comando")
    state_header = "Estado"

    def build(self, w: int, h: int) -> None:
        self.panels = []
        top = 1 if h < 30 else 2
        cards = max(8, min(12, int(h * 0.36)))
        cpu = int(w * (0.38 if w < 120 else 0.46))
        mem = (w - cpu) // 2
        self.panel("top", (0, 0, w, 1), self.top, "clock", "data")
        self.panel("cpu", (0, top, cpu, cards), self.cpu, "cpu", "core", "chart")
        self.panel("mem", (cpu, top, mem, cards), self.memory, "mem", "chart")
        self.panel("net", (cpu + mem, top, w - cpu - mem, cards), self.network, "net", "chart")
        self.panel("table", (0, top + cards, w, h - top - cards - 2), self.processes, "data", "ui", "sel")
        self.panel("footer", (0, h - 2, w, 2), self.footer, "ui")

    def status(self) -> tuple[str, bool]:
        """Plain-language summary, and whether something needs attention."""
        s = self.s.data.latest
        if s.mem > 85:
            return "Memoria alta", True
        if s.cpu > 85:
            return "Procesador muy ocupado", True
        if s.temp is not None and s.temp > 90:
            return "Temperatura alta", True
        if s.disk > 92:
            return "Disco casi lleno", True
        return "Todo correcto", False

    def top(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        p, d = self.s.p, self.s.data
        text, alert = self.status()
        right = f"{len(d.latest.processes)} procesos   {self.clock} "
        chip = f" {'▴' if alert else '●'} {text} "
        start = w - len(right) - len(chip) - 2
        end = c.text(x + 1, y, d.host, p.strong | BOLD, width=24)
        c.text(end + 2, y, self.fit([d.distro, d.kernel, f"activo {self.uptime}"], start - end - 3), p.dim)
        c.text(start, y, chip, p.bg | BOLD if alert else p.accent, p.hot if alert else p.deep)
        c.text(w - len(right), y, right, p.text)

    def cpu(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p = self.s, self.s.p
        self.frame_box(c, x, y, w, h, "Procesador")
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        value = f"{s.springs['cpu.total']:.0f}%"
        end = big_text(c, x, y, value, [p.strong, p.strong])
        for i, text in enumerate(self.sensors()[:3]):
            c.text(end + 2, y + i, text, p.dim, width=x + w - end - 2)
        wide = w >= 50 and h >= 7
        left = w // 2 - 1 if wide else w
        self.cpu_chart(c, x, y + 3, left, h - 4 if not wide else h - 3, self.ramp())
        if wide:
            self.core_grid(c, x + left + 2, y, w - left - 2, h)
        else:
            core_row(c, x, y + h - 1, w, s.cores, p.ramp)

    def core_grid(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        """Each core with its own bar and figure, in as many columns as needed."""
        p, cores = self.s.p, self.s.cores
        columns = max(1, -(-len(cores) // h))
        cell, rows = w // columns, -(-len(cores) // columns)
        if cell < 10:
            core_row(c, x, y + h - 1, w, cores, p.ramp)
            return
        for i, load in enumerate(cores):
            cx, cy = x + i // rows * cell, y + i % rows
            c.text(cx, cy, f"{i + 1:>2}", p.dim)
            thin_bar(c, cx + 3, cy, cell - 9, load / 100, p.accent, p.track)
            c.text(cx + cell - 5, cy, f"{load:3.0f}%", p.text)

    def memory(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p, now = self.s, self.s.p, self.s.data.latest
        self.frame_box(c, x, y, w, h, "Memoria y disco")
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        end = big_text(c, x, y, f"{s.springs['mem.mem']:.0f}%", [p.strong, p.strong])
        c.text(end + 2, y, size(now.mem_used), p.text, width=x + w - end - 2)
        c.text(end + 2, y + 1, f"de {size(now.mem_total)}", p.dim, width=x + w - end - 2)
        chart(c, x, y + 3, w, h - 5, s.data.history["mem"], 100, s.phase, self.ramp())
        for i, (label, key) in enumerate((("Swap", "swap"), ("Disco", "disk"))):
            row, value = y + h - 2 + i, s.springs[f"mem.{key}"]
            c.text(x, row, label, p.dim)
            thin_bar(c, x + 6, row, w - 11, value / 100, p.accent, p.track)
            c.text(x + w - 4, row, f"{value:3.0f}%", p.text)

    def network(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        s, p = self.s, self.s.p
        self.frame_box(c, x, y, w, h, "Red")
        x, y, w, h = x + 2, y + 1, w - 4, h - 2
        number, unit = size(s.springs["net.down"]).split(" ")
        end = big_text(c, x, y, number, [p.strong, p.strong])
        c.text(end + 2, y, f"{unit}/s", p.text)
        c.text(end + 2, y + 1, "bajada", p.dim, width=x + w - end - 2)
        up = (h - 4) // 2
        down = h - 4 - up
        chart(c, x, y + 3, w, down, s.data.history["down"], s.springs["net.scale"], s.phase, self.ramp())
        c.text(x, y + 3 + down, f"↑ {size(s.springs['net.up'])}/s de subida", p.text, width=w)
        if up:
            chart(c, x, y + 4 + down, w, up, s.data.history["up"], s.springs["net.scale"], s.phase, self.ramp())

    def ramp(self) -> list[int]:
        """Softer chart colours than the other styles."""
        p = self.s.p
        low, high = mix(p.accent, p.bg, 0.5), p.accent
        return [mix(low, high, i / 63) for i in range(64)]

    def processes(self, c: Canvas, x: int, y: int, w: int, h: int) -> None:
        self.frame_box(c, x, y, w, h, self.table_title("Procesos"))
        self.table(c, x + 2, y + 1, w - 4, h - 2)

    def intro(self, frame: Canvas, t: float) -> None:
        """The name fades in above a line that opens from the centre."""
        p, w, h = self.s.p, frame.width, frame.height
        light = progress(t, 0.35, in_out) * (1 - progress(t - 0.8, 0.2, in_out))
        x, y = (w - big_width("TAREAS", 2)) // 2, h // 2 - 4
        ink = mix(p.bg, p.strong, round(light, 2))
        big_text(frame, x, y, "TAREAS", gradient([ink, mix(p.bg, p.accent, round(light, 2))], 24), 2)
        half = int(progress(t - 0.15, 0.5, out_cubic) * big_width("TAREAS", 2) / 2)
        frame.text(w // 2 - half, y + 6, "─" * half * 2, mix(p.bg, p.accent, round(light, 2)))
        text = "gestor de tareas"
        soft = progress(t - 0.3, 0.3, in_out) * (1 - progress(t - 0.8, 0.2, in_out))
        frame.text((w - len(text)) // 2, y + 8, text, mix(p.bg, p.dim, round(soft, 2)))
