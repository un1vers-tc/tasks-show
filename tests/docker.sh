#!/usr/bin/env bash
# Tests the installation on every supported distribution. Needs Docker.
#   tests/docker.sh [image...]
set -u

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
IMAGES=("$@")
[ $# = 0 ] && IMAGES=(debian:12 debian:13 ubuntu:22.04 ubuntu:24.04 linuxmintd/mint22-amd64)
FAILED=0

# Opens the app in every style inside a real pseudo-terminal, for a few seconds each.
read -r -d '' TRY <<'EOF'
try() {
    for style in esencial neon consola espectacular; do
        out=$(TERM=xterm-256color COLORTERM=truecolor script -qec "stty cols 100 rows 30; $1 --estilo $style --prueba 4" /dev/null </dev/null 2>&1)
        case "$out" in *"Prueba correcta"*) ;; *) echo "FALLO en $style"; echo "$out" | tail -n 5; exit 1 ;; esac
    done
}
EOF

check() { # name, docker options..., -- command
    local name=$1 image=$2 script=$3; shift 3
    if out=$(docker run --rm -v "$HERE:/src:ro" "$@" "$image" bash -c "$TRY
set -e
$script" 2>&1); then
        printf '  bien   %s\n' "$name"
    else
        printf '  FALLO  %s\n%s\n' "$name" "$(tail -n 15 <<<"$out")"; FAILED=1
    fi
}

for image in "${IMAGES[@]}"; do
    echo "$image"
    check "root, instala con apt" "$image" 'cp -r /src /tmp/t; cd /tmp/t; ./install.sh; grep -q local/bin ~/.bashrc; try ~/.local/bin/tasksshow'

    check "sin vendor/, desde internet" "$image" 'cp -r /src /tmp/t; cd /tmp/t; rm vendor/*; ./install.sh; try ~/.local/bin/tasksshow'

    # The same system with Python but without python3-venv, for a normal user with no sudo.
    base="tareas-test:$(tr -c 'a-z0-9\n' - <<<"$image")"
    docker build -q -t "$base" - >/dev/null <<EOF || { echo "  FALLO  no se pudo preparar la imagen"; FAILED=1; continue; }
FROM $image
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends python3 >/dev/null && useradd -m alumno
EOF
    user='cp -r /src ~/t; cd ~/t; '
    check "usuario sin sudo ni internet" "$base" "$user ./install.sh; try ~/.local/bin/tasksshow; ./uninstall.sh --todo; test ! -e ~/.local/share/tasksshow; test ! -e ~/.local/bin/tasksshow; ! grep -q tareas ~/.bashrc" --network none --user alumno -e HOME=/home/alumno
    check "sin venv: carpeta propia" "$base" "$user rm vendor/pip-*; ./install.sh --sin-sudo; test -d ~/.local/share/tasksshow/lib; try ~/.local/bin/tasksshow" --network none --user alumno -e HOME=/home/alumno
    check "paquete .deb sin internet" "$base" 'apt-get install -y /src/tareas.deb; try tasksshow; apt-get remove -y tareas; test ! -e /usr/lib/tareas' --network none
    docker rmi -f "$base" >/dev/null
done
exit $FAILED
