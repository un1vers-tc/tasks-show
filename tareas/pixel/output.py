"""Getting pixels to the terminal: detection, image protocols and fast coloured cells."""

from __future__ import annotations

import base64
import fcntl
import io
import os
import re
import select
import struct
import tempfile
import termios
import time
import tty
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..canvas import BOLD, SEE_THROUGH, Canvas, to_256
from ..term import GLYPH_TABLES

_MARK = f"tty-graphics-protocol-tareas-{os.getpid()}-"  # terminals only delete files with such a name
_UNDER = -1073741825  # below the text and below coloured cells, so dialogs cover the picture


@dataclass
class Graphics:
    """What this terminal can do. `kind` is "kitty", "sixel", "iterm" or "" (coloured blocks)."""

    kind: str = ""
    cell: tuple[int, int] = (10, 20)  # pixels
    files: bool = False  # images can be handed over as files instead of through the terminal


def _temp_dir() -> str:
    return "/dev/shm" if os.access("/dev/shm", os.W_OK) else tempfile.gettempdir()


def _temp_file(data: bytes) -> str:
    handle, path = tempfile.mkstemp(prefix=_MARK, dir=_temp_dir())
    with os.fdopen(handle, "wb") as file:
        file.write(data)
    return path


def clean_files() -> None:
    for path in Path(_temp_dir()).glob(_MARK + "*"):
        path.unlink(missing_ok=True)


def parse_replies(text: str, env=None) -> Graphics:
    """Understand the terminal's answers to the questions sent by `detect`."""
    env = os.environ if env is None else env
    found = Graphics()
    size = re.search(r"\x1b\[6;(\d+);(\d+)t", text)
    if size and int(size[1]) and int(size[2]):
        found.cell = int(size[2]), int(size[1])
    attributes = re.search(r"\x1b\[\?([\d;]+)c", text)
    if "\x1b_Gi=4211;OK" in text:
        found.kind, found.files = "kitty", "\x1b_Gi=4212;OK" in text
    elif env.get("TERM_PROGRAM") in ("iTerm.app", "WezTerm", "mintty") and not env.get("TMUX"):
        found.kind = "iterm"
    elif attributes and "4" in attributes[1].split(";")[1:]:
        found.kind = "sixel"
    return found


def detect(wanted: str = "auto") -> Graphics:
    """Ask the terminal itself. Every terminal answers the last question, so there is no long wait."""
    if wanted == "bloques" or os.environ.get("TERM") in ("linux", "dumb", None):
        return Graphics()
    text = ""
    try:
        fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except OSError:
        return Graphics()
    path = _temp_file(b"\0\0\0")
    try:
        before = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd, termios.TCSANOW)
            name = base64.standard_b64encode(path.encode()).decode()
            os.write(fd, (f"\x1b_Gi=4211,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\\x1b_Gi=4212,s=1,v=1,a=q,t=t,f=24;{name}\x1b\\"
                          "\x1b[16t\x1b[c").encode())
            end = time.monotonic() + 0.8
            while not re.search(r"\x1b\[\?[\d;]+c", text) and (left := end - time.monotonic()) > 0:
                if select.select([fd], [], [], left)[0]:
                    text += os.read(fd, 1024).decode("ascii", "replace")
        finally:
            termios.tcsetattr(fd, termios.TCSAFLUSH, before)
        found = parse_replies(text)
        if "\x1b[6;" not in text:
            rows, cols, width, height = struct.unpack("HHHH", fcntl.ioctl(fd, termios.TIOCGWINSZ, b"\0" * 8))
            if width and height and cols and rows:
                found.cell = width // cols, height // rows
    except (OSError, termios.error):
        return Graphics()
    finally:
        os.close(fd)
        Path(path).unlink(missing_ok=True)
    if wanted != "auto":
        found.kind = wanted
    return found


@lru_cache(maxsize=60000)
def _colors(fg: int, bg: int, indexed: bool) -> str:
    bold = "1" if fg & BOLD else "22"
    if indexed:
        back = "49" if bg < 0 else f"48;5;{to_256(bg)}"
        return f"\x1b[{bold};38;5;{to_256(fg & 0xFFFFFF)};{back}m"
    back = "49" if bg < 0 else f"48;2;{bg >> 16};{bg >> 8 & 255};{bg & 255}"
    return f"\x1b[{bold};38;2;{fg >> 16 & 255};{fg >> 8 & 255};{fg & 255};{back}m"


class Painter:
    """Builds the escape sequences for each frame."""

    def __init__(self, graphics: Graphics, colors: str, glyphs: str):
        self.graphics = graphics
        self.indexed = colors == "256"
        self.table = GLYPH_TABLES.get(glyphs)
        self.number = 0  # alternates between two images, so there is never a gap
        self.shown = False

    def cells(self, frame: Canvas, spans) -> str:
        """Changed cells, skipping the escape codes that would repeat."""
        out, indexed = [], self.indexed
        for y, x, w in spans:
            out.append(f"\x1b[{y + 1};{x + 1}H")
            last = None
            text, fgs, bgs = "".join(frame.ch[y][x : x + w]), frame.fg[y][x : x + w], frame.bg[y][x : x + w]
            if self.table:
                text = text.translate(self.table)
            for pair in zip(text, fgs, bgs):
                colors = pair[1:]
                if colors != last:
                    last = colors
                    out.append(_colors(*colors, indexed))
                out.append(pair[0])
        out.append("\x1b[0m")
        return "".join(out)

    def overlay(self, frame: Canvas, rows: int) -> str:
        """Dialogs on top of the picture, for protocols where a new image covers them."""
        spans = []
        for y in range(rows):
            row = frame.bg[y]
            x = 0
            while x < len(row):
                if row[x] == SEE_THROUGH:
                    x += 1
                    continue
                start = x
                while x < len(row) and row[x] != SEE_THROUGH:
                    x += 1
                spans.append((y, start, x - start))
        return self.cells(frame, spans) if spans else ""

    def image(self, picture, cols: int, rows: int) -> str:
        self.shown = True
        w, h = picture.size
        if self.graphics.kind == "kitty":
            old, self.number = self.number, self.number % 2 + 1
            head = f"a=T,f=24,s={w},v={h},i={4220 + self.number},p=1,c={cols},r={rows},z={_UNDER},C=1,q=2"
            data = picture.tobytes()
            if self.graphics.files:
                body = f"\x1b_G{head},t=t;{base64.standard_b64encode(_temp_file(data).encode()).decode()}\x1b\\"
            else:
                text = base64.standard_b64encode(zlib.compress(data, 1)).decode()
                parts = [text[i : i + 4096] for i in range(0, len(text), 4096)]
                # Only the first piece carries the description; "m=1" announces another piece.
                body = "".join(f"\x1b_G{head + ',o=z' if i == 0 else 'q=2'},m={int(i < len(parts) - 1)};{part}\x1b\\"
                               for i, part in enumerate(parts))
            drop = f"\x1b_Ga=d,d=I,i={4220 + old},q=2\x1b\\" if old else ""
            return f"\x1b[1;1H{body}{drop}"
        if self.graphics.kind == "iterm":
            file = io.BytesIO()
            picture.save(file, "JPEG", quality=88)
            text = base64.standard_b64encode(file.getvalue()).decode()
            return f"\x1b[1;1H\x1b]1337;File=inline=1;width={cols};height={rows};preserveAspectRatio=0:{text}\x07"
        return "\x1b[1;1H" + sixel(picture)

    def clear(self) -> str:
        """Remove the pictures (the other protocols disappear when text is written over them)."""
        if not self.shown:
            return ""
        self.shown, self.number = False, 0
        return "\x1b_Ga=d,d=I,i=4221,q=2\x1b\\\x1b_Ga=d,d=I,i=4222,q=2\x1b\\" if self.graphics.kind == "kitty" else ""


_REPEAT = re.compile(rb"(.)\1{3,}", re.DOTALL)
_BITS = [[bytes(1 << bit if i == color else 0 for i in range(256)) for bit in range(6)] for color in range(64)]


def sixel(picture) -> str:
    """Encode as sixel: six rows at a time, one pass per colour, using whole-row operations."""
    picture = picture.quantize(64, method=2, dither=0)
    w, h = picture.size
    palette = picture.getpalette()[:192]
    out = [f'\x1bP0;1;0q"1;1;{w};{h}'.encode()]
    for i in range(len(palette) // 3):
        out.append(b"#%d;2;%d;%d;%d" % (i, *(v * 100 // 255 for v in palette[i * 3 : i * 3 + 3])))
    data = picture.tobytes()
    base = int.from_bytes(b"\x3f" * w, "big")
    for top in range(0, h, 6):
        rows = [data[(top + i) * w : (top + i + 1) * w] for i in range(min(6, h - top))]
        for color in sorted(set(b"".join(rows))):
            total = base
            for row, table in zip(rows, _BITS[color]):
                total += int.from_bytes(row.translate(table), "big")
            line = total.to_bytes(w, "big").rstrip(b"?")
            out.append(b"#%d" % color + _REPEAT.sub(lambda m: b"!%d" % len(m[0]) + m[1], line) + b"$")
        out.append(b"-")
    return b"".join(out[:-1] + [b"\x1b\\"]).decode("ascii")
