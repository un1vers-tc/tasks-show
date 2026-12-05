"""Save PNG screenshots of the running app:  python tests/capturas.py CARPETA [nombre...]

Textual's own SVG screenshot is saved too, but it cannot include terminal images, so the PNG is composed
here from the same cells plus the picture that would be sent to the terminal.
"""

import asyncio
import multiprocessing
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()

from PIL import Image, ImageDraw, ImageFont

from tareas import config
from tareas.app import TareasApp
from tareas.canvas import SEE_THROUGH
from tareas.pixel.output import Graphics, Painter, clean_files

CW, CH = 10, 20
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 16)
BLOCKS = {"▀": (0, 0, 1, .5), "▄": (0, .5, 1, 1), "█": (0, 0, 1, 1), "▌": (0, 0, .5, 1), "▐": (.5, 0, 1, 1)}
latest = {}
original = Painter.image


def keep(self, picture, cols, rows):
    latest["picture"] = picture
    return original(self, picture, cols, rows)


Painter.image = keep


def photo(scene) -> Image.Image:
    rgb = lambda c: (c >> 16 & 255, c >> 8 & 255, c & 255)
    frame = scene.last
    image = Image.new("RGB", (frame.width * CW, frame.height * CH))
    if any(SEE_THROUGH in row for row in frame.bg):
        image.paste(latest["picture"].resize((frame.width * CW, (frame.height - 2) * CH)), (0, 0))
    draw = ImageDraw.Draw(image)
    for y in range(frame.height):
        for x, (char, fg, bg) in enumerate(zip(frame.ch[y], frame.fg[y], frame.bg[y])):
            left, top = x * CW, y * CH
            if bg >= 0:
                draw.rectangle((left, top, left + CW - 1, top + CH - 1), fill=rgb(bg))
            if char in BLOCKS:
                a, b, c, d = BLOCKS[char]
                draw.rectangle((left + a * CW, top + b * CH, left + c * CW - 1, top + d * CH - 1), fill=rgb(fg))
            elif "\u2800" <= char <= "\u28ff":  # braille dots, which this font lacks
                for bit, (dx, dy) in enumerate(((0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3))):
                    if ord(char) >> bit & 1:
                        draw.rectangle((left + 1 + dx * 5, top + 1 + dy * 5, left + 3 + dx * 5, top + 3 + dy * 5), fill=rgb(fg))
            elif char != " ":
                draw.text((left, top + 1), char, font=FONT, fill=rgb(fg))
    return image


def burn():
    while True:
        pass


async def session(folder, name, style="spectacular", kind="kitty", size=(140, 42), wait=4.0, intro=False, load=0, keys=(), theme=None):
    settings = config.load()
    if theme:
        settings["temas"][style] = theme
    workers = [multiprocessing.Process(target=burn, daemon=True) for _ in range(load)]
    for worker in workers:
        worker.start()
    app = TareasApp(settings, style, graphics=Graphics(kind, (CW, CH), True), intro=intro)
    try:
        async with app.run_test(size=size) as pilot:
            await asyncio.sleep(wait)
            await pilot.press(*keys)
            if keys:
                await asyncio.sleep(1.2)
            app.scene.toast = None
            app.scene.dirty.add("ui")
            await asyncio.sleep(0.3)
            photo(app.scene).save(folder / f"{name}.png")
            app.save_screenshot(f"{name}.svg", str(folder / "svg"))
            print(name, f"{app.view.cost * 1000:.0f} ms/imagen", "calidad", getattr(app.scene.style, "quality", "-"))
    finally:
        for worker in workers:
            worker.terminate()
        clean_files()


SHOTS = {
    "intro-1": dict(wait=0.9, intro=True), "intro-2": dict(wait=1.8, intro=True), "reposo": dict(wait=6), "carga-alta": dict(wait=8, load=11),
    "giro": dict(wait=5, load=6, keys=("v",)), "bloques": dict(kind="", wait=8, load=6), "bloques-80x24": dict(kind="", wait=5, size=(80, 24)),
    "pequeno": dict(wait=5, size=(90, 28), load=5), "tema-verde": dict(wait=5, load=6, theme="green"), "selector-tema": dict(wait=5, load=6, keys=("t", "down")),
    "selector-estilo": dict(wait=5, keys=("m",)), "esencial": dict(style="essential", wait=4), "neon": dict(style="neon", wait=4), "consola": dict(style="console", wait=4),
}

if __name__ == "__main__":
    target = Path(sys.argv[1])
    (target / "svg").mkdir(parents=True, exist_ok=True)
    for shot in sys.argv[2:] or SHOTS:
        asyncio.run(session(target, shot, **SHOTS[shot]))
