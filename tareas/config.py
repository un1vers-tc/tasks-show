"""User preferences, stored in ~/.config/tareas/config.json."""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULTS = {"estilo": "essential", "temas": {}, "intervalo": 1.0, "animaciones": True}


def config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "tareas" / "config.json"


def load() -> dict:
    """Read the config. Anything missing, corrupt or of the wrong type falls back to defaults."""
    data = {**DEFAULTS, "temas": {}}
    try:
        stored = json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return data
    if not isinstance(stored, dict):
        return data
    if isinstance(stored.get("estilo"), str):
        data["estilo"] = stored["estilo"]
    if isinstance(stored.get("temas"), dict):
        data["temas"] = {str(k): str(v) for k, v in stored["temas"].items()}
    interval = stored.get("intervalo")
    if isinstance(interval, (int, float)) and not isinstance(interval, bool) and 0.5 <= interval <= 5:
        data["intervalo"] = float(interval)
    if isinstance(stored.get("animaciones"), bool):
        data["animaciones"] = stored["animaciones"]
    return data


def save(data: dict) -> None:
    """Write atomically. A read-only home must never stop the app."""
    path = config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(f".{os.getpid()}.tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(path)
    except OSError:
        pass
