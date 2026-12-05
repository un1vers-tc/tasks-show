"""Interface state that does not depend on the style: list order, filter, selection, modes."""

from __future__ import annotations

import os

from .data import Process

SORTS = ("cpu", "mem", "pid", "name")
SORT_NAMES = {"cpu": "CPU", "mem": "memoria", "pid": "PID", "name": "nombre"}


class ProcessList:
    """The visible processes. The selection follows its process when the order changes."""

    def __init__(self):
        self.sort = "cpu"
        self.reverse = False
        self.only_mine = False
        self.filter = ""
        self.rows: list[Process] = []
        self.index = 0
        self.offset = 0
        self.page = 10  # rows on screen, set by the table when it is drawn
        self._uid = os.getuid()
        self._pinned: int | None = None

    def refresh(self, processes: list[Process]) -> None:
        rows = processes
        if self.only_mine:
            rows = [p for p in rows if p.uid == self._uid]
        if self.filter:
            text = self.filter.lower()
            rows = [p for p in rows if text in p.command.lower() or text in p.name.lower()
                    or text in p.user.lower() or text == str(p.pid)]
        if self.sort == "name":
            rows = sorted(rows, key=lambda p: (p.name.lower(), p.pid), reverse=self.reverse)
        elif self.sort == "pid":
            rows = sorted(rows, key=lambda p: p.pid, reverse=self.reverse)
        else:
            field = self.sort
            rows = sorted(rows, key=lambda p: (getattr(p, field), p.rss), reverse=not self.reverse)
        self.rows = rows
        # Until the user moves, stay on the first row; afterwards follow the chosen process.
        if self._pinned is not None:
            self.index = next((i for i, p in enumerate(rows) if p.pid == self._pinned), self.index)
        self._clamp()

    @property
    def selected(self) -> Process | None:
        return self.rows[self.index] if self.rows else None

    def move(self, delta: int) -> None:
        self.go(self.index + delta)

    def go(self, index: int) -> None:
        self.index = index
        self._clamp()
        self._pinned = self.selected.pid if self.selected and self.index else None

    def _clamp(self) -> None:
        self.index = max(0, min(self.index, len(self.rows) - 1))
        self.scroll()

    def scroll(self) -> None:
        """Keep the selection on screen."""
        self.offset = max(self.index - self.page + 1, min(self.offset, self.index))
        self.offset = max(0, min(self.offset, len(self.rows) - self.page))
