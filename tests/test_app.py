import asyncio
import os
import signal
import subprocess
import uuid

import pytest

from tareas import config
from tareas.app import TareasApp
from tareas.data import read_stat


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))


def run(scenario, size=(100, 30), **options):
    async def go():
        app = TareasApp(config.load(), options.pop("style", "essential"), intro=options.pop("intro", False), **options)
        async with app.run_test(size=size) as pilot:
            await pilot.pause(0.5)
            await scenario(app, pilot)

    asyncio.run(go())


def test_every_key():
    async def scenario(app, pilot):
        scene = app.scene
        assert scene.list.rows
        await pilot.press("m", "down")
        assert scene.style.id == "neon" and config.load()["estilo"] == "essential"  # only a preview
        await pilot.press("enter")
        assert scene.mode == "" and config.load()["estilo"] == "neon"
        await pilot.press("t", "5")
        assert scene.themes["neon"] == "red" and config.load()["temas"]["neon"] == "red"
        await pilot.press("t", "down", "down", "escape")
        assert scene.themes["neon"] == "red" and scene.mode == ""
        await pilot.press("m", "up", "up", "escape")
        assert scene.style.id == "neon"
        await pilot.press("s")
        assert scene.list.sort == "mem"
        await pilot.press("r", "u", "p", "a", "plus")
        assert scene.list.reverse and scene.list.only_mine and app.collector.paused and not scene.motion
        assert app.collector.interval == 0.5
        await pilot.press("minus", "minus")
        assert app.collector.interval == 2.0
        await pilot.press("r", "down", "down")
        assert scene.list.index == 2
        await pilot.press("end", "pageup", "pagedown", "home")
        assert scene.list.index == 0
        await pilot.press("h")
        assert scene.mode == "help"
        await pilot.press("x")
        assert scene.mode == ""

    run(scenario)


@pytest.mark.parametrize("text, expected", [("estilo neon", "neon"), ("estilo consola", "console"), ("estilo Neón", "neon"), ("estilo x", "essential"), ("estilo 2", "neon"), ("estilo espectacular", "spectacular"), ("nada", "essential")])
def test_command_bar(text, expected):
    async def scenario(app, pilot):
        await pilot.press(":")
        for char in text:
            app.press(char, char)
        await pilot.press("enter")
        assert app.scene.style.id == expected and app.scene.mode == ""

    run(scenario)


def test_search_without_results_and_kill_does_nothing():
    async def scenario(app, pilot):
        await pilot.press("slash", *uuid.uuid4().hex[:12], "enter", "k")
        assert app.scene.list.rows == [] and app.scene.mode == ""
        await pilot.pause(0.2)
        assert any("Ningún proceso" in "".join(row) for row in app.scene.last.ch)
        await pilot.press("escape")
        assert app.scene.list.rows

    run(scenario)


@pytest.mark.parametrize("key, sig", [("k", signal.SIGTERM), ("K", signal.SIGKILL)])
def test_kill_asks_first(key, sig):
    child = subprocess.Popen(["sleep", "54321"])

    async def scenario(app, pilot):
        await pilot.press("p")  # freeze the list, then choose exactly this process
        items = app.scene.list
        app.collector.sample()
        items.refresh(app.collector.latest.processes)
        items.go(next(i for i, p in enumerate(items.rows) if p.pid == child.pid))
        await pilot.press(key)
        assert app.scene.confirm[0].pid == child.pid
        assert app.scene.mode == "confirm" and child.poll() is None
        await pilot.press("n", key)
        assert child.poll() is None and app.scene.confirm[0].pid == child.pid
        await pilot.press("y")
        assert child.wait(2) == -sig

    run(scenario)


def test_kill_without_permission_shows_a_notice():
    if os.geteuid() == 0:
        pytest.skip("root can signal everything")

    async def scenario(app, pilot):
        process = next(p for p in app.collector.latest.processes if p.pid == 1)
        assert read_stat(1)
        app.scene.confirm = (process, signal.SIGCONT, False)
        app.kill()
        assert "Sin permiso" in app.scene.toast[0]

    run(scenario)


def test_intro_is_skipped_by_any_key_and_resize_is_safe():
    async def scenario(app, pilot):
        assert app.scene.in_intro
        await pilot.press("q")
        assert not app.scene.in_intro and app.is_running
        for size in ((40, 10), (80, 24), (200, 60), (90, 25)):
            await pilot.resize_terminal(*size)
            await pilot.pause(0.1)
        assert app.scene.width == 90

    run(scenario, intro=True, style="console")


def test_mouse_selects_rows_and_presses_buttons():
    async def scenario(app, pilot):
        table = next(p for p in app.scene.style.panels if p.name == "table")
        await pilot.click(offset=(10, table.rect[1] + 4))
        assert app.scene.list.index == 2
        x = next(h[0] for h in app.scene.hits if h[4][1] == ("key", "h"))
        await pilot.click(offset=(x + 1, 29))
        assert app.scene.mode == "help"

    run(scenario)
