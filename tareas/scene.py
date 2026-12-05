"""The scene: decides what must be redrawn, layers the effects and returns changed lines."""

from __future__ import annotations

import time

from .canvas import BOLD, CLEAR, SEE_THROUGH, Canvas, Encoder
from .data import Collector
from .fx import transitions
from .fx.easing import Springs, in_out, out_cubic, progress
from .fx.particles import Particles
from .overlays import draw_confirm, draw_help, draw_picker, draw_toast, draw_too_small
from .state import ProcessList
from .theme import Palette, blend_palettes, gradient, make_palette

MIN_WIDTH, MIN_HEIGHT = 80, 24
INTRO, SWITCH, MORPH, REVEAL = 2.4, 0.7, 0.8, 0.5  # seconds


class Scene:
    def __init__(self, collector: Collector, styles: dict, style: str, themes: dict[str, str],
                 colors: str = "truecolor", glyphs: str = "full", motion: bool = True, intro: bool = True):
        self.data = collector
        self.styles = {name: cls(self) for name, cls in styles.items()}
        self.style = self.styles[style]
        self.themes = {name: themes.get(name) or s.default_theme for name, s in self.styles.items()}
        Canvas.plain = glyphs == "ascii"
        self.encoder = Encoder(colors, glyphs)
        self.list = ProcessList()
        self.springs = Springs()
        self.particles = Particles()
        self.p: Palette = make_palette(self.themes[style], style)
        self.basic = colors == "standard"
        self.motion = self.springs.enabled = motion
        # Input modes: "", "search", "command", "confirm", "help", "styles", "themes"
        self.mode = ""
        self.input = ""
        self.confirm: tuple | None = None  # (process, signal, forced)
        self.options: list[tuple[str, str]] = []  # the open picker: id and label
        self.option = 0
        self.toast: tuple[str, float] | None = None
        self.width = self.height = 0
        self.content = self.last = None
        self.hits: list[tuple[int, int, int, int, object]] = []  # clickable areas: x, y, w, h, action
        self.dirty: set[str] = {"all"}
        self.now = time.monotonic()
        self.t = 0.0  # seconds since the scene started; drives every looping effect
        self._count = -1
        self._clock = 0
        self._error = ""
        self._chart = -1
        self._morph: tuple[Palette, Palette, float] | None = None
        self._switch: tuple[Canvas, float, object] | None = None
        self._reveal: float | None = None
        self._intro: float | None = self.now if intro and motion and not self.style.seamless else None
        if self.style.seamless:
            self.style.start(intro)
        if not self._intro:
            self._start_reveal()

    # --- Changes requested by the app ---------------------------------------------------------

    def resize(self, width: int, height: int) -> None:
        self.width, self.height = width, height
        self.content = Canvas(width, height)
        self.last = None
        self._switch = None
        if not self.too_small:
            self.style.build(width, height)
        self.dirty.add("all")

    @property
    def too_small(self) -> bool:
        return self.width < MIN_WIDTH or self.height < MIN_HEIGHT

    @property
    def in_intro(self) -> bool:
        return self._intro is not None or self.style.in_intro

    def skip_intro(self) -> None:
        self.style.skip()
        if self._intro is not None:
            self._intro = None
            self._leave(0.4)

    def _leave(self, _duration: float) -> None:
        """Go from whatever is on screen to the live view."""
        seamless = self.style.seamless
        see_through = self.last is not None and any(row[0] == SEE_THROUGH for row in self.last.bg)
        if self.last and self.motion and not seamless and not see_through:
            self._switch = (self.last, self.now, self.style.transition)
        if see_through or seamless:
            self.last = None  # redraw every cell
        self._switch = None if seamless else self._switch
        self._start_reveal()
        self.dirty.add("all")

    def _start_reveal(self) -> None:
        self._reveal = self.now if self.motion and not self.style.seamless else None

    def set_style(self, name: str) -> None:
        if self.style is self.styles[name]:
            return
        self.style = self.styles[name]
        self.data.want_gpu = self.style.wants_gpu
        self.data.want_network_details = self.style.wants_connections
        self.data.poke()
        self.p = make_palette(self.themes[name], name)
        self._morph = None
        self._intro = None
        if not self.too_small:
            self.style.build(self.width, self.height)
        self.content = Canvas(self.width, self.height)
        self.hits.clear()
        if self.style.seamless:
            self.style.start()
        self._leave(SWITCH)

    def set_theme(self, theme: str) -> None:
        self.themes[self.style.id] = theme
        target = make_palette(theme, self.style.id)
        if self.motion:
            self._morph = (self.p, target, self.now)
        else:
            self.p = target
        self.dirty.add("all")

    def set_motion(self, on: bool) -> None:
        self.motion = self.springs.enabled = on
        if not on:
            if self._morph:
                self.p = self._morph[1]
            self.style.skip()
            self._morph = self._switch = self._reveal = self._intro = None
            self.particles.items.clear()
        self.dirty.add("all")

    def notify(self, text: str) -> None:
        self.toast = (text, self.now)
        self.dirty.add("ui")

    # --- Frame ------------------------------------------------------------------------------------

    @property
    def edge(self) -> list[int]:
        return gradient([self.p.hot, self.p.accent2, self.p.accent, self.p.deep], 8)

    @property
    def phase(self) -> float:
        """How far the charts have slid towards the next sample, in quarter steps."""
        if not self.motion or self.data.paused:
            return 1.0
        return min(1.0, int((self.now - self.data.latest.time) / self.data.interval * 4) / 4)

    def _update(self, dt: float) -> None:
        """Advance time-based values and note what they affect."""
        dirty = self.dirty
        if self.data.count != self._count:
            self._count = self.data.count
            self._feed()
            dirty.add("data")
        if self.data.error != self._error:  # say so instead of silently freezing
            self._error = self.data.error
            if self._error:
                self.notify("No se pueden leer los datos: " + self._error[:50])
        if int(time.time()) != self._clock:
            self._clock = int(time.time())
            dirty.add("clock")
        chart = int(self.phase * 4)
        if chart != self._chart:
            self._chart = chart
            dirty.add("chart")
        self.springs.set("sel.pos", self.list.index - self.list.offset)
        dirty.update(name.split(".")[0] for name in self.springs.update(dt, self.style.tau))
        if self._morph:
            start, target, since = self._morph
            t = progress(self.now - since, MORPH, in_out)
            self.p = blend_palettes(start, target, t) if t < 1 else target
            if t >= 1:
                self._morph = None
            dirty.add("all")

    def _feed(self) -> None:
        s, springs = self.data.latest, self.springs
        self.list.refresh(s.processes)
        springs.set("cpu.total", s.cpu)
        for i, load in enumerate(s.cores):
            springs.set(f"core.{i}", load)
        for name in ("mem", "swap", "disk"):
            springs.set(f"mem.{name}", getattr(s, name))
        springs.set("net.down", s.down)
        springs.set("net.up", s.up)
        recent = [max(list(self.data.history[k])[-90:]) for k in ("down", "up")]
        # Chart scales follow recent peaks, so quiet systems still show their activity.
        peak = max(list(self.data.history["cpu"])[-60:])
        for name, value in (("net.scale", max(20_000, *recent) * 1.15), ("cpu.scale", min(100, max(20, peak * 1.2)))):
            if name not in springs.value:
                springs.jump(name, value)
            springs.set(name, value)
        if self.data.gpu.value:
            springs.set("gpu.usage", self.data.gpu.value["usage"])

    @property
    def cores(self) -> list[float]:
        return [self.springs[f"core.{i}"] for i in range(len(self.data.latest.cores))]

    def busy(self) -> bool:
        """Whether something is animating right now."""
        return bool(self._intro or self._switch or self._reveal or self._morph or self.particles.items)

    def frame(self) -> list[tuple[int, int, int]]:
        """Advance and draw. Returns changed spans as (row, first column, width)."""
        now = time.monotonic()
        dt, self.now = min(0.25, now - self.now), now
        self.t += dt
        if not self.width:
            return []
        self._update(dt)
        if self.toast and now - self.toast[1] > 2.6:
            self.toast = None
            self.dirty.add("ui")
        toast_moving = self.toast is not None and self.motion and not 0.35 < now - self.toast[1] < 2.2
        live = self.motion and self.style.live and not self.too_small
        if not (self.dirty or live or toast_moving or self.busy()):
            return []
        dirty, self.dirty = self.dirty, set()
        if self.too_small:
            frame = Canvas(self.width, self.height)
            draw_too_small(frame, self.p, MIN_WIDTH, MIN_HEIGHT)
            self._resolve(frame)
            return self._diff(frame)
        if self._intro is not None:
            t = (now - self._intro) / INTRO
            if t < 1:
                frame = Canvas(self.width, self.height)
                self.style.intro(frame, t)
                self._resolve(frame)
                self.dirty |= dirty
                return self._diff(frame)
            self.skip_intro()
            dirty.add("all")
            self.dirty.clear()
        for panel in self.style.panels:
            if "all" in dirty or panel.on & dirty:
                x, y, w, h = panel.rect
                self.hits = [hit for hit in self.hits if hit[4][0] != panel.name]
                self.content.fill(x, y, w, h)
                panel.draw(self.content, x, y, w, h)
        frame = self.content.copy()
        self.style.effects(frame)
        self._resolve(frame)
        self._overlay(frame, dt)
        return self._diff(frame)

    def _resolve(self, frame: Canvas) -> None:
        base = self.p.bg
        frame.bg = [[base if b == CLEAR else b for b in row] if CLEAR in row else row for row in frame.bg]

    def _overlay(self, frame: Canvas, dt: float) -> None:
        p, edge = self.p, self.edge
        if self._reveal is not None:
            elapsed, pending = self.now - self._reveal, False
            for i, panel in enumerate(self.style.panels):
                t = progress(elapsed - i * 0.07, REVEAL, out_cubic)
                if t < 1:
                    pending = True
                    self.style.reveal(frame, panel.rect, t, p.bg, edge)
            if not pending:
                self._reveal = None
        if self._switch:
            old, since, effect = self._switch
            t = progress(self.now - since, SWITCH, in_out)
            if t < 1 and (old.width, old.height) == (frame.width, frame.height):
                effect(frame, old, t, p.bg, edge)
            else:
                self._switch = None
        if self.particles.items:
            self.particles.update(dt)
            for x, y, char, fade, hue in self.particles.cells():
                frame.put(x, y, char, p.ramp[min(63, int(20 + hue * 20 + fade * 23))] | BOLD)
        if self.mode == "help":
            draw_help(frame, p)
        elif self.mode in ("styles", "themes"):
            draw_picker(frame, p, self)
        elif self.mode == "confirm" and self.confirm:
            draw_confirm(frame, p, self.confirm)
        if self.toast:
            age = self.now - self.toast[1]
            shown = min(progress(age, 0.3, out_cubic), progress(2.6 - age, 0.3, out_cubic)) if self.motion else 1
            draw_toast(frame, p, self.toast[0], shown)

    def _diff(self, frame: Canvas) -> list[tuple[int, int, int]]:
        """Compare with the previous frame, so only what changed is sent to the terminal."""
        last, self.last = self.last, frame
        width = self.width
        if last is None or (last.width, last.height) != (width, self.height):
            return [(y, 0, width) for y in range(self.height)]
        spans = []
        for y in range(self.height):
            new, old = (frame.ch[y], frame.fg[y], frame.bg[y]), (last.ch[y], last.fg[y], last.bg[y])
            if new == old:
                continue
            first, end = width, 0
            for a, b in zip(new, old):
                if a == b:
                    continue
                i = 0
                while i < first and a[i] == b[i]:
                    i += 1
                first = i
                j = width
                while j > end and a[j - 1] == b[j - 1]:
                    j -= 1
                end = j
            spans.append((y, first, end - first))
        return spans

    def strip(self, y: int):
        frame = self.last
        return self.encoder.strip(frame.ch[y], frame.fg[y], frame.bg[y])

    def click(self, x: int, y: int):
        """The action under the mouse, if any."""
        for hx, hy, w, h, (_owner, action) in reversed(self.hits):
            if hx <= x < hx + w and hy <= y < hy + h:
                return action
        return None
