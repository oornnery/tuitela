"""Frame effects: pure functions of a frame counter the app advances (with `every(1/30, Tick())`).

    Reveal("Hello, world", m.frame)                       # typewriter
    Reveal("ACCESS GRANTED", m.frame, decode=True)        # random letters settle into the text
    Rain(m.frame)                                         # falling code, fills its area
    Snow(m.frame, content=Panel(card))                    # an effect behind other content
    layers(Fireworks(m.frame), center(Text("done!")))     # or inside layers

The background effects (Rain, Snow, Fireworks) are deterministic for a given frame, size and `seed`, draw in
theme colors faded toward `$bg` so the text drawn on top stays readable, and never draw outside their area.
"""

from __future__ import annotations

import math

from ..render.anim import blend
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Child, Component, Node, Text, as_node
from ..render.style import CellStyle, Style, StyleLike

MASK = 0xFFFFFFFF
MIX = 0x9E3779B1  # golden-ratio multiplier: spreads nearby inputs far apart
PERCENT = 100
FADE = 0.55  # how much the background effects blend toward $bg (0: full color, 1: invisible)
BURST_COLORS = ("$primary", "$secondary", "$success", "$warning", "$error")

# reveal
DECODE_GLYPHS = "!<>-_\\/[]{}=+*^?#%&$@0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DECODE_SPREAD = 2  # frames between two letters starting to settle
DECODE_SETTLE = 12  # frames a letter scrambles before it settles
GLYPH_FRAMES = 2  # frames a scrambled glyph stays before changing
CURSOR = "▌"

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


# ---------------------------------------------------------------- text


class Reveal(Component):
    """Text revealed over time: a typewriter (one letter every `speed` frames, with a cursor) or, with
    `decode=True`, random glyphs that settle into the text from left to right.

        Reveal("Loading the future…", m.frame, speed=2)
        Reveal("ACCESS GRANTED", m.frame - m.started, decode=True, style="bold $success")

    Its size is always the full text, so the layout does not move while it reveals.
    """

    __slots__ = ("cursor", "decode", "frame", "seed", "speed", "text")

    def __init__(self, text: str, frame: int, *, speed: int = 1, decode: bool = False, cursor: bool = True,
                 seed: int = 0, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        if speed < 1:
            raise ValueError(f"Reveal: speed must be >= 1 (got {speed})")
        self.text, self.frame, self.speed = text, max(0, frame), speed
        self.decode, self.cursor, self.seed = decode, cursor, seed

    @property
    def done(self) -> bool:
        """True once the whole text is shown."""
        if self.decode:
            return self.frame >= (len(self.text) - 1) * DECODE_SPREAD * self.speed + DECODE_SETTLE
        return self.frame >= len(self.text) * self.speed

    def _measure(self, max_w: int) -> tuple[int, int]:
        return Text(self.text + (CURSOR if self.cursor and not self.decode else ""), style=self.style).measure(max_w)

    def build(self) -> Node:
        return self._decoded() if self.decode else self._typed()

    def _typed(self) -> Text:
        shown = self.text[: self.frame // self.speed]
        cursor = CURSOR if self.cursor and not self.done else ""
        return Text(shown, (cursor, "$primary"), style=self.style)

    def _decoded(self) -> Text:
        parts: list[tuple[str, StyleLike]] = []
        for i, ch in enumerate(self.text):
            settles = i * DECODE_SPREAD * self.speed + DECODE_SETTLE
            if self.frame >= settles or ch.isspace():
                parts.append((ch, None))
            elif self.frame >= settles - DECODE_SETTLE:
                glyph = DECODE_GLYPHS[noise(self.seed, i, self.frame // GLYPH_FRAMES) % len(DECODE_GLYPHS)]
                parts.append((glyph, "$muted"))
            else:
                parts.append((" ", None))
        return Text(*parts, style=self.style)


# ---------------------------------------------------------------- backgrounds


class Ambient(Node):
    """Base of the background effects: fills its area and, with `content`, draws it on top
    (the node then takes the content's size). Subclasses implement `_draw(buf, rect)`.
    """

    __slots__ = ("color", "content", "density", "frame", "seed")

    def __init__(self, frame: int, *, color: str = "$primary", density: float = 0.5, seed: int = 0,
                 content: Child | None = None, **layout) -> None:
        super().__init__(**layout)
        if not 0 <= density <= 1:
            raise ValueError(f"{type(self).__name__}: density must be between 0 and 1 (got {density})")
        self.frame, self.color, self.density, self.seed = max(0, frame), color, density, seed
        self.content = as_node(content) if content is not None else None

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.content.measure(max_w) if self.content is not None else (max_w, 0)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._draw(buf, rect)
        if self.content is not None:
            self.content.render(buf, rect)

    def _draw(self, buf: Buffer, rect: Rect) -> None:
        raise NotImplementedError

    @staticmethod
    def _put(buf: Buffer, rect: Rect, x: int, y: int, ch: str, cs: CellStyle) -> None:
        if 0 <= x < rect.w and 0 <= y < rect.h:
            buf.put(rect.x + x, rect.y + y, ch, cs, rect)


class Rain(Ambient):
    """Falling code ("matrix rain"): columns of glyphs with a bright head and a fading trail.

        Rain(m.frame, color="$success", density=0.6)
    """

    __slots__ = ()

    def __init__(self, frame: int, *, color: str = "$success", density: float = 0.6, **kwargs) -> None:
        super().__init__(frame, color=color, density=density, **kwargs)

    def _draw(self, buf: Buffer, rect: Rect) -> None:
        trail_max = RAIN_TRAIL[1]
        cells = shades(self.color, RAIN_SHADES)
        head = Style(fg=blend(self.color, "$fg", 0.5)).cell
        for x in range(rect.w):
            if unit(self.seed, x, 1) >= self.density:
                continue
            speed = RAIN_SPEEDS[noise(self.seed, x, 2) % len(RAIN_SPEEDS)]
            trail = RAIN_TRAIL[0] + noise(self.seed, x, 3) % (trail_max - RAIN_TRAIL[0] + 1)
            cycle = rect.h + trail + noise(self.seed, x, 4) % (RAIN_GAP + 1)
            y_head = (self.frame // speed + noise(self.seed, x, 5)) % cycle
            for k in range(trail):
                y = y_head - k
                glyph = RAIN_GLYPHS[noise(self.seed, x, y, self.frame // (speed * 3)) % len(RAIN_GLYPHS)]
                cs = head if k == 0 else cells[min(RAIN_SHADES - 1, k * RAIN_SHADES // trail)]
                self._put(buf, rect, x, y, glyph, cs)


class Snow(Ambient):
    """Snowflakes falling at different depths (near ones are faster and brighter), swaying side to side.

        Snow(m.frame, density=0.3, content=Panel(card))
    """

    __slots__ = ()

    def __init__(self, frame: int, *, color: str = "$fg", density: float = 0.3, **kwargs) -> None:
        super().__init__(frame, color=color, density=density, **kwargs)

    def _draw(self, buf: Buffer, rect: Rect) -> None:
        cells = shades(self.color, len(SNOW_GLYPHS))
        flakes = round(rect.w * rect.h * self.density / len(SNOW_SPEEDS))
        for k in range(flakes):
            depth = noise(self.seed, k, 1) % len(SNOW_SPEEDS)
            phase = noise(self.seed, k, 2)
            y = (self.frame // SNOW_SPEEDS[depth] + phase) % rect.h
            sway = round(math.sin((self.frame + phase % 64) / SNOW_SWAY))
            x = (noise(self.seed, k, 3) + sway) % rect.w
            self._put(buf, rect, x, y, SNOW_GLYPHS[depth], cells[depth])


class Fireworks(Ambient):
    """Rockets that climb and burst into sparks in the theme colors; `density` is the share of launches that fire.

        Fireworks(m.frame)                       # e.g. for a few seconds when a timer ends
    """

    __slots__ = ()

    def __init__(self, frame: int, *, density: float = 0.8, **kwargs) -> None:
        super().__init__(frame, density=density, **kwargs)

    def _draw(self, buf: Buffer, rect: Rect) -> None:
        life = RISE + BURST
        newest = self.frame // LAUNCH_EVERY
        for n in range(newest, max(-1, newest - life // LAUNCH_EVERY - 1), -1):
            age = self.frame - n * LAUNCH_EVERY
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
