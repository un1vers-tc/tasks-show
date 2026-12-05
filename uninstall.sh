#!/usr/bin/env bash
# Desinstala "tareas" del usuario actual.
#   ./uninstall.sh          conserva tus preferencias
#   ./uninstall.sh --todo   borra también las preferencias
set -u

LAUNCHER="$HOME/.local/bin/tasksshow"
if grep -q "lanzador de tareas" "$LAUNCHER" 2>/dev/null; then rm -f -- "$LAUNCHER"; fi
rm -rf -- "${HOME:?}/.local/share/tasksshow"

# Remove only the two lines that install.sh added.
for file in "$HOME/.bashrc" "$HOME/.zshrc"; do
    if grep -q '^# Añadido por tareas$' "$file" 2>/dev/null; then
        sed -i --follow-symlinks '/^# Añadido por tareas$/,+1d' "$file"
    fi
done

if [ "${1:-}" = "--todo" ]; then
    rm -rf -- "${XDG_CONFIG_HOME:-$HOME/.config}/tareas"
    echo "tareas y sus preferencias se han eliminado."
else
    echo "tareas se ha eliminado. Para borrar también tus preferencias: ./uninstall.sh --todo"
fi
