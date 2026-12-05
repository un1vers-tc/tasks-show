import pytest

from tareas.data import Collector
from tareas.scene import Scene
from tareas.styles import STYLES, resolve_style
from tareas.theme import THEMES


@pytest.fixture(scope="module")
def collector():
    c = Collector()
    c.want_network_details = True
    c.sample()
    c.sample()
    return c


def screen(scene):
    return "\n".join("".join(row) for row in scene.last.ch)


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("width, height", [(80, 24), (81, 25), (100, 30), (133, 43), (220, 60), (300, 90)])
@pytest.mark.parametrize("cores", [1, 4, 16, 64, 256])
@pytest.mark.parametrize("gpu", [None, {"name": "RTX 4060", "usage": 50.0, "temp": None, "used": None, "total": None}])
def test_every_size_draws(collector, style, width, height, cores, gpu):
    collector.latest.cores = [i * 100 / cores for i in range(cores)]
    collector.gpu.value = gpu
    scene = Scene(collector, STYLES, style, {}, intro=False)
    scene.resize(width, height)
    for _ in range(3):
        scene.frame()
        scene.dirty.add("all")
    collector.gpu.value = None
    assert all(len(r) == width for rows in (scene.last.ch, scene.last.fg, scene.last.bg) for r in rows)
    scene.set_motion(False)
    scene.frame()
    text = screen(scene)
    assert "M: estilo · T: tema · :tema <nº o nombre>" in text and f"Estilo: {STYLES[style].name}" in text


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("theme", THEMES)
def test_themes_change_the_screen(collector, style, theme):
    scene = Scene(collector, STYLES, style, {style: theme}, motion=False)
    scene.resize(100, 30)
    scene.frame()
    assert scene.p.accent == THEMES[theme][1]
    assert any(THEMES[theme][1] in [c & 0xFFFFFF for c in row] for row in scene.last.fg)


@pytest.mark.parametrize("style", STYLES)
def test_intro_runs_at_every_moment(collector, style):
    for size in ((80, 24), (200, 55)):
        scene = Scene(collector, STYLES, style, {})
        scene.resize(*size)
        for step in range(40):
            from tareas.canvas import Canvas
            frame = Canvas(*size)
            scene.style.intro(frame, step / 40)
            assert all(len(r) == size[0] for rows in (frame.ch, frame.fg, frame.bg) for r in rows)


def test_idle_scene_sends_nothing(collector):
    scene = Scene(collector, STYLES, "essential", {}, motion=False)
    scene.resize(80, 24)
    scene.frame()
    scene._clock = int(__import__("time").time())
    scene.dirty.clear()
    assert scene.frame() == []


def test_small_terminal_and_back(collector):
    scene = Scene(collector, STYLES, "neon", {}, motion=False)
    scene.resize(40, 10)
    scene.frame()
    assert "Mínimo 80x24" in screen(scene)
    scene.resize(90, 28)
    scene.frame()
    assert "Estilo: Neón" in screen(scene)


def test_style_names():
    assert [resolve_style(x) for x in ("Esencial", "neón", "NEON", "CONSOLA", "x", "4", "Espectácular", "0", "9")] == [
        "essential", "neon", "neon", "console", None, "spectacular", "spectacular", None, None]


def test_data_errors_are_shown(collector):
    scene = Scene(collector, STYLES, "essential", {}, motion=False)
    scene.resize(80, 24)
    collector.error = "OSError: prueba"
    scene.frame()
    collector.error = ""
    assert "No se pueden leer los datos" in screen(scene)
