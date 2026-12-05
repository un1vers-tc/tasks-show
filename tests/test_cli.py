import pytest

from tareas.cli import main


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("TEXTUAL_COLOR_SYSTEM", "auto")  # main() changes it; this restores it


def run(capsys, *args):
    with pytest.raises(SystemExit):
        main(list(args))
    return "".join(capsys.readouterr())


def test_help_is_in_english_and_spanish(capsys):
    text = run(capsys, "--help")
    assert "Usage: tasksshow [options]" in text and "Uso: tasksshow [opciones]" in text
    for option in ("--version", "--estilo", "--tema", "--sin-intro", "--sin-animaciones", "--ascii", "--color", "--graficos", "--fps", "--prueba"):
        assert text.count(f"\n  {option}") == 2
    assert text == run(capsys, "-h") == run(capsys, "--ayuda")


@pytest.mark.parametrize("args", [["--color", "x"], ["--nada"], ["--prueba", "x"], ["--estilo"], ["--estilo", "x"], ["--tema", "x"]])
def test_wrong_options_are_explained_in_spanish(capsys, args):
    assert run(capsys, *args).startswith(("Opción no válida", "Estilo desconocido", "Tema desconocido"))
