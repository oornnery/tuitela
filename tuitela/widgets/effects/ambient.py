"""Background effects: Rain, Snow and Fireworks, driven by the App's clock.

    Rain()                                                # falling code, fills its area
    Snow(content=Panel(card))                             # an effect behind other content
    Layers(Fireworks(), Center(Text("done!")))            # or inside layers

They are deterministic for a given frame, size and `seed`, draw in theme colors faded toward `$bg` so the text
drawn on top stays readable, and never draw outside their area.
"""

from __future__ import annotations

import math

from ...render.anim import blend, frame_now
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import Child, Node, as_node
from ...render.style import CellStyle, Style

MASK = 0xFFFFFFFF
MIX = 0x9E3779B1  # golden-ratio multiplier: spreads nearby inputs far apart
FADE = 0.55  # how much the background effects blend toward $bg (0: full color, 1: invisible)
BURST_COLORS = ("$primary", "$secondary", "$success", "$warning", "$error")

# rain
RAIN_GLYPHS = "0123456789ABCDEF:.=*+-<>|"
RAIN_TRAIL = (4, 14)  # shortest and longest trail, in rows
RAIN_GAP = 8  # most empty rows between two drops of a column
RAIN_SPEEDS = (1, 2, 3)  # frames per row (1 is the fastest)
RAIN_SHADES = 6

# snow
SNOW_GLYPHS = ("*", "+", "·", ".")  # near to far
SNOW_SPEEDS = (2, 3, 4, 6)  # frames per row, near to far
SNOW_SWAY = 10.0  # frames per radian of the side-to-side sway

# fireworks
LAUNCH_EVERY = 14  # frames between two launches
RISE = 10  # frames a rocket climbs before it bursts
BURST = 26  # frames a burst lasts
PARTICLES = 18
BURST_SPEED = (0.5, 0.9)  # cells per frame at the start
DRAG = 0.93  # speed kept from one frame to the next
GRAVITY = 0.012
ASPECT = 2.0  # a cell is about twice as tall as wide
SPARKS = ("*", "+", "·", ".")  # young to old
AMBIENT_FPS = 12  # frames per second of an effect that drives itself


def noise(*values: int) -> int:
    """Deterministic 32-bit hash of integers: the pseudo-random field of every effect."""
    h = 0x811C9DC5
    for v in values:
        h = ((h ^ (v & MASK)) * MIX) & MASK
        h ^= h >> 15
    return h


def unit(*values: int) -> float:
    """`noise` as a float in [0, 1)."""
    return noise(*values) / (MASK + 1)


def shades(color: str, n: int) -> list[CellStyle]:
    """`n` cell styles from `color` (index 0) fading toward `$bg`."""
    return [Style(fg=blend(color, "$bg", FADE + (1 - FADE) * i / max(1, n))).cell for i in range(n)]


# ---------------------------------------------------------------- backgrounds


class Ambient(Node):
    """Base of the background effects: fills its area and, with `content`, draws it on top
    (the node then takes the content's size). Subclasses implement `_draw(buf, rect, frame)`.

    The effect plays by itself on the App's clock (12 frames a second) for as long as it is shown; `density=0`
    draws nothing and asks for no frames. Without an App it draws its first frame.
    """

    __slots__ = ("color", "content", "density", "seed")

    def __init__(self, *, color: str = "$primary", density: float = 0.5, seed: int = 0,
                 content: Child | None = None, **layout) -> None:
        super().__init__(**layout)
        if not 0 <= density <= 1:
            raise ValueError(f"{type(self).__name__}: density must be between 0 and 1 (got {density})")
        self.color, self.density, self.seed = color, density, seed
        self.content = as_node(content) if content is not None else None

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.content.measure(max_w) if self.content is not None else (max_w, 0)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.density > 0:
            self._draw(buf, rect, frame_now(buf, AMBIENT_FPS))
        if self.content is not None:
            buf.over += 1  # a layer over the effect: its boxes do not take the colors of the drops
            self.content.render(buf, rect)
            buf.over -= 1

    def _draw(self, buf: Buffer, rect: Rect, frame: int) -> None:
        raise NotImplementedError

    @staticmethod
    def _put(buf: Buffer, rect: Rect, x: int, y: int, ch: str, cs: CellStyle) -> None:
        if 0 <= x < rect.w and 0 <= y < rect.h:
            buf.put(rect.x + x, rect.y + y, ch, cs, rect)


class Rain(Ambient):
    """Falling code ("matrix rain"): columns of glyphs with a bright head and a fading trail.

        Rain(color="$success", density=0.6)
    """

    __slots__ = ()

    def __init__(self, *, color: str = "$success", density: float = 0.6, **kwargs) -> None:
        super().__init__(color=color, density=density, **kwargs)

    def _draw(self, buf: Buffer, rect: Rect, frame: int) -> None:
        trail_max = RAIN_TRAIL[1]
        cells = shades(self.color, RAIN_SHADES)
        head = Style(fg=blend(self.color, "$fg", 0.5)).cell
        for x in range(rect.w):
            if unit(self.seed, x, 1) >= self.density:
                continue
            speed = RAIN_SPEEDS[noise(self.seed, x, 2) % len(RAIN_SPEEDS)]
            trail = RAIN_TRAIL[0] + noise(self.seed, x, 3) % (trail_max - RAIN_TRAIL[0] + 1)
            cycle = rect.h + trail + noise(self.seed, x, 4) % (RAIN_GAP + 1)
            y_head = (frame // speed + noise(self.seed, x, 5)) % cycle
            for k in range(trail):
                y = y_head - k
                glyph = RAIN_GLYPHS[noise(self.seed, x, y, frame // (speed * 3)) % len(RAIN_GLYPHS)]
                cs = head if k == 0 else cells[min(RAIN_SHADES - 1, k * RAIN_SHADES // trail)]
                self._put(buf, rect, x, y, glyph, cs)


class Snow(Ambient):
    """Snowflakes falling at different depths (near ones are faster and brighter), swaying side to side.

        Snow(density=0.3, content=Panel(card))
    """

    __slots__ = ()

    def __init__(self, *, color: str = "$fg", density: float = 0.3, **kwargs) -> None:
        super().__init__(color=color, density=density, **kwargs)

    def _draw(self, buf: Buffer, rect: Rect, frame: int) -> None:
        cells = shades(self.color, len(SNOW_GLYPHS))
        flakes = round(rect.w * rect.h * self.density / len(SNOW_SPEEDS))
        for k in range(flakes):
            depth = noise(self.seed, k, 1) % len(SNOW_SPEEDS)
            phase = noise(self.seed, k, 2)
            y = (frame // SNOW_SPEEDS[depth] + phase) % rect.h
            sway = round(math.sin((frame + phase % 64) / SNOW_SWAY))
            x = (noise(self.seed, k, 3) + sway) % rect.w
            self._put(buf, rect, x, y, SNOW_GLYPHS[depth], cells[depth])


class Fireworks(Ambient):
    """Rockets that climb and burst into sparks in the theme colors; `density` is the share of launches that fire.

        Fireworks()                       # e.g. for a few seconds when a timer ends
    """

    __slots__ = ()

    def __init__(self, *, density: float = 0.8, **kwargs) -> None:
        super().__init__(density=density, **kwargs)

    def _draw(self, buf: Buffer, rect: Rect, frame: int) -> None:
        life = RISE + BURST
        newest = frame // LAUNCH_EVERY
        for n in range(newest, max(-1, newest - life // LAUNCH_EVERY - 1), -1):
            age = frame - n * LAUNCH_EVERY
            if 0 <= age < life and unit(self.seed, n, 0) < self.density:
                self._burst(buf, rect, n, age)

    def _burst(self, buf: Buffer, rect: Rect, n: int, age: int) -> None:
        cx = noise(self.seed, n, 1) % rect.w
        top = rect.h // 2 if rect.h > 1 else 1
        cy = noise(self.seed, n, 2) % top
        color = BURST_COLORS[noise(self.seed, n, 3) % len(BURST_COLORS)]
        if age < RISE:
            y = rect.h - 1 - round((rect.h - 1 - cy) * age / RISE)
            self._put(buf, rect, cx, y, "|", Style(fg=blend(color, "$bg", FADE / 2)).cell)
            return
        t = age - RISE
        spark = SPARKS[min(len(SPARKS) - 1, t * len(SPARKS) // BURST)]
        cs = Style(fg=blend(color, "$bg", FADE * t / BURST)).cell
        travel = (1 - DRAG ** t) / (1 - DRAG)  # distance with drag: sum of DRAG**i
        for k in range(PARTICLES):
            angle = 2 * math.pi * (k + unit(self.seed, n, k, 4) / 2) / PARTICLES
            speed = BURST_SPEED[0] + (BURST_SPEED[1] - BURST_SPEED[0]) * unit(self.seed, n, k, 5)
            x = cx + round(math.cos(angle) * speed * travel * ASPECT)
            y = cy + round(math.sin(angle) * speed * travel + GRAVITY * t * t)
            self._put(buf, rect, x, y, spark, cs)
