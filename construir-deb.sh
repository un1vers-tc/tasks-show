#!/usr/bin/env bash
# Crea tareas.deb, que se instala con:  sudo apt install ./tareas.deb
# Incluye sus librerías, así que tampoco necesita internet.
#   ./construir-deb.sh [amd64|arm64]
set -eu

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ARCH=${1:-$(dpkg --print-architecture)}
case "$ARCH" in
    amd64) MACHINE=x86_64 ;;
    arm64) MACHINE=aarch64 ;;
    *) echo "Arquitectura no admitida: $ARCH" >&2; exit 1 ;;
esac
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$HERE/tareas/__init__.py")
ROOT=$(mktemp -d)
trap 'rm -rf -- "$ROOT"' EXIT
chmod 755 "$ROOT"

mkdir -p "$ROOT/DEBIAN" "$ROOT/usr/bin" "$ROOT/usr/lib" "$ROOT/usr/share/doc/tareas"
python3 "$HERE/packaging/unpack.py" "$HERE/vendor" "$ROOT/usr/lib/tareas" "$MACHINE"
cp -r "$HERE/tareas" "$ROOT/usr/lib/tareas/tareas"
find "$ROOT" -name __pycache__ -type d -prune -exec rm -rf -- {} +
cp "$HERE/README.md" "$ROOT/usr/share/doc/tareas/"
printf '#!/bin/sh\nexec /usr/bin/python3 -I /usr/lib/tareas/run.py "$@"\n' > "$ROOT/usr/bin/tasksshow"

cat > "$ROOT/DEBIAN/control" <<EOF
Package: tareas
Version: $VERSION
Architecture: $ARCH
Maintainer: tareas <tareas@localhost>
Depends: python3 (>= 3.10)
Recommends: python3-pil
Section: utils
Priority: optional
Installed-Size: $(du -sk "$ROOT/usr" | cut -f1)
Description: Gestor de tareas para terminal
 Muestra procesador, memoria, red y procesos en tiempo real,
 con cuatro estilos visuales y ocho temas de color.
EOF
cat > "$ROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
# Compile once, so it opens quickly for every user.
[ "$1" = configure ] && python3 -m compileall -q /usr/lib/tareas >/dev/null 2>&1
exit 0
EOF
cat > "$ROOT/DEBIAN/prerm" <<'EOF'
#!/bin/sh
find /usr/lib/tareas -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
exit 0
EOF
chmod -R u=rwX,go=rX "$ROOT"
chmod 755 "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/prerm" "$ROOT/usr/bin/tasksshow"

dpkg-deb --root-owner-group -b "$ROOT" "$HERE/tareas.deb" >/dev/null
echo "Creado tareas.deb ($(du -h "$HERE/tareas.deb" | cut -f1)). Instálalo con:  sudo apt install ./tareas.deb"
