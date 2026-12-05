"""Miga, the little creature that lives on the board: its sprites and its life."""

from __future__ import annotations

import math
import random
from functools import lru_cache

from PIL import Image

# o outline, c cream, s shade, t scarf, d scarf shade, e eye, w eye shine, p cheek, g glasses, l lens shine
_HEAD = ("..oo......oo..", ".occo....occo.", ".ocpo....opco.", ".occcooooccco.", "occcccccccccco")
_FACES = {
    "open": ("occewccccewcco", "occeeccccceeco".replace("ccccceeco", "cccceecco"), "ocppccooccppco"),
    "blink": ("occcccccccccco", "occeeccccceeco".replace("ccccceeco", "cccceecco"), "ocppccooccppco"),
    "cool": ("ogggggggggggg" + "o", "occglgccglgcco", "ocpgggccgggpco"),
}
_BODY = ("ottttttttttdto", ".odttttttttdo.", ".ocsccccccsdo.", ".occccccccsto.")
_FEET = {"stand": (".occoooooocco.", "..oo......oo.."), "a": (".occoooooooo..", "..oo.........."), "b": ("..oooooooocco.", "..........oo.."),
         "jump": ("..oooooooooo..", "..o.o....o.o..")}
_SLEEP = ("..............", "..............", "..............", "..............", "..............", "...oooo.......", "..occcco.oooo.", ".occcccoocccco",
          ".occcccccccpco", "occcccccccccco", "occcceecceecco", "ottttccppcccco", "odttttttttttto", ".oooooooooooo.")
_COLORS = {"o": (43, 26, 34), "c": (255, 241, 219), "s": (232, 205, 182), "t": (56, 201, 186), "d": (30, 140, 138), "e": (43, 26, 34),
           "w": (255, 255, 255), "p": (255, 160, 140), "g": (22, 20, 34), "l": (120, 230, 255)}


_MINI = (".c...c.", ".ccccc.", ".cecec.", ".ccpcc.", ".ttttt.", ".c...c.")  # for very small boards


@lru_cache(maxsize=64)
def sprite(face: str, feet: str, flip: bool, scale: int) -> Image.Image:
    rows = _SLEEP if face == "sleep" else _HEAD + _FACES[face] + _BODY + _FEET[feet]
    if not scale:
        rows, scale = (_MINI[2:] if face == "sleep" else _MINI), 1
    width = len(rows[0])
    image = Image.new("RGBA", (width, len(rows)))
    image.putdata([(*_COLORS[char], 255) if char != "." else (0, 0, 0, 0) for row in rows for char in row])
    if flip:
        image = image.transpose(Image.FLIP_LEFT_RIGHT)
    return image.resize((width * scale, len(rows) * scale), Image.NEAREST)


class Mascot:
    """Walks along the roads, climbs busy towers, sleeps when nothing happens."""

    def __init__(self, city):
        self.city = city
        self.lane = (city.gap - 1) / 2
        self.x = self.y = city.plots * city.pitch + self.lane  # the corner nearest to the viewer
        self.z = 0.0
        self.goal = (self.x, self.y)
        self.state = "walk"
        self.since = 0.0
        self.start = (self.x, self.y, 0.0)
        self.tower: int | None = None
        self.quiet = 0.0
        self.random = random.Random(7)

    def update(self, t: float, dt: float, cpu: float) -> None:
        self.quiet = self.quiet + dt if cpu < 0.05 else 0.0
        age = t - self.since
        if self.state == "sleep":
            if cpu > 0.1:
                self._enter("walk", t)
        elif self.state == "jump":
            part = min(1.0, age / 0.7)
            x, y, z = self._landing()
            sx, sy, sz = self.start
            self.x, self.y = sx + (x - sx) * part, sy + (y - sy) * part
            self.z = sz + (z - sz) * part + math.sin(part * math.pi) * (2.5 + abs(z - sz) * 0.3)
            if part >= 1:
                self._enter("top" if self.tower is not None else "walk", t)
        elif self.state == "top":
            self.z = self._landing()[2]
            if age > 5:
                self.tower = None
                self._enter("jump", t)
        else:
            self.z = 0.0
            gx, gy = self.goal
            step, dx, dy = dt * 1.7, gx - self.x, gy - self.y
            if abs(dx) + abs(dy) <= step:
                self.x, self.y = gx, gy
                self._choose(t, age)
            else:
                self.x += max(-step, min(step, dx))
                self.y += max(-step, min(step, dy))

    def _enter(self, state: str, t: float) -> None:
        self.state, self.since, self.start = state, t, (self.x, self.y, self.z)

    def _landing(self) -> tuple[float, float, float]:
        if self.tower is None:
            return (*self.goal, 0.0)
        x, y = self.city.centers[self.tower]
        return x, y, self.city.roof(x, y)

    def _choose(self, t: float, age: float) -> None:
        """At a crossing: sleep, climb the busiest tower nearby, or keep walking."""
        if self.quiet > 12:
            self._enter("sleep", t)
            return
        near = [i for i, (x, y) in enumerate(self.city.centers) if abs(x - self.x) + abs(y - self.y) < self.city.pitch * 1.6]
        busiest = max(near, key=lambda i: self.city.loads[i], default=None)
        if age > 6 and busiest is not None and self.city.loads[busiest] > 0.3:
            self.tower = busiest
            self._enter("jump", t)
            return
        # It strolls around the outer road, on the sides that the camera can see.
        low, high, pitch = self.lane, self.city.plots * self.city.pitch + self.lane, self.city.pitch
        options = [(self.x + dx, self.y + dy) for dx, dy in ((pitch, 0), (-pitch, 0), (0, pitch), (0, -pitch))]
        options = [o for o in options if low <= o[0] <= high and low <= o[1] <= high and (o[0] in (low, high) or o[1] in (low, high))]
        seen = [o for o in options if self.city.depth(o[0] - self.city.middle, o[1] - self.city.middle) > pitch * 0.4]
        self.goal = self.random.choice(seen) if seen else max(options, key=lambda o: self.city.depth(*o))

    def image(self, t: float, cpu: float, flip: bool, scale: int) -> Image.Image:
        if self.state == "sleep":
            return sprite("sleep", "", flip, scale)
        face = "cool" if cpu > 0.7 else "blink" if t % 3.7 < 0.15 else "open"
        feet = "jump" if self.state == "jump" else "stand" if self.state == "top" else "ab"[int(t * 6) % 2]
        return sprite(face, feet, flip, scale)
