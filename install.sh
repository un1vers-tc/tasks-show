#!/usr/bin/env bash
# Instala "tareas" para el usuario actual. No necesita internet si existe la carpeta vendor/.
#   ./install.sh              instalación normal
#   ./install.sh --sin-sudo   no intenta usar apt ni pide contraseña
set -u

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
APP="$HOME/.local/share/tasksshow"
BIN="$HOME/.local/bin"
LAUNCHER="$BIN/tasksshow"
VENDOR="$HERE/vendor"
REQUIREMENTS=("textual>=8,<9" "psutil>=5.9")
USE_APT=1
[ "${1:-}" = "--sin-sudo" ] && USE_APT=0

say()  { printf '  %s\n' "$*"; }
fail() { printf '\nNo se ha podido instalar: %s\n' "$1" >&2; shift; printf '  %s\n' "$@" >&2; exit 1; }

# Runs apt as root: directly, or with sudo if this user is allowed to use it.
apt_install() {
    [ "$USE_APT" = 1 ] && command -v apt-get >/dev/null || return 1
    local run=()
    if [ "$(id -u)" != 0 ]; then
        command -v sudo >/dev/null || return 1
        if ! sudo -n true 2>/dev/null; then
            # Only ask for a password when there is someone to type it and they may use sudo.
            [ -t 0 ] && id -nG | grep -qwE 'sudo|admin|wheel' || return 1
            say "Hace falta instalar $* con apt. Se pedirá tu contraseña (Ctrl+D para seguir sin ella)."
        fi
        run=(sudo)
    fi
    "${run[@]}" apt-get update -qq >/dev/null 2>&1
    "${run[@]}" env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" >/dev/null 2>&1
}

echo "Instalando tareas..."

# 1. Python -----------------------------------------------------------------------------
command -v python3 >/dev/null || apt_install python3 python3-venv ||
    fail "no está Python 3." "Pide al administrador:  sudo apt install python3 python3-venv"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' ||
    fail "hace falta Python 3.10 o posterior y tienes $(python3 -V 2>&1)." "Debian 12, Ubuntu 22.04 y versiones posteriores ya lo incluyen."

if ! python3 -c 'import ensurepip, venv' 2>/dev/null; then
    apt_install python3-venv && say "python3-venv instalado." || say "Sin python3-venv: se usará la copia de pip incluida."
fi

# 2. Libraries, each way falling back to the next -------------------------------------------
PIP_WHEEL=$(ls "$VENDOR"/pip-*.whl 2>/dev/null | tail -n 1)
PY="$APP/venv/bin/python"
mkdir -p "$APP" "$BIN" || fail "no se puede escribir en $HOME/.local."

make_venv() {
    python3 -m venv --clear "$APP/venv" >/dev/null 2>&1 && "$PY" -m pip --version >/dev/null 2>&1 && return 0
    # Without ensurepip: a bare environment, plus pip from its own wheel.
    [ -n "$PIP_WHEEL" ] && python3 -m venv --clear --without-pip "$APP/venv" >/dev/null 2>&1 &&
        "$PY" "$PIP_WHEEL/pip" install -q --no-index --find-links "$VENDOR" pip >/dev/null 2>&1
}

install_libraries() {
    if ls "$VENDOR"/textual-*.whl >/dev/null 2>&1 &&
        "$PY" -m pip install -q --disable-pip-version-check --no-index --find-links "$VENDOR" "${REQUIREMENTS[@]}" 2>/dev/null; then
        say "Librerías instaladas desde vendor/ (sin internet)."
        return 0
    fi
    "$PY" -m pip install -q --disable-pip-version-check "${REQUIREMENTS[@]}" && say "Librerías descargadas de internet."
}

# Last resort: unpack the wheels into a private folder. It touches nothing of the system.
unpack_libraries() {
    ls "$VENDOR"/textual-*.whl >/dev/null 2>&1 || return 1
    python3 "$HERE/packaging/unpack.py" "$VENDOR" "$APP/lib" && say "Librerías copiadas a una carpeta propia."
}

# Pillow draws the Espectacular style. Without it everything else still works.
install_pillow() {
    "$PY" -m pip install -q --disable-pip-version-check --no-index --find-links "$VENDOR" "pillow>=9" 2>/dev/null ||
        "$PY" -m pip install -q --disable-pip-version-check --only-binary=:all: --retries 0 --timeout 8 "pillow>=9" 2>/dev/null ||
        say "Sin Pillow: el estilo Espectacular no estará disponible."
}

if make_venv && install_libraries; then
    install_pillow
    SITE=$("$PY" -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    RUN="\"$PY\" -I -m tareas"
elif unpack_libraries; then
    SITE="$APP/lib"
    RUN="python3 -I \"$APP/lib/run.py\""
else
    fail "faltan las librerías y no hay forma de conseguirlas aquí." \
        "Opción 1: en un equipo con internet ejecuta ./descargar-vendor.sh y copia la carpeta completa." \
        "Opción 2: pide al administrador:  sudo apt install python3-venv"
fi

# 3. Program and launcher ------------------------------------------------------------------
rm -rf -- "${SITE:?}/tareas"
cp -r "$HERE/tareas" "$SITE/tareas" || fail "no se puede copiar el programa a $SITE."
if [ -e "$LAUNCHER" ] && ! grep -q "lanzador de tareas" "$LAUNCHER" 2>/dev/null; then
    fail "ya existe otro programa en $LAUNCHER." "Cámbiale el nombre y vuelve a ejecutar ./install.sh"
fi
printf '#!/bin/sh\n# lanzador de tareas\nexec %s "$@"\n' "$RUN" > "$LAUNCHER" && chmod +x "$LAUNCHER"
"$LAUNCHER" --version >/dev/null || fail "el programa no arranca." "Ejecuta $LAUNCHER --version para ver el error."

# 4. PATH ----------------------------------------------------------------------------------
add_path() {
    grep -q '\.local/bin' "$1" 2>/dev/null ||
        printf '\n# Añadido por tareas\ncase ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac\n' >> "$1"
}
add_path "$HOME/.bashrc"
if [ -e "$HOME/.zshrc" ] || command -v zsh >/dev/null; then add_path "$HOME/.zshrc"; fi

echo
case ":$PATH:" in
    *":$BIN:"*) echo "Listo. Escribe:  tasksshow" ;;
    *) echo "Listo. Cierra y vuelve a abrir el terminal, y escribe:  tasksshow" ;;
esac
