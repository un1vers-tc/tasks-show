"""Command line entry point."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__, config
from .term import detect_colors, detect_glyphs
from .theme import THEMES, resolve_theme


class Parser(argparse.ArgumentParser):
    """argparse explains errors in English; this one answers in Spanish."""

    def error(self, message: str):
        self.exit(2, f"Opción no válida. Escribe {self.prog} --ayuda para ver las disponibles.\n")


class Help(argparse.Action):
    """Print the help in English and then in Spanish."""

    def __call__(self, parser, *_):
        build_parser("en").print_help()
        print()
        build_parser("es").print_help()
        parser.exit()


def build_parser(language: str = "es") -> Parser:
    def tr(spanish: str, english: str) -> str:
        return english if language == "en" else spanish

    about = tr("Gestor de tareas para terminal. Uso: %(prog)s [opciones]", "Terminal task manager. Usage: %(prog)s [options]")
    parser = Parser(prog="tasksshow", usage=argparse.SUPPRESS, description=about, add_help=False)
    add = parser.add_argument_group(tr("opciones", "options")).add_argument
    name = tr("NOMBRE", "NAME")
    add("-h", "--help", "--ayuda", action=Help, nargs=0, help=tr("muestra esta ayuda", "show this help"))
    add("--version", action="version", version=f"tareas {__version__}", help=tr("muestra la versión", "show the version"))
    add("--estilo", metavar=name, help=tr("estilo, por número o nombre: ", "style, by number or name: ") + "1 esencial, 2 neon, 3 consola, 4 espectacular")
    add("--tema", metavar=name, help=tr("tema, por número o nombre (o un color, '#ff7a3d'): ", "theme, by number or name (or a color, '#ff7a3d'): ")
        + ", ".join(f"{i} {seeds[0]}" for i, seeds in enumerate(THEMES.values(), 1)))
    add("--sin-intro", action="store_true", help=tr("abre sin la animación inicial", "skip the opening animation"))
    add("--sin-animaciones", action="store_true",
        help=tr("animaciones reducidas (equipos lentos o SSH)", "reduced motion (slow machines or SSH)"))
    add("--ascii", action="store_true", help=tr("usa solo caracteres básicos", "use only basic characters"))
    add("--color", choices=("auto", "truecolor", "256", "8"), default="auto",
        help=tr("cuántos colores admite el terminal", "how many colors the terminal supports"))
    add("--graficos", choices=("auto", "kitty", "sixel", "iterm", "bloques"), default="auto",
        help=tr("cómo dibuja el estilo Espectacular", "how the Espectacular style is drawn"))
    add("--fps", metavar="N", type=int, default=0,
        help=tr("imágenes por segundo, de 1 a 60 (Espectacular usa 15)", "frames per second, 1 to 60 (Espectacular uses 15)"))
    add("--prueba", metavar=tr("SEG", "SEC"), type=float, default=0,
        help=tr("se cierra tras SEG segundos y muestra su consumo", "close after SEC seconds and report CPU use"))
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    colors = detect_colors() if args.color == "auto" else {"8": "standard"}.get(args.color, args.color)
    glyphs = "ascii" if args.ascii else detect_glyphs()
    os.environ["TEXTUAL_COLOR_SYSTEM"] = colors  # must be set before Textual is imported
    from .styles import resolve_style

    settings = config.load()
    style = resolve_style(settings["estilo"]) or "essential"
    settings["temas"] = {s: t for s, t in settings["temas"].items() if resolve_theme(t) == t}
    if args.estilo:
        style = resolve_style(args.estilo)
        if not style:
            parser.exit(2, "Estilo desconocido. Usa 1 esencial, 2 neon, 3 consola o 4 espectacular.\n")
    if args.tema:
        theme = resolve_theme(args.tema)
        if not theme:
            parser.exit(2, "Tema desconocido. Usa " + ", ".join(f"{i} {seeds[0]}" for i, seeds in enumerate(THEMES.values(), 1)) + ".\n")
        settings["temas"][style] = theme
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("tareas necesita un terminal interactivo.", file=sys.stderr)
        return 1
    settings["estilo"] = style
    config.save(settings)

    from .app import TareasApp
    from .styles import STYLES

    graphics = None
    if STYLES["spectacular"].available and colors != "standard" and not args.ascii:
        from .pixel.output import detect

        graphics = detect(args.graficos)

    motion = settings["animaciones"] and not args.sin_animaciones
    app = TareasApp(settings, style, colors, glyphs, intro=not args.sin_intro, motion=motion, seconds=args.prueba,
                    graphics=graphics, fps=max(0, min(60, args.fps)))
    start, used = os.times().elapsed, sum(os.times()[:2])
    app.run()
    if args.prueba:
        now = os.times()
        print(f"Prueba correcta: CPU {(sum(now[:2]) - used) / (now.elapsed - start) * 100:.1f}% de un núcleo")
    return app.return_code or 0
