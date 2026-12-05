"""The visual styles, numbered in this order."""

from ..theme import fold
from .console import Console
from .essential import Essential
from .neon import Neon
from .spectacular import Spectacular

STYLES = {cls.id: cls for cls in (Essential, Neon, Console, Spectacular)}


def resolve_style(text: str) -> str | None:
    """Accept the number, the name shown on screen (with or without accents) or the internal id."""
    text = fold(text)
    if text.isdecimal():
        return list(STYLES)[int(text) - 1] if 1 <= int(text) <= len(STYLES) else None
    return next((name for name, cls in STYLES.items() if text in (name, fold(cls.name))), None)
