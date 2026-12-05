"""The Textual application: keyboard, mouse and timing. The scene does the drawing."""

from __future__ import annotations

import signal
import time

from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.geometry import Region
from textual.strip import Strip
from textual.widget import Widget

from . import config
from .data import Collector, send_signal
from .overlays import PICKER
from .scene import Scene
from .state import SORT_NAMES, SORTS
from .styles import STYLES, resolve_style
from .theme import THEMES, resolve_color, resolve_theme, theme_seeds

INTERVALS = (0.5, 1.0, 2.0, 3.0, 5.0)


class View(Widget):
    """Full-screen widget that shows the scene, refreshing only the cells that changed."""

    DEFAULT_CSS = "View { width: 100%; height: 100%; }"

    def __init__(self, scene: Scene):
        super().__init__()
        self.scene = scene
        self.strips: list[Strip | None] = []  # None: work it out when asked
        self.painter = None  # created the first time a style draws directly
        self.settled = 0
        self.cost = 0.0  # how long frames take, on average

    def on_resize(self, event: events.Resize) -> None:
        graphics = getattr(self.scene.styles["spectacular"], "graphics", None)
        if graphics and event.pixel_size and event.pixel_size.width:  # the font size may have changed
            graphics.cell = event.pixel_size.width // event.size.width, event.pixel_size.height // event.size.height
        self.scene.resize(event.size.width, event.size.height)
        self.strips = [Strip.blank(event.size.width)] * event.size.height
        self.tick()

    def tick(self) -> None:
        started = time.perf_counter()
        spans = self.scene.frame()
        if self.scene.style.direct and not self.scene.basic and self.scene.style.available:
            self._send(spans)
            self._watch(time.perf_counter() - started)
            return
        if self.painter and self.painter.shown:
            self.app._driver.write(self.painter.clear())
        if not spans:
            return
        for y, _x, _w in spans:
            self.strips[y] = self.scene.strip(y)
        self.refresh(*(Region(x, y, w, 1) for y, x, w in spans))

    def _send(self, spans) -> None:
        """Write the frame straight to the terminal: a picture, coloured cells or both."""
        scene = self.scene
        if self.painter is None:
            from .pixel.output import Graphics, Painter

            encoder = scene.encoder
            self.painter = Painter(scene.style.graphics or Graphics(), "256" if encoder.indexed else "truecolor", encoder.glyphs)
        picture, scene.style.picture = scene.style.picture, None
        if not spans and picture is None:
            return
        out = self.painter.cells(scene.last, spans)
        if picture is not None:
            rows = scene.height - 2
            out += self.painter.image(picture, scene.width, rows)
            if self.painter.graphics.kind != "kitty":
                out += self.painter.overlay(scene.last, rows)
        elif self.painter.shown:
            out += self.painter.clear()
        self.strips = [None] * scene.height
        self.app._driver.write(f"\x1b[?2026h\x1b7{out}\x1b8\x1b[?2026l")

    def _watch(self, spent: float) -> None:
        """Lower the effects instead of stuttering when this machine cannot keep up."""
        style = self.scene.style
        self.cost += (spent - self.cost) * 0.04
        self.settled = self.settled + 1 if self.cost < 0.3 / self.app.fps else 0
        if style.quality < style.best and self.settled > 450:  # it has been easy for a while
            style.quality, self.settled = style.quality + 1, -2000
            style.layers.clear()
            self.app._schedule()
        elif style.quality and self.cost > 0.7 / self.app.fps and not style.in_intro:
            style.quality -= 1
            style.layers.clear()
            self.cost = 0.0
            self.app._schedule()
            self.scene.notify("Equipo lento: efectos reducidos")

    def render_lines(self, crop: Region) -> list[Strip]:
        """Serve the prepared lines directly: no styles or borders to apply."""
        blank = Strip.blank(crop.width)
        rows = (self._strip(y) if y < len(self.strips) else blank for y in range(crop.y, crop.bottom))
        return [row.crop(crop.x, crop.right) for row in rows]


    def _strip(self, y: int) -> Strip:
        if self.strips[y] is None:
            self.strips[y] = self.scene.strip(y)
        return self.strips[y]


class TareasApp(App):
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [Binding("ctrl+c", "quit", priority=True, show=False)]
    TITLE = "tareas"

    def __init__(self, settings: dict, style: str, colors: str = "truecolor", glyphs: str = "full",
                 intro: bool = True, motion: bool = True, seconds: float = 0,
                 graphics=None, fps: int = 0):
        super().__init__(ansi_color=True)  # colours arrive ready for this terminal
        self.settings = settings
        self.collector = Collector(settings["intervalo"])
        self.collector.want_gpu = STYLES[style].wants_gpu
        self.collector.want_network_details = STYLES[style].wants_connections
        self.scene = Scene(self.collector, STYLES, style, settings["temas"], colors, glyphs, motion, intro)
        self.scene.styles["spectacular"].graphics = graphics
        if graphics and graphics.kind == "sixel":  # slow to encode: start with the lighter version
            self.scene.styles["spectacular"].quality = self.scene.styles["spectacular"].best = 1
        self.wanted_fps = fps
        self.seconds = seconds
        self._before = ""  # what to go back to if a picker is cancelled
        self._timer = None

    def compose(self) -> ComposeResult:
        yield View(self.scene)

    def on_mount(self) -> None:
        self.view = self.query_one(View)
        self.collector.start()
        self._schedule()
        self._explain()
        if self.seconds:
            self.set_timer(self.seconds, self.exit)

    def on_unmount(self) -> None:
        if self.view.painter:
            from .pixel.output import clean_files

            self._driver.write(self.view.painter.clear())
            clean_files()
        self.collector.stop()

    def _schedule(self) -> None:
        """Run at the current style's frame rate."""
        if self._timer:
            self._timer.stop()
        self._timer = self.set_interval(1 / self.fps, self.view.tick)

    @property
    def fps(self) -> int:
        style = self.scene.style
        if not self.scene.motion:
            return 8
        fps = self.wanted_fps or style.fps
        if style.direct:
            painter = self.scene.styles["spectacular"].graphics
            heavy = painter and painter.kind and not painter.files  # the picture travels through the terminal
            fps = min(fps, 4 if self.scene.basic else 5 if heavy and painter.kind == "sixel" else 8 if heavy or not style.quality else fps)
        return fps

    def _save(self) -> None:
        self.settings.update(estilo=self.scene.style.id, intervalo=self.collector.interval)
        config.save(self.settings)

    # --- Actions ------------------------------------------------------------------------------------

    def change_style(self, name: str) -> None:
        self.scene.set_style(name)
        self._schedule()
        self._save()
        self.scene.notify(f"Estilo {self.scene.style.name}")
        self._explain()

    def _explain(self) -> None:
        """Say once why the pixel style is not at its best here."""
        style = self.scene.style
        if style.direct and style.available and style.blocks and "bloques" not in self.settings.get("avisos", []):
            self.settings["avisos"] = [*self.settings.get("avisos", []), "bloques"]
            self.scene.notify("Este terminal no muestra imágenes: modo bloques. Mejor en Kitty")

    # --- Pickers: moving through the list applies each option as a preview --------------------------

    def open_picker(self, mode: str) -> None:
        scene = self.scene
        if mode == "styles":
            scene.options, self._before = [(name, cls.name) for name, cls in STYLES.items()], scene.style.id
        else:
            scene.options, self._before = [(name, seeds[0]) for name, seeds in THEMES.items()], scene.themes[scene.style.id]
            if self._before not in THEMES:
                scene.options.append((self._before, self._before))
        scene.option = [name for name, _ in scene.options].index(self._before)
        scene.mode = mode

    def _preview(self, name: str) -> None:
        if self.scene.mode == "styles":
            self.scene.set_style(name)
            self._schedule()
        elif name != self.scene.themes[self.scene.style.id]:
            self.scene.set_theme(name)

    def _pick(self, key: str, char: str) -> None:
        scene, count = self.scene, len(self.scene.options)
        if key in ("up", "down"):
            scene.option = (scene.option + (1 if key == "down" else -1)) % count
            self._preview(scene.options[scene.option][0])
        elif key == "enter" or char.isdecimal() and 1 <= int(char) <= count:
            name = scene.options[scene.option if key == "enter" else int(char) - 1][0]
            mode, scene.mode = scene.mode, ""
            (self.change_style if mode == "styles" else self.change_theme)(name)
        elif key == "escape" or char.lower() in ("q", "m", "t"):
            self._preview(self._before)
            scene.mode = ""

    def change_theme(self, name: str) -> None:
        self.scene.set_theme(name)
        self.settings["temas"][self.scene.style.id] = name
        self._save()
        self.scene.notify(f"Tema {theme_seeds(name)[0]}")

    def run_command(self, text: str) -> None:
        verb, _, value = text.strip().lstrip(":").partition(" ")
        verb = verb.lower()
        if verb == "estilo":
            name = resolve_style(value)
            if name:
                self.change_style(name)
            else:
                self.scene.notify("Estilos: " + ", ".join(f"{i} {cls.name}" for i, cls in enumerate(STYLES.values(), 1)))
        elif verb == "tema":
            name = resolve_theme(value)
            if name:
                self.change_theme(name)
            else:
                self.scene.notify("Temas: " + ", ".join(f"{i} {seeds[0]}" for i, seeds in enumerate(THEMES.values(), 1)))
        elif verb == "color":
            name = resolve_color(value)
            if name:
                self.change_theme(name)
            else:
                self.scene.notify("Escribe un color así:  :color #ff7a3d")
        elif verb in ("ayuda", "help"):
            self.scene.mode = "help"
        elif verb in ("salir", "q", "quit"):
            self.exit()
        elif verb:
            self.scene.notify(f"Comando desconocido: {verb[:20]}")

    def set_sort(self, sort: str) -> None:
        items = self.scene.list
        items.reverse = not items.reverse if items.sort == sort else False
        items.sort = sort
        items.refresh(self.collector.latest.processes)
        self.scene.notify(f"Orden: {SORT_NAMES[sort]}")

    def ask_kill(self, sig: signal.Signals) -> None:
        process = self.scene.list.selected
        if process:
            self.scene.confirm = (process, sig, sig == signal.SIGKILL)
            self.scene.mode = "confirm"

    def kill(self) -> None:
        process, sig, forced = self.scene.confirm
        result = send_signal(process.pid, process.started, sig)
        name = process.name[:24]
        if result == "ok" and self.scene.style.id == "neon" and self.scene.motion:
            row = self.scene.list.index - self.scene.list.offset
            table = next(panel for panel in self.scene.style.panels if panel.name == "table")
            self.scene.particles.burst(self.scene.width / 3, table.rect[1] + 2 + row, 45)
        self.scene.notify({
            "ok": f"{name}: {'cierre forzado' if forced else 'señal de cierre enviada'}",
            "denied": f"Sin permiso para terminar {name}",
            "gone": f"{name} ya había terminado",
        }[result])
        self.collector.poke()

    # --- Input -----------------------------------------------------------------------------------------

    def on_key(self, event: events.Key) -> None:
        event.stop()
        event.prevent_default()
        self.press(event.key, event.character or "")

    def press(self, key: str, char: str) -> None:
        scene = self.scene
        scene.dirty.add("ui")
        if scene.in_intro and not scene.mode:
            scene.skip_intro()
        elif scene.mode == "help":
            scene.mode = ""
        elif scene.mode == "confirm":
            if char.lower() in ("y", "s"):
                self.kill()
                scene.mode = ""
            elif char.lower() == "n" or key == "escape":
                scene.mode = ""
        elif scene.mode in ("styles", "themes"):
            self._pick(key, char)
        elif scene.mode:
            self._type(key, char)
        else:
            self._shortcut(key, char)

    def _type(self, key: str, char: str) -> None:
        """Typing in the search box or the command bar."""
        scene, searching = self.scene, self.scene.mode == "search"
        if key == "escape":
            scene.mode, scene.input = "", ""
        elif key == "enter":
            mode, text = scene.mode, scene.input
            scene.mode, scene.input = "", ""
            if mode == "command":
                self.run_command(text)
            return
        elif key == "backspace":
            scene.input = scene.input[:-1]
        elif char and char.isprintable() and len(scene.input) < 60:
            scene.input += char
        if searching:  # results update while typing
            scene.list.filter = scene.input
            scene.list.refresh(self.collector.latest.processes)

    def _shortcut(self, key: str, char: str) -> None:
        scene, items = self.scene, self.scene.list
        moves = {"up": -1, "down": 1, "pageup": -items.page, "pagedown": items.page}
        if key in moves:
            items.move(moves[key])
        elif key == "home":
            items.go(0)
        elif key == "end":
            items.go(len(items.rows) - 1)
        elif key == "escape" and items.filter:
            items.filter = ""
            items.refresh(self.collector.latest.processes)
        elif char in ("q", "Q"):
            self.exit()
        elif char in ("h", "H", "?"):
            scene.mode = "help"
        elif char in ("m", "M"):
            self.open_picker("styles")
        elif char in ("t", "T", "c", "C"):
            self.open_picker("themes")
        elif char in ("v", "V"):
            if scene.style.id == "spectacular":
                scene.style.turn()
            else:
                scene.notify("La cámara solo gira en el estilo Espectacular")
        elif char == ":":
            scene.mode, scene.input = "command", ""
        elif char == "/":
            scene.mode, scene.input = "search", items.filter
        elif char == "s":
            items.reverse = False
            items.sort = SORTS[(SORTS.index(items.sort) + 1) % len(SORTS)]
            items.refresh(self.collector.latest.processes)
            scene.notify(f"Orden: {SORT_NAMES[items.sort]}")
        elif char == "r":
            items.reverse = not items.reverse
            items.refresh(self.collector.latest.processes)
        elif char == "u":
            items.only_mine = not items.only_mine
            items.refresh(self.collector.latest.processes)
            scene.notify("Solo mis procesos" if items.only_mine else "Todos los procesos")
        elif char == "k":
            self.ask_kill(signal.SIGTERM)
        elif char == "K":
            self.ask_kill(signal.SIGKILL)
        elif char == "p":
            self.collector.paused = not self.collector.paused
            scene.notify("En pausa" if self.collector.paused else "Datos en marcha")
        elif char == "a":
            scene.set_motion(not scene.motion)
            self.settings["animaciones"] = scene.motion
            self._schedule()
            self._save()
            scene.notify("Animaciones activadas" if scene.motion else "Animaciones reducidas")
        elif char in ("+", "-"):
            now = min(range(len(INTERVALS)), key=lambda i: abs(INTERVALS[i] - self.collector.interval))
            now = max(0, min(len(INTERVALS) - 1, now + (-1 if char == "+" else 1)))  # + is faster
            self.collector.interval = INTERVALS[now]
            self.collector.poke()
            self._save()
            scene.notify(f"Datos cada {INTERVALS[now]:g} s".replace(".", ","))

    def on_mouse_down(self, event: events.MouseDown) -> None:
        scene = self.scene
        if scene.in_intro and not scene.mode or scene.mode in ("help", "confirm"):
            if scene.mode != "confirm":
                self.press("escape", "")
            return
        if scene.mode in ("styles", "themes"):
            row = event.y - PICKER[1] - 2
            inside = PICKER[0] <= event.x < PICKER[0] + PICKER[2] and 0 <= row < len(scene.options)
            self._pick("" if inside else "escape", str(row + 1) if inside else "")
            return
        action = scene.click(event.x, event.y)
        if action is None:
            return
        scene.dirty.add("ui")
        kind, value = action
        if kind == "row":
            scene.list.go(value)
        elif kind == "sort":
            self.set_sort(value)
        elif kind == "key":
            self.press(value, value)

    def on_mouse_scroll_down(self) -> None:
        self._scroll(3)

    def on_mouse_scroll_up(self) -> None:
        self._scroll(-3)

    def _scroll(self, rows: int) -> None:
        if not self.scene.mode:
            self.scene.list.move(rows)
            self.scene.dirty.add("ui")
