"""Espectacular: a voxel city drawn with real pixels, framed by retro HUD panels."""

from __future__ import annotations

from ..canvas import BOLD, PIXEL, SEE_THROUGH, Canvas
from ..draw import decimal, size
from ..fx.easing import out_cubic, progress
from ..theme import mix
from .base import Style

try:
    from PIL import Image

    from ..pixel import font
    from ..pixel.city import BUILD, City
    from ..pixel.hud import Ink, curve
except ImportError:  # Pillow is optional: the other styles do not need it
    Image = None

TURN_EVERY = 45  # seconds between automatic camera turns
LARGE = 1_700_000  # pixels: beyond this the city is drawn at half size, with double pixels
DENSITY = " .:-=+*#%@"


class Spectacular(Style):
    id, name = "spectacular", "Espectacular"
    default_theme = "orange"
    live = direct = seamless = True
    available = Image is not None
    fps = 15
    tau = 0.25

    def __init__(self, scene):
        super().__init__(scene)
        self.graphics = None  # set by the app when the terminal can show images
        self.picture = None  # the latest image, for the app to send
        self.best = 2
        self.quality = 2  # 2 everything, 1 lighter, 0 minimal
        self.city: City | None = None
        self.born = -1000.0
        self.layers: dict[str, Ink] = {}
        self.stale: set[str] = set()
        self.frames = 0
        self._turned = 0.0

    # --- Life cycle ----------------------------------------------------------------------------------

    def start(self, animate: bool = True) -> None:
        self.born = self.s.now if animate and self.s.motion else self.s.now - 1000
        self._turned = self.s.t
        self.layers.clear()

    @property
    def in_intro(self) -> bool:
        return self.s.motion and self.s.now - self.born < BUILD + 1

    def skip(self) -> None:
        self.born = self.s.now - 1000

    def turn(self) -> None:
        if self.city and self.s.motion:
            self.city.rotate(self.s.t)
            self._turned = self.s.t

    def build(self, w: int, h: int) -> None:
        self.panels = []
        self.panel("footer", (0, h - 2, w, 2), self.footer, "ui")
        rows = h - 2
        left = max(22, min(36, round(w * 0.215)))
        c = 7 if rows >= 26 else 5
        a = (rows - c + 1) // 2
        b = rows - a - c
        net = round(rows * 0.40)
        self.boxes = {
            "cpu": (1, 0, left, a), "mem": (1, a, left, b), "disk": (1, a + b, left, c),
            "net": (w - left - 1, 0, left, net), "table": (w - left - 1, net, left, rows - net),
        }
        self.free = left + 1, w - left - 1
        for name, on in (("mem", ("mem", "data")), ("disk", ("mem", "data")), ("table", ("data", "ui", "sel")),
                         ("cpu", ("cpu", "data")), ("net", ("net", "data"))):
            self.panel(name, (0, 0, 0, 0), lambda *_a, name=name: self.stale.add(name), *on)
        self.layers.clear()

    # --- Panels ------------------------------------------------------------------------------------------

    def _ink(self, name: str, title: str, extra: str = "") -> Ink:
        _x, _y, w, h = self.boxes[name]
        p = self.s.p
        ink = Ink(w, h, self.cell, p, mix(mix(0x0B0709, p.accent, 0.04), p.panel, 0.2), self.blocks)
        ink.frame(title, extra)
        self.layers[name] = ink
        return ink

    @property
    def slide(self) -> float:
        """Continuous position between samples, so the charts glide."""
        s = self.s
        if not s.motion or s.data.paused:
            return 1.0
        return max(0.0, min(1.0, (s.now - s.data.latest.time) / s.data.interval))

    def _cpu(self) -> None:
        s, p = self.s, self.s.p
        ink = self._ink("cpu", "CPU", f"{len(s.data.latest.cores)} NUCLEOS")
        end = ink.big(2, 2, f"{s.springs['cpu.total']:.0f}")
        for i, text in enumerate(self.sensors()[: 2 if ink.h > 8 else 1]):
            if end + len(text) + 2 <= ink.w:
                ink.text(ink.w - 2, 2 + i, text, p.text if i == 0 else p.dim, right=True)
        scale = max(1, s.springs["cpu.scale"])
        points = curve(s.data.history["cpu"], 36, 90, self.slide)
        ink.chart(1.5, 5, ink.w - 3, ink.h - 5.6, [v / scale for v in points], p.accent)

    def _mem(self) -> None:
        s, p, now = self.s, self.s.p, self.s.data.latest
        ink = self._ink("mem", "MEMORIA", f"SWAP {now.swap:.0f}%" if now.swap_total else "")
        self._gauge(ink, s.springs["mem.mem"], size(now.mem_used), f"de {size(now.mem_total)}", p.accent, s.data.history["mem"])

    def _disk(self) -> None:
        s, p, now = self.s, self.s.p, self.s.data.latest
        ink = self._ink("disk", "DISCO", "/")
        self._gauge(ink, s.springs["mem.disk"], size(now.disk_used), f"de {size(now.disk_total)}", p.accent)

    def _gauge(self, ink: Ink, value: float, first: str, second: str, color: int, history=None) -> None:
        p = self.s.p
        if ink.h >= 7:
            ink.big(2, 2, f"{value:.0f}")
            ink.text(ink.w - 2, 2, first, p.text, right=True)
            ink.text(ink.w - 2, 3, second, p.dim, right=True)
            ink.bar(2, 4.6 if not self.blocks else 5, ink.w - 4, value / 100, color)
            if history and ink.h >= 11:
                points = curve(history, 36, 90, self.slide)
                ink.chart(1.5, 6.2 if not self.blocks else 7, ink.w - 3, ink.h - (6.8 if not self.blocks else 8), [v / 100 for v in points], color, 0.4)
        else:
            ink.text(2, 1.4 if not self.blocks else 1, f"{value:.0f}%", p.strong)
            ink.text(ink.w - 2, 1.4 if not self.blocks else 1, first, p.dim, right=True)
            ink.bar(2, ink.h - 2, ink.w - 4, value / 100, color)

    def _net(self) -> None:
        s, p = self.s, self.s.p
        ink = self._ink("net", "RED", "BAJADA / SUBIDA")
        unit = "/s" if ink.w > 26 else ""
        ink.text(2, 2, f"↓ {size(s.springs['net.down'])}{unit}", self.cool)
        ink.text(ink.w - 2, 2, f"↑ {size(s.springs['net.up'])}{unit}", p.hot, right=True)
        scale = max(1, s.springs["net.scale"])
        for name, color, fill in ("down", self.cool, 0.5), ("up", mix(p.accent, p.hot, 0.4), 0.2):
            points = curve(s.data.history[name], 36, 90, self.slide)
            ink.chart(1.5, 3.5, ink.w - 3, ink.h - 4.1, [v / scale for v in points], color, fill, name == "down")

    def _table(self) -> None:
        s, p, items = self.s, self.s.p, self.s.list
        x, y, w, h = self.boxes["table"]
        ink = self._ink("table", "PROCESOS", str(len(items.rows)))
        items.page = max(1, h - 3)
        items.scroll()
        s.hits = [hit for hit in s.hits if hit[4][0] != "table"]
        if not items.rows:
            ink.text(2, 2, "Sin resultados" if items.filter else "Leyendo...", p.dim)
        for i, proc in enumerate(items.rows[items.offset : items.offset + items.page]):
            row = 2 + i
            chosen = items.offset + i == items.index
            value = f"{decimal(proc.mem)}%" if items.sort == "mem" else str(proc.pid) if items.sort == "pid" else f"{decimal(proc.cpu)}%"
            busy = min(1.0, proc.cpu / 100)
            if not self.blocks:
                top, bottom = row * ink.ch + 1, (row + 1) * ink.ch - 2
                if chosen:
                    ink.draw.rectangle((ink.cw, top, (w - 1) * ink.cw - 1, bottom), fill=(*_rgb(mix(ink.back, p.accent, 0.34)), 255))
                    ink.draw.rectangle((ink.cw, top, ink.cw + ink.k * 2 - 1, bottom), fill=(*_rgb(p.accent), 255))
                elif busy > 0.02:
                    ink.draw.rectangle((ink.cw, top, ink.cw + (w - 2) * ink.cw * busy, bottom), fill=(*_rgb(mix(ink.back, p.accent, 0.15)), 255))
            ink.text(2, row, proc.name, p.strong if chosen else p.text, width=w - 10)
            ink.text(w - 2, row, value, p.hot if chosen else mix(p.accent, p.hot, round(busy, 2)) if proc.cpu >= 1 else p.dim, right=True)
            if self.blocks and chosen:
                ink.notes.append((1, row, "▸", p.accent))
            s.hits.append((x, y + row, w, 1, ("table", ("row", items.offset + i))))

    # --- One frame -----------------------------------------------------------------------------------------

    @property
    def blocks(self) -> bool:
        return not (self.graphics and self.graphics.kind)

    @property
    def cell(self) -> tuple[int, int]:
        """Pixels per cell."""
        if self.blocks:
            return 1, 2
        # Between 18 and 27 pixels tall, small text is crisp. The terminal scales the rest.
        w, h = self.graphics.cell
        scale = 18 / h if h < 18 else 1 / round(h / 20) if h > 27 else 1
        return max(4, round(w * scale)), max(18, round(h * scale))

    def effects(self, frame: Canvas) -> None:
        if not self.available:
            text = "Este estilo necesita Pillow:  sudo apt install python3-pil"
            frame.text((frame.width - len(text)) // 2, frame.height // 2, text, self.s.p.accent)
            return
        s, rows = self.s, frame.height - 2
        cw, ch = self.cell
        age = s.now - self.born if s.motion else 1000.0
        self.cool = mix(s.p.accent, 0x2FD6C4, 0.82)
        latest = s.data.latest
        cores = len(latest.cores) or 1
        if self.city is None or self.city.source != (cores, self.blocks):
            self.city = City(cores, not self.blocks)
            self.city.source = cores, self.blocks
            self._last = s.t
        city = self.city
        scale = max(1, s.springs["net.scale"])
        # Traffic is judged against both the recent peak and a fixed 2 MB/s, so a quiet network looks quiet.
        flow = [min(1.0, s.springs[k] / scale) * min(1.0, (s.springs[k] / 2e6) ** 0.35) for k in ("net.down", "net.up")]
        city.update(s.t, min(0.25, s.t - self._last) if s.motion else 60, [v / 100 for v in (s.cores if s.motion else latest.cores)],
                    s.springs["mem.mem"] / 100, s.springs["mem.disk"] / 100, *flow)
        self._last = s.t
        if s.motion and s.t - self._turned > TURN_EVERY:
            self.turn()
        simple = s.basic or Canvas.plain
        w, h = frame.width * cw, rows * ch
        part = 2 if not self.blocks and (self.quality < 2 or w * h > LARGE) else 1
        picture = city.render(w // part, h // part, s.t, age, s.p, (self.free[0] * cw / part, self.free[1] * cw / part),
                              bloom=self.quality > 0 and not simple, drift=s.motion and not self.blocks, sky=not simple)
        if part > 1:
            picture = picture.resize((w, h), Image.NEAREST)
        self._refresh_panels()
        notes = self._place_panels(picture, age)
        if self.blocks:
            self._to_cells(frame, picture, notes, simple)
        else:
            self.picture = picture
            for y in range(rows):
                frame.bg[y] = [SEE_THROUGH] * frame.width

    def _refresh_panels(self) -> None:
        """Redraw what changed. The two charts glide, so they take turns."""
        self.frames += 1
        if self.s.motion and self.quality:
            turn = self.frames % (2 if self.quality == 2 else 4)
            self.stale.add("cpu" if turn == 0 else "net" if turn == 1 else "")
        for name in ("cpu", "mem", "disk", "net", "table"):
            if name in self.stale or name not in self.layers:
                getattr(self, "_" + name)()
        self.stale.clear()

    def _place_panels(self, picture, age: float) -> list[tuple[int, int, str, int]]:
        """Put the panels over the scene; after the board is built they slide in from the sides."""
        cw, ch = self.cell
        notes = self._title(picture, age)
        for i, (name, (x, y, w, _h)) in enumerate(self.boxes.items()):
            shown = progress(age - BUILD * 0.72 - i * 0.12, 0.7, out_cubic)
            if shown <= 0:
                continue
            away = round((1 - shown) * (w + 2)) * (-1 if x < self.free[0] else 1)
            ink = self.layers[name]
            picture.paste(ink.image, ((x + away) * cw, y * ch), ink.image)
            notes += [(x + away + nx, y + ny, text, color) for nx, ny, text, color in ink.notes]
        return notes

    def _title(self, picture, age: float) -> list[tuple[int, int, str, int]]:
        """The time, and what Miga is doing, over the sky."""
        s, p = self.s, self.s.p
        shown = progress(age - BUILD * 0.9, 0.9, out_cubic)
        if shown <= 0:
            return []
        middle = s.width // 2
        pet = self.city.mascot.state
        doing = {"sleep": "durmiendo", "jump": "saltando", "top": "vigilando"}.get(pet, "con prisa" if self.city.cpu > 0.7 else "paseando")
        line = f"Miga está {doing} · activo {self.uptime}"
        if self.blocks:
            line = line if len(line) < self.free[1] - self.free[0] else f"Miga está {doing}"
            return [(middle - len(self.clock) // 2, 0, self.clock, mix(self.city.night, p.strong, shown)),
                    (middle - len(line) // 2, 1, line, mix(self.city.night, p.dim, shown))]
        _w, ch = self.cell
        k = max(1, round(ch / 10))
        clock, label = font.mask(self.clock[:5], k * 4, True), font.mask(line, k, True)
        if label.width > (self.free[1] - self.free[0]) * self.cell[0]:
            label = font.mask(f"Miga está {doing}", k, True)
        x, y = picture.width // 2, round(ch * 1.1 - (1 - shown) * ch)
        light = round(shown, 2)
        picture.paste(_rgb(mix(self.city.night, p.hot, light)), (x - clock.width // 2, y), clock)
        picture.paste(_rgb(mix(self.city.night, mix(p.dim, p.accent, 0.4), light)), (x - label.width // 2, y + clock.height + k * 4), label)
        return []

    def _to_cells(self, frame: Canvas, picture, notes, simple: bool) -> None:
        """Two pixels per cell: the upper half block carries one colour and the background the other."""
        w, h = picture.size
        if self.s.encoder.indexed:
            picture = picture.point([v & 0xF0 | v >> 4 for v in range(256)] * 3)
        else:
            picture = picture.point([v & 0xFC for v in range(256)] * 3)  # tiny changes are not worth sending
        r, g, b = picture.split()
        values = memoryview(Image.merge("RGBX", (b, g, r, Image.new("L", (w, h)))).tobytes()).cast("I").tolist()
        for y in range(h // 2):
            top, bottom = values[y * 2 * w : (y * 2 + 1) * w], values[(y * 2 + 1) * w : (y * 2 + 2) * w]
            if Canvas.plain:
                light = [max(c >> 16, c >> 8 & 255, c & 255) for c in top]
                frame.ch[y] = [DENSITY[min(9, v * 10 // 200)] for v in light]
                frame.fg[y], frame.bg[y] = top, [self.s.p.bg] * w
                continue
            frame.ch[y] = ["▀"] * w
            frame.fg[y] = [c | PIXEL for c in top] if simple else top
            frame.bg[y] = bottom
        for x, y, text, color in notes:
            if x < 0:
                text, x = text[-x:], 0
            frame.text(x, y, text, color | (BOLD if color in (self.s.p.strong, self.s.p.accent) else 0))


def _rgb(color: int) -> tuple[int, int, int]:
    return color >> 16 & 255, color >> 8 & 255, color & 255
