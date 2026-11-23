"""Animation: easing, per-frame tweens and color blending.

    t = Tween(0, 100, start=m.frame, frames=30, ease=ease_out)   # in the model
    t.value(m.frame)                                              # in the view: 0 -> 100 in 30 frames
    blend("$primary", "$secondary", 0.5)                          # color halfway between
    gradient(("$primary", "$success"), 10)                        # 10 colors

Use together with an `every(1/30, Tick())` subscription that advances `m.frame`.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from ..core.state import Model
from .style import Color, _rgb
from .theme import current_theme

Ease = Callable[[float], float]


def linear(t: float) -> float:
    return t


def ease_in(t: float) -> float:
    return t * t * t


def ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def bounce(t: float) -> float:
    n, d = 7.5625, 2.75
    if t < 1 / d:
        return n * t * t
    if t < 2 / d:
        t -= 1.5 / d
        return n * t * t + 0.75
    if t < 2.5 / d:
        t -= 2.25 / d
        return n * t * t + 0.9375
    t -= 2.625 / d
    return n * t * t + 0.984375


def pulse(frame: int, period: int = 30) -> float:
    """Smooth 0 -> 1 -> 0, repeating every `period` frames (good for blinking/breathing)."""
    return (1 - math.cos(2 * math.pi * (frame % period) / period)) / 2


class Tween(Model):
    """Value that goes from `begin` to `end` over `frames` frames starting at `start`."""

    begin: float = 0.0
    end: float = 1.0
    start: int = 0
    frames: int = 30
    ease: Callable[[float], float] = ease_in_out

    def progress(self, frame: int) -> float:
        if self.frames <= 0:
            return 1.0
        return min(1.0, max(0.0, (frame - self.start) / self.frames))

    def value(self, frame: int) -> float:
        return self.begin + (self.end - self.begin) * self.ease(self.progress(frame))

    def done(self, frame: int) -> bool:
        return frame - self.start >= self.frames

    def retarget(self, end: float, frame: int, frames: int | None = None) -> Tween:
        """New target starting from the current value (an interrupted animation stays smooth)."""
        return self.set(begin=self.value(frame), end=end, start=frame, frames=frames or self.frames)


def _hex(c: Color) -> str | None:
    if isinstance(c, str) and c.startswith("$"):
        return current_theme().palette().get(c[1:])
    if isinstance(c, str) and c.startswith("#"):
        return c
    return None


def blend(a: Color, b: Color, t: float) -> Color:
    """Color between `a` and `b` (t=0 is a, t=1 is b). Accepts #hex and theme tokens."""
    ha, hb = _hex(a), _hex(b)
    if ha is None or hb is None:
        return a if t < 0.5 else b
    t = min(1.0, max(0.0, t))
    ra, ga, ba = _rgb(ha)
    rb, gb, bb = _rgb(hb)
    return f"#{round(ra + (rb - ra) * t):02x}{round(ga + (gb - ga) * t):02x}{round(ba + (bb - ba) * t):02x}"


def gradient(colors: Sequence[Color], n: int) -> list[Color]:
    """`n` colors going through `colors` in sequence."""
    if n <= 0:
        return []
    if len(colors) == 1 or n == 1:
        return [colors[0]] * n
    out = []
    for i in range(n):
        pos = i / (n - 1) * (len(colors) - 1)
        j = min(int(pos), len(colors) - 2)
        out.append(blend(colors[j], colors[j + 1], pos - j))
    return out
