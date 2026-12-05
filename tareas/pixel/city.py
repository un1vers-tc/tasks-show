"""The voxel city: an isometric board rendered with Pillow.

Every cube is a small pre-drawn sprite. Sprites depend only on the camera angle and the colour, so a
frame is mostly fast pasting from back to front, skipping the cubes hidden behind others.
"""

from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from ..theme import Palette, mix
from .mascot import Mascot

SHADES = 28  # steps in the heat ramp
TILT = 0.5  # how flat the ground looks
RISE = 0.80  # height of a cube relative to its width
LEVELS = 9  # cubes in a tower at full load
BUILD = 2.6  # seconds the board takes to assemble
TURN = 1.1  # seconds of a 90° camera turn


def rgb(color: int) -> tuple[int, int, int]:
    return color >> 16 & 255, color >> 8 & 255, color & 255


def noise(x: int, y: int, seed: int = 0) -> float:
    value = (x * 374761393 + y * 668265263 + seed * 982451653) & 0xFFFFFFFF
    value = (value ^ value >> 13) * 1274126177 & 0xFFFFFFFF
    return (value ^ value >> 16) % 1000 / 1000


def pop(t: float) -> float:
    """0..1 with a small overshoot: how a cube appears."""
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    t -= 1
    return 1 + 2.7 * t * t * t + 1.7 * t * t


class City:
    def __init__(self, cores: int, detail: bool):
        towers = max(1, min(64, cores))
        self.foot = 3 if detail and towers <= 24 else 2 if detail else 1
        self.gap = 2 if self.foot > 1 and towers <= 24 else 1  # street width
        self.levels = LEVELS if detail else 5.5
        self.pitch = self.foot + self.gap
        self.plots = max(4, math.ceil(math.sqrt(towers + 9)))
        self.side = self.plots * self.pitch + self.gap
        self.middle = (self.side - 1) / 2
        self._cos = self._sin = math.sqrt(0.5)
        self.towers = towers
        self.loads = [0.0] * towers
        self.heights = [1.0] * towers
        self.tops: dict[tuple[int, int], float] = {}
        self.centers: list[tuple[float, float]] = []
        self.columns: dict[tuple[int, int], tuple[str, int, float]] = {}  # cell: kind, tower, height offset
        self._plan()
        self.ram = self.disk = self.down = self.up = self.cpu = 0.0
        self.turn = 0  # camera position, in quarter turns
        self._turning: tuple[float, float] | None = None
        self.travel = 0.0
        self.mascot = Mascot(self)
        self._sprites: dict = {}
        self._key = None
        self._floor: tuple | None = None
        self._sky: tuple | None = None
        self.size = 10.0

    # --- The plan of the city -----------------------------------------------------------------------

    def _plan(self) -> None:
        n, pitch, foot = self.plots, self.pitch, self.foot
        # Two big blocks at opposite corners: memory and disk. Each takes 2x2 plots.
        gap = self.gap
        self.blocks = {"ram": (gap, (n - 2) * pitch + gap), "disk": ((n - 2) * pitch + gap, gap)}
        taken = {(px, n - 1 - py) for px in (0, 1) for py in (0, 1)} | {(n - 1 - px, py) for px in (0, 1) for py in (0, 1)}
        middle = (n - 1) / 2
        free = sorted((p for p in ((x, y) for x in range(n) for y in range(n)) if p not in taken),
                      key=lambda p: (max(abs(p[0] - middle), abs(p[1] - middle)), p[0] + p[1], p[0]))
        for i, (px, py) in enumerate(free):
            x0, y0 = px * pitch + gap, py * pitch + gap
            if i < self.towers:
                self.centers.append((x0 + (foot - 1) / 2, y0 + (foot - 1) / 2))
            for dx in range(foot):
                for dy in range(foot):
                    cell = x0 + dx, y0 + dy
                    if i >= self.towers:  # a small park
                        if noise(*cell, 3) > 0.45:
                            self.columns[cell] = "park", 0, 1 + round(noise(*cell, 4))
                        continue
                    corner = foot == 3 and dx != 1 and dy != 1
                    core = foot == 3 and dx == dy == 1
                    self.columns[cell] = "core", i, (noise(*cell) - 0.5) * 0.9 + (0.9 if core else -0.9 if corner else 0)
        span = self.span = 2 * foot + gap
        for name, (x0, y0) in self.blocks.items():
            half = (span - 1) / 2
            for dx in range(span):
                for dy in range(span):
                    if name == "disk" and math.hypot(dx - half, dy - half) <= half + (0.45 if foot > 1 else 0.25):
                        self.columns[x0 + dx, y0 + dy] = "disk", 0, 0.0
                    elif name == "ram" and (foot == 1 or (0 < dx < span - 1 and 0 < dy < span - 1)):
                        self.columns[x0 + dx, y0 + dy] = "ram", 0, 0.0
        x0, y0 = self.blocks["disk"]
        half = (span - 1) / 2
        self.rim = {c for c, (kind, *_r) in self.columns.items() if kind == "disk" and math.hypot(c[0] - x0 - half, c[1] - y0 - half) > half - 0.9}
        self.tall = 4 if foot == 1 else 7  # height of both blocks, in cubes

    def roof(self, x: float, y: float) -> float:
        return self.tops.get((round(x), round(y)), 0.0)

    # --- Time --------------------------------------------------------------------------------------------

    def rotate(self, t: float) -> None:
        if self._turning is None:
            self._turning = (t, self.turn)
            self.turn += 1

    def angle(self, t: float) -> float:
        quarter = float(self.turn)
        if self._turning:
            part = (t - self._turning[0]) / TURN
            if part >= 1:
                self._turning = None
            else:
                part = part * part * part * (part * (part * 6 - 15) + 10)
                quarter = self._turning[1] + part
        return math.pi / 4 + quarter % 4 * math.pi / 2

    def update(self, t: float, dt: float, loads: list[float], ram: float, disk: float, down: float, up: float) -> None:
        """Feed the current values (0..1). Towers glide towards their height."""
        n = self.towers
        if len(loads) > n:
            loads = [sum(part) / len(part) for part in (loads[i * len(loads) // n : (i + 1) * len(loads) // n] for i in range(n))]
        keep = math.exp(-dt / 0.45)
        for i in range(n):
            load = loads[i] if i < len(loads) else 0.0
            self.loads[i] = load
            target = 1.3 + (self.levels - 1.3) * load**0.8 + math.sin(t * 0.7 + i * 1.7) * 0.18
            self.heights[i] = target + (self.heights[i] - target) * keep
        self.cpu = sum(self.loads) / n
        self.ram, self.disk, self.down, self.up = ram, disk, down, up
        self.travel += dt * (1.2 + 5 * max(down, up))
        self.mascot.update(t, dt, self.cpu)

    # --- Sprites --------------------------------------------------------------------------------------------

    def _palette(self, p: Palette) -> None:
        """Warm shaded ramp from embers to white heat, built from the theme's accent."""
        night = mix(0x0B0709, p.accent, 0.035)
        ember = mix(mix(night, p.accent, 0.30), 0x3A0A1E, 0.25)
        stops = [ember, mix(ember, p.accent, 0.42), mix(night, p.accent, 0.84), p.accent, mix(p.accent, p.hot, 0.38), mix(p.accent, p.hot, 0.85)]
        self.night = night
        self.ramp = []
        for i in range(SHADES):
            position = i / (SHADES - 1) * (len(stops) - 1)
            k = min(int(position), len(stops) - 2)
            self.ramp.append(mix(stops[k], stops[k + 1], round(position - k, 3)))
        self.cool = mix(p.accent, 0x2FD6C4, 0.82)
        self.tones = {
            "plot": mix(night, p.accent, 0.17), "plot2": mix(night, p.accent, 0.21), "road": mix(night, p.accent, 0.085),
            "line": mix(night, p.accent, 0.42), "park": mix(night, self.cool, 0.46), "park2": mix(night, self.cool, 0.62),
            "up": mix(p.hot, 0xFFFFFF, 0.4), "down": self.cool, "empty": mix(night, p.accent, 0.24), "band": mix(night, p.accent, 0.28),
        }

    def cube(self, color, scale: int = 8, rise: float = RISE) -> tuple[Image.Image, int, int]:
        """Sprite of a cube and the offset from the centre of its base. `scale` is in eighths."""
        key = color, scale, rise
        found = self._sprites.get(key)
        if found:
            return found
        base = self.ramp[color] if isinstance(color, int) else self.tones[color]
        size = self.size * scale / 8
        tall = self.size * rise * scale / 8
        x, y, over = self._cos * size / 2, self._sin * size / 2, 3
        # Corners of the base square, clockwise on screen.
        corners = [((a * x - b * y), (a * y + b * x) * TILT) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        half = max(abs(c[0]) for c in corners) + 0.5
        deep = max(abs(c[1]) for c in corners) + 0.5
        w, h = math.ceil(half * 2) + 1, math.ceil(deep * 2 + tall) + 1
        cx, cy = w / 2, h - deep - 0.5
        image = Image.new("RGBA", (w * over, h * over), (*rgb(base), 0))
        draw = ImageDraw.Draw(image)
        big = [((cx + a * 1.03) * over, (cy + b * 1.03) * over) for a, b in corners]
        lift = tall * over
        shadow = mix(self.night, 0x2A0820, 0.5)
        warm = mix(base, self.ramp[SHADES * 5 // 9], color / SHADES * 0.6) if isinstance(color, int) else base
        for i in range(4):
            a, b = big[i], big[(i + 1) % 4]
            facing = (a[0] - b[0]) / (2 * half * over)  # the bottom edges run right to left
            if facing <= 0.01:
                continue
            slope = ((a[1] + b[1]) / 2 / over - cy) and (a[0] + b[0]) / 2 / over - cx
            side = slope / half  # left faces are lit, right faces are in shade
            face = mix(warm, shadow, round(0.40 + side * 0.44, 3))
            draw.polygon([a, b, (b[0], b[1] - lift), (a[0], a[1] - lift)], fill=(*rgb(face), 255))
            if size > 7:  # ambient occlusion towards the cube below
                low = lift * 0.2
                draw.polygon([a, b, (b[0], b[1] - low), (a[0], a[1] - low)], fill=(*rgb(mix(face, shadow, 0.34)), 255))
                seam = (*rgb(mix(face, shadow, 0.42)), 255)
                for q in (a, b):
                    draw.line([q, (q[0], q[1] - lift)], fill=seam, width=max(2, round(size * 0.12)))
        top = [(a, b - lift) for a, b in big]
        light = mix(base, 0xFFFFFF, 0.10)
        draw.polygon(top, fill=(*rgb(light), 255))
        if size > 7:  # a lit rim makes the edges read as bevelled
            rim = (*rgb(mix(base, 0xFFFFFF, 0.36)), 255)
            order = sorted(range(4), key=lambda i: top[i][1] + top[(i + 1) % 4][1])
            for i in order[2:]:
                draw.line([top[i], top[(i + 1) % 4]], fill=rim, width=max(2, round(size * 0.10)))
        image = image.resize((w, h), Image.BOX)
        self._sprites[key] = found = image, round(w / 2), round(cy)
        return found

    # --- Drawing --------------------------------------------------------------------------------------------

    def point(self, x: float, y: float, z: float = 0.0) -> tuple[float, float]:
        """Screen position of a place on the board."""
        x, y = x - self.middle, y - self.middle
        return (self._ox + (x * self._cos - y * self._sin) * self.size,
                self._oy + ((x * self._sin + y * self._cos) * TILT - z * RISE) * self.size)

    def depth(self, x: float, y: float) -> float:
        return x * self._sin + y * self._cos

    def sky(self, w: int, h: int, t: float, shift: float) -> Image.Image:
        """Gradient night with a warm halo behind the city and two layers of stars."""
        margin = max(4, w // 40)
        key = w, h, self.night, self.ramp[-8]
        if self._sky is None or self._sky[0] != key:
            full = w + margin * 2
            small = Image.new("RGB", (64, 48))
            pixels = []
            glow, high = mix(self.night, self.ramp[12], 0.34), mix(self.night, 0x1C1236, 0.55)
            for y in range(48):
                for x in range(64):
                    far = math.hypot((x - 31.5) / 34, (y - 27) / 25)
                    base = mix(high, self.night, round(y / 47, 2))
                    pixels.append(rgb(mix(base, glow, round(max(0.0, 1 - far) ** 1.6, 3))))
            small.putdata(pixels)
            image = small.resize((full, h), Image.BICUBIC)
            grain = Image.effect_noise((full, h), 5 if w > 400 else 0).point(lambda v: max(0, min(255, (v - 128) // 2 + 3)))
            image = ImageChops.add(image, Image.merge("RGB", (grain,) * 3), 1, -3)
            layers = []
            for layer in range(2):
                stars = []
                for i in range(int(w * h / (5200 if w > 400 else 260)) if layer else int(w * h / (3000 if w > 400 else 200))):
                    x, y = noise(i, layer, 1) * full, noise(i, layer, 2) ** 1.5 * h
                    stars.append((x, y, 0.25 + noise(i, layer, 5) * (0.75 if layer else 0.3), noise(i, layer, 6) * 6.28))
                layers.append(stars)
            self._sky = key, image, layers
        _, image, layers = self._sky
        frame = image.crop((margin, 0, margin + w, h))
        draw = ImageDraw.Draw(frame)
        for layer, stars in enumerate(layers):
            move = shift * (0.35 + layer * 0.5) - margin
            for x, y, light, phase in stars:
                light *= 0.72 + 0.28 * math.sin(t * 1.3 + phase)
                color = rgb(mix(self.night, self.ramp[-3], round(light, 2)))
                x += move
                if layer and w > 400 and light > 0.6:
                    draw.rectangle((x, y, x + 1, y + 1), fill=color)
                else:
                    draw.point((x, y), fill=color)
        return frame

    def _ground(self, w: int, h: int, age: float) -> Image.Image | None:
        """The board itself, as a cached layer once it has assembled."""
        if age >= BUILD and self._floor and self._floor[0] == self._key:
            return self._floor[1]
        layer = Image.new("RGBA", (w, h))
        paste, side, pitch = layer.paste, self.side, self.pitch
        reach = self.middle * 1.42
        order = sorted(((x, y) for x in range(side) for y in range(side)), key=lambda c: self.depth(*c))
        for x, y in order:
            z = -1.0
            if age < BUILD:
                part = (age - math.hypot(x - self.middle, y - self.middle) / reach * 1.1 - noise(x, y) * 0.15) / 0.45
                if part <= 0:
                    continue
                z -= (1 - pop(part)) * 5
            across, along = x % pitch < self.gap, y % pitch < self.gap
            road = across or along
            if road:
                inner = self.gap <= x < side - self.gap and self.gap <= y < side - self.gap
                tone = "line" if across != along and self.gap > 1 and inner and (x if along else y) % 4 == 2 and (y if along else x) % pitch == 0 else "road"
            else:
                tone = "plot" if noise(x, y, 9) > 0.4 else "plot2"
            for rim in (1, 0) if x in (0, side - 1) or y in (0, side - 1) else (0,):
                image, ox, oy = self.cube("road" if rim else tone)
                sx, sy = self.point(x, y, z - rim)
                paste(image, (round(sx) - ox, round(sy) - oy), image)
        if age >= BUILD - 0.4:  # a lit edge around the board
            pen, b = ImageDraw.Draw(layer), side - 0.5
            edge = [self.point(*c) for c in ((-0.5, -0.5), (b, -0.5), (b, b), (-0.5, b))]
            pen.line([*edge, edge[0]], fill=(*rgb(self.ramp[SHADES // 2]), 255), width=max(1, round(self.size / 10)))
        if age >= BUILD:
            self._floor = self._key, layer
        return layer

    def render(self, w: int, h: int, t: float, age: float, p: Palette, free: tuple[float, float], bloom: bool = True,
               drift: bool = True, sky: bool = True) -> Image.Image:
        """Draw one frame. `free` is the horizontal range not covered by panels; `age` drives the assembly."""
        angle = round(self.angle(t), 4)
        room = free[1] - free[0]
        self.size = min(room * 1.05 / (self.side * 1.414), h * (0.98 if self.foot > 1 else 0.84) / (self.side * 1.414 * TILT + (self.levels + 1) * RISE * 0.72))
        self._cos, self._sin = math.cos(angle), math.sin(angle)
        key = w, h, angle, round(self.size, 2), p.accent, p.hot, p.bg
        if key != self._key:
            self._key = key
            self._palette(p)
            self._sprites.clear()
        sway = math.sin(t * 0.16) * w * 0.008 if drift else 0.0
        bob = math.sin(t * 0.45) * h * 0.004 if drift else 0.0
        frame = self.sky(w, h, t, sway * 1.5) if sky else Image.new("RGB", (w, h), rgb(self.night))
        self._ox, self._oy = round((free[0] + free[1]) / 2), round(h * 0.63)
        floor = self._ground(w, h, age)
        dx, dy = round(sway), round(bob)
        frame.paste(floor, (dx, dy), floor)
        self._ox += dx
        self._oy += dy
        self._things(frame, t, age)
        if bloom:
            # Only where it shows: the panels cover the rest.
            edge = max(0, int(free[0]) - 8), 0, min(w, int(free[1]) + 8), h
            frame.paste(self._bloom(frame.crop(edge)), edge[:2])
        return frame

    def _columns(self, t: float, age: float) -> dict[tuple[int, int], float]:
        tops = {}
        reach = self.middle * 1.42
        ram, disk = self.ram * self.tall, self.disk * self.tall
        for cell, (kind, tower, offset) in self.columns.items():
            if kind == "core":
                top = max(1.0, self.heights[tower] + offset)
            elif kind == "park":
                top = offset
            elif kind == "ram":
                top = max(0.15, ram + (noise(*cell) - 0.5) * 0.9 * (0.1 < self.ram < 0.95))
            else:
                top = float(self.tall)
            if age < BUILD:  # towers grow after the ground below them has landed
                part = (age - 0.55 - math.hypot(cell[0] - self.middle, cell[1] - self.middle) / reach * 1.1) / 1.0
                top *= max(0.0, pop(part))
            tops[cell] = top
        self.tops = tops
        return tops

    def _things(self, frame: Image.Image, t: float, age: float) -> None:
        tops = self._columns(t, age)
        side_x, side_y = (1 if self._sin > 0 else -1), (1 if self._cos > 0 else -1)
        point, cube = self.point, self.cube
        frame.load()
        paste = frame.im.paste  # the same as frame.paste, without checks that cost more than the pasting
        moving = self._moving(frame, t, age)
        depths = [item[0] for item in moving]
        done = 0
        disk_level = self.disk * self.tall
        spin = t * (0.8 + 3 * self.cpu)
        dcx, dcy = (v + (self.span - 1) / 2 for v in self.blocks["disk"])
        rise_px = self.size * RISE
        for depth, x, y in sorted((self.depth(x, y), x, y) for x, y in tops):
            while done < len(moving) and depths[done] <= depth:
                moving[done][1]()
                done += 1
            top = tops[x, y]
            if top <= 0.02:
                continue
            kind, tower, _ = self.columns[x, y]
            # Cubes below both front neighbours can never be seen.
            hidden = 0 if kind == "disk" else int(min(tops.get((x + side_x, y), 0), tops.get((x, y + side_y), 0)))
            count = math.ceil(top - 1e-6)
            sx, sy = point(x, y)
            grain = noise(x, y, 7)
            for k in range(min(hidden, count - 1), count):
                part = top - k
                scale = 8 if part >= 1 else max(1, min(9, round(pop(part) * 8)))
                if kind == "core":
                    heat = 0.10 + 0.40 * k / self.levels + 0.31 * self.loads[tower] ** 2 * (k + 1) / count + (grain - 0.5) * 0.09
                    color = max(0, min(SHADES - 1, int(heat * SHADES)))
                elif kind == "park":
                    color = "park2" if k else "park"
                elif kind == "ram":
                    color = min(SHADES - 1, int((0.50 + 0.34 * k / self.tall + 0.08 * math.sin(t * 2 + x + y + k)) * SHADES))
                elif k % 2 and (x, y) in self.rim:
                    continue
                elif k < disk_level:
                    around = (math.atan2(y - dcy, x - dcx) - spin) % (2 * math.pi)
                    color = int((0.30 + 0.06 * (k % 2) + 0.34 * max(0.0, 1 - around / 1.6)) * SHADES)
                else:
                    around = (math.atan2(y - dcy, x - dcx) - spin) % (2 * math.pi)
                    color = int((0.10 + 0.22 * max(0.0, 1 - around / 1.3)) * SHADES) if k % 2 == 0 else "band"
                image, ox, oy = cube(color, scale)
                left, high = round(sx) - ox, round(sy - k * rise_px) - oy
                paste(image.im, (left, high, left + image.width, high + image.height), image.im)
        for item in moving[done:]:
            item[1]()

    def _moving(self, frame: Image.Image, t: float, age: float) -> list:
        """Things that are not columns, with their depth: traffic, the mascot and the glass box."""
        items = []
        if age < BUILD * 0.75:
            return items
        side, pitch = self.side, self.pitch

        def small(x, y, color, scale):
            def draw():
                image, ox, oy = self.cube(color, scale)
                sx, sy = self.point(x, y, 0.05)
                frame.paste(image, (round(sx) - ox, round(sy) - oy), image)
            return draw

        roads = self.plots + 1
        for way, (level, color) in enumerate(((self.down, "down"), (self.up, "up"))):
            count = 3 + round(level * roads * 5)
            for i in range(count):
                road = (i * 2 + way + i // roads) % roads * pitch + way * (self.gap - 1)
                place = (self.travel * (1 + noise(i, way) * 0.6) + noise(i, way, 1) * side * 3) % (side + 2) - 1
                if not 0 <= place <= side - 1:
                    continue
                for tail in range(3):
                    along = place - tail * 0.5
                    if along < 0:
                        break
                    x, y = (along, road) if way == 0 else (road, side - 1 - along)
                    if self._inside(x, y):
                        break
                    items.append((self.depth(x, y) + 0.02, small(x, y, color, (4, 3, 2)[tail])))
        pet = self.mascot

        def draw_pet():
            unit = max(1, round(self.size * 3.1 / 14)) if self.foot > 1 else 1 if self.size > 4.4 else 0
            turned = self.depth(*pet.goal) < self.depth(pet.x, pet.y)
            image = pet.image(t, self.cpu, turned, unit)
            sx, sy = self.point(pet.x, pet.y, pet.z)
            if pet.state != "jump":
                r = image.width * 0.38
                shade = Image.new("L", (round(r * 2), max(1, round(r * 0.8))))
                ImageDraw.Draw(shade).ellipse((0, 0, shade.width - 1, shade.height - 1), fill=110)
                frame.paste((0, 0, 0), (round(sx - r), round(sy - r * 0.4)), shade)
            hop = abs(math.sin(t * 9)) * unit if pet.state == "walk" else 0
            frame.paste(image, (round(sx - image.width / 2), round(sy - image.height + unit - hop)), image)
            if pet.state == "sleep":
                draw = ImageDraw.Draw(frame)
                for i in range(3):
                    part = (t * 0.4 + i / 3) % 1
                    r = unit * (1 + part * 1.5)
                    zx, zy = sx + image.width * (0.3 + part * 0.4), sy - image.height * (0.6 + part * 0.9)
                    tone = rgb(mix(self.ramp[-1], self.night, round(part, 2)))
                    draw.line([(zx, zy), (zx + r * 2, zy), (zx, zy + r * 2), (zx + r * 2, zy + r * 2)], fill=tone, width=max(1, unit // 2))

        items.append((self.depth(pet.x, pet.y) + (self.foot if pet.z > 0 else 0.4), draw_pet))
        self._glass(frame, items)
        items.sort(key=lambda item: item[0])
        return items

    def _inside(self, x: float, y: float) -> bool:
        span = self.span
        return any(x0 - 0.5 <= x < x0 + span - 0.5 and y0 - 0.5 <= y < y0 + span - 0.5 for x0, y0 in self.blocks.values())

    def _glass(self, frame: Image.Image, items: list) -> None:
        """The transparent box around the memory cubes: back edges first, front faces last."""
        x0, y0 = self.blocks["ram"]
        span = self.span
        a, b, high = -0.5, span - 0.5, self.tall + 0.4
        corners = [(x0 + a, y0 + a), (x0 + b, y0 + a), (x0 + b, y0 + b), (x0 + a, y0 + b)]
        order = sorted(range(4), key=lambda i: self.depth(*corners[i]))
        back, front = order[0], order[-1]
        edge = rgb(mix(self.ramp[-1], self.night, 0.25))
        thick = max(1, round(self.size / 14))

        def lines(which, color):
            def draw():
                pen = ImageDraw.Draw(frame)
                base, top = [self.point(*c) for c in corners], [self.point(*c, high) for c in corners]
                for i in (which - 1) % 4, (which + 1) % 4:
                    pen.line([base[which], base[i]], fill=color, width=thick)
                    pen.line([top[which], top[i]], fill=color, width=thick)
                pen.line([base[which], top[which]], fill=color, width=thick)
                if which == front:
                    for i in (which - 1) % 4, (which + 1) % 4:
                        pen.line([base[i], top[i]], fill=color, width=thick)
            return draw

        def faces():
            base, top = [self.point(*c) for c in corners], [self.point(*c, high) for c in corners]
            left = math.floor(min(q[0] for q in base)), math.floor(min(q[1] for q in top))
            size = math.ceil(max(q[0] for q in base)) - left[0] + 1, math.ceil(max(q[1] for q in base)) - left[1] + 1
            glass = Image.new("L", size)
            pen = ImageDraw.Draw(glass)
            move = lambda q: (q[0] - left[0], q[1] - left[1])
            for i, light in ((front - 1) % 4, 34), ((front + 1) % 4, 16):
                pen.polygon([move(q) for q in (base[front], base[i], top[i], top[front])], fill=light)
            pen.polygon([move(q) for q in top], fill=26)
            frame.paste(rgb(self.ramp[-1]), left, glass)
            lines(front, edge)()

        items.append((self.depth(*corners[back]) - 0.1, lines(back, rgb(mix(self.night, self.ramp[-4], 0.4)))))
        items.append((self.depth(*corners[front]) - 0.6, faces))

    def _bloom(self, frame: Image.Image) -> Image.Image:
        """Light spilling from the brightest cubes."""
        w, h = frame.size
        small = frame.resize((max(8, w // 8), max(8, h // 8)), Image.BOX)
        small = small.point([max(0, v - 112) for v in range(256)] * 3)
        near = small.filter(ImageFilter.GaussianBlur(1.6))
        far = small.filter(ImageFilter.GaussianBlur(6))
        light = ImageChops.add(near.point([v * 3 // 10 for v in range(256)] * 3), far.point([v * 8 // 10 for v in range(256)] * 3))
        return ImageChops.add(frame, light.resize((w, h), Image.BILINEAR))
