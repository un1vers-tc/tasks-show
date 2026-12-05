import pytest

from tareas.canvas import Canvas
from tareas.fx import easing, text, transitions
from tareas.fx.particles import Particles
from tareas.fx.shaders import Rain, plasma_row


@pytest.mark.parametrize("name", ["linear", "in_out", "out_cubic", "elastic", "bounce"])
def test_easings_start_at_0_and_end_at_1(name):
    ease = getattr(easing, name)
    assert ease(0) == pytest.approx(0, abs=1e-3) and ease(1) == pytest.approx(1, abs=1e-3)


def test_springs_do_not_depend_on_fps():
    slow, fast = easing.Springs(), easing.Springs()
    for springs, fps in ((slow, 10), (fast, 60)):
        springs.set("x", 100)
        for _ in range(int(fps * 0.3)):
            springs.update(1 / fps)
    assert slow["x"] == pytest.approx(fast["x"], abs=0.5)
    for _ in range(60):
        fast.update(1 / 30)
    assert fast["x"] == 100 and fast.update(1 / 30) == set()


def test_plasma_and_rain_stay_in_range():
    for t in range(0, 500, 7):
        for y in range(10):
            assert all(0 <= v <= 63 for v in plasma_row(200, y, t * 0.37))
    assert all(0 <= y < 24 and 0 < b <= 1 for t in range(50) for _, y, _, b in Rain(80, 24).cells(t))


def test_text_effects_end_as_the_text():
    assert text.typewriter("hola", 9) == text.decrypt("hola", 1) == "hola"
    assert all(len(text.decrypt("hola mundo", t / 10)) == 10 for t in range(11))


def test_particles_die():
    particles = Particles()
    particles.burst(5, 5, 500)
    assert len(particles.items) == particles.limit
    for _ in range(40):
        particles.update(0.05)
    assert not particles.items


@pytest.mark.parametrize("effect", [transitions.fade, transitions.wipe, transitions.glitch])
def test_transitions_keep_the_grid_and_finish_clean(effect):
    edge = [1, 2, 3, 4, 5, 6]
    for step in range(11):
        new, old = Canvas(30, 8), Canvas(30, 8)
        for canvas, char in ((new, "n"), (old, "o")):
            for y in range(8):
                canvas.text(0, y, char * 30, 5, 6)
        effect(new, old, step / 10, 0, edge)
        assert all(len(r) == 30 for rows in (new.ch, new.fg, new.bg) for r in rows)
    assert "o" not in "".join(map("".join, new.ch))


@pytest.mark.parametrize("effect", [transitions.reveal_fade, transitions.reveal_build, transitions.reveal_type])
def test_reveals_keep_the_grid(effect):
    for step in range(11):
        canvas = Canvas(30, 8)
        canvas.fill(0, 0, 30, 8, 5)
        effect(canvas, (4, 2, 26, 6), step / 10, 0, [1, 2, 3, 4, 5, 6])
        assert all(len(r) == 30 for rows in (canvas.ch, canvas.fg, canvas.bg) for r in rows)
