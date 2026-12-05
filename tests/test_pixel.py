import asyncio
import base64
import os
import re

import pytest

pytest.importorskip("PIL")

from PIL import Image

from tareas import config
from tareas.app import TareasApp
from tareas.canvas import SEE_THROUGH, Canvas
from tareas.pixel.output import Graphics, Painter, clean_files, parse_replies, sixel


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))


@pytest.mark.parametrize("text, env, kind, files, cell", [
    ("\x1b_Gi=4211;OK\x1b\\\x1b_Gi=4212;OK\x1b\\\x1b[6;22;11t\x1b[?62;c", {}, "kitty", True, (11, 22)),
    ("\x1b_Gi=4211;OK\x1b\\\x1b_Gi=4212;EBADF:x\x1b\\\x1b[?62;4c", {}, "kitty", False, (10, 20)),
    ("\x1b[?62;4;22c", {}, "sixel", False, (10, 20)),
    ("\x1b[?4;22c", {}, "", False, (10, 20)),  # the first number is the terminal's class, not a feature
    ("\x1b[?65;1;9c", {"TERM_PROGRAM": "WezTerm"}, "iterm", False, (10, 20)),
    ("", {}, "", False, (10, 20)),
])
def test_terminal_answers(text, env, kind, files, cell):
    found = parse_replies(text, env)
    assert (found.kind, found.files, found.cell) == (kind, files, cell)


def decode_sixel(text: str) -> Image.Image:
    body = text[text.index("q") + 1 : -2]
    w, h = map(int, re.match(r'"1;1;(\d+);(\d+)', body).groups())
    palette = {int(m[1]): tuple(int(v) * 255 // 100 for v in m.groups()[1:]) for m in re.finditer(r"#(\d+);2;(\d+);(\d+);(\d+)", body)}
    body = re.sub(r'^"[\d;]+|#\d+;2;\d+;\d+;\d+', "", body)
    image = Image.new("RGB", (w, h))
    x = top = color = 0
    for m in re.finditer(r"#(\d+)|!(\d+)(.)|([?-~])|(\$)|(-)", body):
        if m[1]:
            color = int(m[1])
        elif m[5] or m[6]:
            x, top = 0, top + 6 * bool(m[6])
        else:
            for _ in range(int(m[2] or 1)):
                for bit in range(6):
                    if ord(m[3] or m[4]) - 63 >> bit & 1:
                        image.putpixel((x, top + bit), palette[color])
                x += 1
    return image


def test_sixel_round_trip():
    picture = Image.new("RGB", (40, 15), (255, 0, 0))
    picture.paste((0, 0, 255), (7, 4, 33, 13))
    back = decode_sixel(sixel(picture))
    assert back.size == picture.size and back.tobytes() == picture.tobytes()


def test_kitty_images_by_file_and_by_pieces():
    noise = Image.effect_noise((90, 90), 90).convert("RGB")
    try:
        text = Painter(Graphics("kitty", files=True), "truecolor", "full").image(noise, 9, 4)
        path = base64.b64decode(re.search(r"t=t;([^\x1b]+)", text)[1]).decode()
        with open(path, "rb") as file:
            assert file.read() == noise.tobytes()
    finally:
        clean_files()
    assert not os.path.exists(path)
    text = Painter(Graphics("kitty"), "truecolor", "full").image(noise, 9, 4)
    pieces = re.findall(r"\x1b_G([^;]*);([^\x1b]*)\x1b\\", text)
    assert len(pieces) > 2 and [p[0][-3:] for p in pieces] == ["m=1"] * (len(pieces) - 1) + ["m=0"] or pieces[-1][0].endswith("m=0")
    assert __import__("zlib").decompress(base64.b64decode("".join(p[1] for p in pieces))) == noise.tobytes()


def test_overlay_only_covers_the_dialog():
    frame = Canvas(6, 2)
    frame.bg = [[SEE_THROUGH] * 6 for _ in range(2)]
    frame.text(2, 1, "hi", 0xFFFFFF, 0)
    text = Painter(Graphics("sixel"), "truecolor", "full").overlay(frame, 2)
    assert re.sub(r"\x1b\[[\d;]*[mH]", "", text) == "hi" and "\x1b[2;3H" in text


@pytest.mark.parametrize("kind", ["", "kitty", "sixel", "iterm"])
def test_the_style_runs_with_every_kind_of_terminal(kind):
    sent = []

    async def go():
        app = TareasApp(config.load(), "spectacular", graphics=Graphics(kind, files=True))
        async with app.run_test(size=(100, 30)) as pilot:
            app._driver.write = sent.append
            assert app.scene.in_intro
            await pilot.press("x")
            assert not app.scene.in_intro
            for keys in (("v",), ("h", "x"), ("t", "down", "escape"), ("m", "up", "down", "enter"), ("slash", "z", "escape"), ("a",), ("a",)):
                await pilot.press(*keys)
                await pilot.pause(0.15)
            assert app.scene.style.id == "spectacular" and app.scene.list.rows
            for size in ((80, 24), (40, 10), (170, 50)):
                await pilot.resize_terminal(*size)
                await pilot.pause(0.15)
            await pilot.press("m", "1")
            await pilot.pause(1)
            assert app.scene.style.id == "essential"
            assert all(SEE_THROUGH not in row for row in app.scene.last.bg)

    try:
        asyncio.run(go())
    finally:
        clean_files()
    mark = {"": "▀", "kitty": "\x1b_Ga=T", "sixel": "\x1bP0;1;0q", "iterm": "]1337;File"}[kind]
    assert any(mark in text for text in sent)
    if kind == "kitty":
        assert "a=d,d=I,i=4221" in sent[-1] + sent[-2] + "".join(sent)


def test_custom_colour_command_is_saved():
    async def go():
        app = TareasApp(config.load(), "spectacular", intro=False)
        async with app.run_test(size=(100, 30)) as pilot:
            app.run_command(":color #ff7a3d")
            await pilot.pause(1)
            assert app.scene.p.accent == 0xFF7A3D

    asyncio.run(go())
    assert config.load()["temas"]["spectacular"] == "#ff7a3d"
