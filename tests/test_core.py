import json

import pytest

from tareas import config
from tareas.canvas import Canvas, Encoder, clean, to_256
from tareas.draw import big_text
from tareas.term import GLYPH_TABLES, detect_colors, detect_glyphs
from tareas.theme import THEMES, blend_palettes, make_palette, resolve_theme


@pytest.mark.parametrize("env, expected", [
    ({"TERM": "xterm-256color", "COLORTERM": "truecolor"}, "truecolor"),
    ({"TERM": "xterm-kitty"}, "truecolor"),
    ({"TERM": "xterm-256color"}, "256"),
    ({"TERM": "linux", "COLORTERM": "truecolor"}, "standard"),
    ({"TERM": "xterm"}, "standard"),
    ({}, "standard"),
])
def test_detect_colors(env, expected):
    assert detect_colors(env) == expected


def test_detect_glyphs():
    assert detect_glyphs({"TERM": "xterm", "LANG": "es_ES.UTF-8"}) == "full"
    assert detect_glyphs({"TERM": "linux", "LANG": "es_ES.UTF-8"}) == "tty"
    assert detect_glyphs({"TERM": "xterm", "LANG": "es_ES.ISO-8859-1"}) == "ascii"


def test_glyph_tables_are_one_to_one():
    for table in GLYPH_TABLES.values():
        assert all(len(v) == 1 for v in table.values())
    drawn = "─━│╭╮╰╯▏▎▍▌▋▊▉█▓▒░▀▄▁▂▃▅▆▇⣿●○◆▸▾▴✓✕…↓↑·¿¡°»áéíóúñÑ"
    assert drawn.translate(GLYPH_TABLES["ascii"]).isascii()


@pytest.mark.parametrize("content", ["{nope", "[]", '{"temas": 3, "intervalo": "x", "estilo": 5}', '{"intervalo": true}'])
def test_bad_config_gives_defaults(tmp_path, monkeypatch, content):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    config.config_path().parent.mkdir()
    config.config_path().write_text(content)
    assert config.load() == config.DEFAULTS


def test_config_round_trip_and_read_only(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    config.save({**config.DEFAULTS, "estilo": "neon"})
    assert json.loads(config.config_path().read_text())["estilo"] == "neon"
    monkeypatch.setenv("XDG_CONFIG_HOME", "/proc/nope")
    config.save(config.DEFAULTS)  # must not raise


def test_canvas_clips_everywhere():
    canvas = Canvas(5, 2)
    canvas.text(-2, 0, "abcdefghij", 1)
    canvas.text(0, 9, "x", 1)
    canvas.text(9, 0, "x", 1)
    canvas.fill(-5, -5, 50, 50)
    canvas.text(3, 1, "abcdef", 1)
    assert [len(r) for r in canvas.ch] == [5, 5]
    assert "".join(canvas.ch[1]) == "   ab"


def test_wide_and_control_characters_keep_the_grid():
    assert clean("a\x1b\n漢é") == "a???e?"


@pytest.mark.parametrize("colors", ["truecolor", "256", "standard"])
def test_strip_keeps_text_and_width(colors):
    canvas = Canvas(10, 1)
    canvas.text(1, 0, "ab", 0xFF0000)
    canvas.text(5, 0, "cd", 0x00FF00, 0x222222)
    strip = Encoder(colors).strip(canvas.ch[0], canvas.fg[0], [max(b, 0) for b in canvas.bg[0]])
    assert strip.text == " ab  cd   " and strip.cell_length == 10


def test_eight_colours_never_hide_text():
    for theme in THEMES:
        for style in ("essential", "neon", "console", "spectacular"):
            p = make_palette(theme, style)
            for back in (p.bg, p.panel, p.select, p.accent):
                for front in (p.text, p.dim, p.strong, p.accent, p.hot):
                    s = Encoder("standard")._style(front, back)
                    assert s.color.number != s.bgcolor.number


def test_themes():
    assert resolve_theme("Morado") == "purple" and resolve_theme("cyan") == "cyan" and resolve_theme("x") is None
    assert [resolve_theme(x) for x in ("3", "AMBAR", "Ámbar", "#F73", "0", "9", "#xyz")] == ["green", "amber", "amber", "#ff7733", None, None, None]
    a, b = make_palette("blue", "neon"), make_palette("red", "neon")
    assert blend_palettes(a, b, 0).accent == a.accent and blend_palettes(a, b, 1).accent == b.accent


def test_256_colours_keep_dark_tones_dark():
    assert to_256(0xFF0000) == 196 and to_256(0x000000) == 16
    assert to_256(0x1C1230) >= 232  # a dark purple becomes a dark grey, not bright blue


@pytest.mark.parametrize("colors", ["standard", "256", "truecolor"])
def test_large_digits_are_visible(colors):
    canvas = Canvas(4, 3)
    big_text(canvas, 0, 0, "8", [0xE8EAEE, 0xE8EAEE])
    for y in range(3):
        strip = Encoder(colors).strip(canvas.ch[y], canvas.fg[y], [max(b, 0) for b in canvas.bg[y]])
        assert all(seg.style.color.number != 0 for seg in strip if seg.text.strip())
