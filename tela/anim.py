"""Animação: easing, tweens por frame e mistura de cores.

    t = Tween(0, 100, start=m.frame, frames=30, ease=ease_out)   # no model
    t.value(m.frame)                                              # na view: 0 -> 100 em 30 frames
    blend("$primary", "$secondary", 0.5)                          # cor no meio do caminho
    gradient(("$primary", "$success"), 10)                        # 10 cores

Use junto com uma assinatura `every(1/30, Tick())` que avança `m.frame`.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from .state import Model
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
    """0 -> 1 -> 0 suave, repetindo a cada `period` frames (bom para piscar/respirar)."""
    return (1 - math.cos(2 * math.pi * (frame % period) / period)) / 2


class Tween(Model):
    """Valor que vai de `begin` a `end` em `frames` frames a partir de `start`."""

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
        """Novo destino partindo do valor atual (animação interrompida continua suave)."""
        return self.set(begin=self.value(frame), end=end, start=frame, frames=frames or self.frames)


def _hex(c: Color) -> str | None:
    if isinstance(c, str) and c.startswith("$"):
        return current_theme().palette().get(c[1:])
    if isinstance(c, str) and c.startswith("#"):
        return c
    return None


def blend(a: Color, b: Color, t: float) -> Color:
    """Cor entre `a` e `b` (t=0 é a, t=1 é b). Aceita #hex e tokens do tema."""
    ha, hb = _hex(a), _hex(b)
    if ha is None or hb is None:
        return a if t < 0.5 else b
    t = min(1.0, max(0.0, t))
    ra, ga, ba = _rgb(ha)
    rb, gb, bb = _rgb(hb)
    return "#{:02x}{:02x}{:02x}".format(round(ra + (rb - ra) * t), round(ga + (gb - ga) * t),
                                       round(ba + (bb - ba) * t))


def gradient(colors: Sequence[Color], n: int) -> list[Color]:
    """`n` cores passando por `colors` em sequência."""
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
