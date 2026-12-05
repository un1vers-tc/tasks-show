#!/usr/bin/env bash
# Descarga en vendor/ todo lo necesario para instalar sin internet (PC y ARM de 64 bits).
set -eu

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
NEW=$(mktemp -d)
trap 'rm -rf -- "$NEW"' EXIT

# Any pip will do: the system's, the one installed with tareas, or the copy in vendor/.
WHEEL=$(ls "$HERE"/vendor/pip-*.whl 2>/dev/null | tail -n 1 || true)
if python3 -m pip --version >/dev/null 2>&1; then
    PIP=(python3 -m pip)
elif "$HOME/.local/share/tasksshow/venv/bin/python" -m pip --version >/dev/null 2>&1; then
    PIP=("$HOME/.local/share/tasksshow/venv/bin/python" -m pip)
elif [ -n "$WHEEL" ]; then
    PIP=(python3 "$WHEEL/pip")
else
    echo "Hace falta pip:  sudo apt install python3-pip" >&2
    exit 1
fi

for machine in x86_64 aarch64; do
    echo "Descargando para $machine..."
    # Python 3.10 is the oldest supported version, so these work on every later one too.
    "${PIP[@]}" download -q --disable-pip-version-check --only-binary=:all: --python-version 3.10 \
        --platform "manylinux2014_$machine" --platform "manylinux_2_28_$machine" \
        -d "$NEW" pip "textual>=8,<9" "psutil>=5.9"
done

# Pillow (estilo Espectacular) needs one file per Python version. ARM computers get it from the internet.
for python in 3.10 3.11 3.12 3.13 3.14; do
    "${PIP[@]}" download -q --disable-pip-version-check --no-deps --only-binary=:all: --python-version "$python" \
        --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 --platform manylinux_2_27_x86_64 -d "$NEW" "pillow>=9.4"
done

mkdir -p "$HERE/vendor"
rm -f -- "$HERE"/vendor/*.whl
cp "$NEW"/*.whl "$HERE/vendor/"
echo "Listo: $(ls "$HERE"/vendor/*.whl | wc -l) archivos, $(du -sh "$HERE/vendor" | cut -f1). Copia la carpeta completa a un USB."
