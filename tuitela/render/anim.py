"""Animation: easing, per-frame tweens and color blending.

    t = Tween(0, 100, frames=30, ease="out").started()           # in update: starts on the App's clock
    t.at(buf)                                                    # in a widget: 0 -> 100 in 30 frames
    blend("$primary", "$secondary", 0.5)                          # color halfway between
    gradient(("$primary", "$success"), 10)                        # 10 colors
    s = Spring(0).to(100)                                         # in update: follows 100 with spring physics
    s.at(buf)                                                     # in a widget: the value now

Widgets drive themselves: `frame_now(buf, fps)` reads the App's clock while drawing and asks for the next frame,
`elapsed(buf, key)` gives the seconds since an animation first showed, and a Tween started with `t.started()` in
`update` is read with `t.at(buf)` in a widget (no frame counter in the model). `t.value(frame)` gives the value at
any frame you count yourself. A `Spring` is read the same way; `s.step(dt)` advances it by hand.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from typing import Any

from ..core.state import Model
from .node import UNSET
from .options import Ease
from .style import Color, hex_rgb
from .theme import current_theme

TWEEN_FPS = 30  # frames per second of a Tween read with `at(buf)`
SPRING_FPS = 60  # frames per second a moving Spring read with `at(buf)` asks for
SPRING_REST = 0.005  # a Spring this close to its target, and this slow, has stopped
_SHOWN = "anim"  # view state key prefix of an animation: (start, last frame it was drawn in, reported)


def clock(buf: Any) -> float | None:
    """The App's clock (monotonic seconds) while it draws; None without an App or in a still frame (a screen
    drawn below another one has no clock)."""
    ctx = buf.ctx
    return ctx.now if ctx is not None and ctx.now else None


def again(buf: Any, seconds: float) -> None:
    """Ask the App to draw again in `seconds` (the `Clock` mechanism: `buf.refresh`)."""
    buf.refresh = seconds if buf.refresh is None else min(buf.refresh, seconds)


def frame_now(buf: Any, fps: float) -> int:
    """The animation frame for the App's clock (0 without an App), and a request to be drawn again in
    1/fps seconds (the `Clock` mechanism: `buf.refresh`). For widgets that animate with no code in the app."""
    now = clock(buf)
    if now is None:
        return 0
    again(buf, 1 / fps)
    return int(now * fps)


def elapsed(buf: Any, key: Any) -> float | None:
    """Seconds since the animation `key` was first drawn, on the App's clock (None without one). It starts
    again when it was missing from the frame before (a page shown again replays its animation)."""
    now = clock(buf)
    if now is None:
        return None
    ctx = buf.ctx
    start, seen, reported = ctx.views.get((_SHOWN, key), (now, None, False))
    if seen is not None and seen < ctx.frame - 1:
        start, reported = now, False
    ctx.keep((_SHOWN, key), (start, ctx.frame, reported))
    return now - start


def report(buf: Any, key: Any, fn: Callable | None, value: Any = UNSET) -> None:
    """Call `fn(model)` (or `fn(model, value)`) after this frame, once per showing of the animation `key`
    (call `elapsed(buf, key)` first). For an animation that tells the app it ended."""
    ctx = buf.ctx
    entry = ctx.views.get((_SHOWN, key)) if ctx is not None else None
    if fn is None or entry is None or entry[2]:
        return
    ctx.keep((_SHOWN, key), (entry[0], entry[1], True))
    ctx.calls.append((fn, value))


def _linear(t: float) -> float:
    return t


def _ease_in(t: float) -> float:
    return t * t * t


def _ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


def _ease_in_out(t: float) -> float:
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def _bounce(t: float) -> float:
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


# the curves a Tween takes by name; a function from 0..1 to 0..1 works too
EASES: dict[str, Callable[[float], float]] = {
    "linear": _linear, "in": _ease_in, "out": _ease_out, "in_out": _ease_in_out, "bounce": _bounce,
}


def pulse(frame: int, period: int = 30) -> float:
    """Smooth 0 -> 1 -> 0, repeating every `period` frames (good for blinking/breathing)."""
    return (1 - math.cos(2 * math.pi * (frame % period) / period)) / 2


class Tween(Model):
    """Value that goes from `begin` to `end` over `frames` frames starting at `start`. `ease` names the curve
    ("linear", "in", "out", "in_out" or "bounce") or is a function from 0..1 to 0..1."""

    begin: float = 0.0
    end: float = 1.0
    start: int = 0
    frames: int = 30
    ease: Ease | Callable[[float], float] = "in_out"

    def __post_init__(self) -> None:
        if isinstance(self.ease, str) and self.ease not in EASES:
            raise ValueError(f"Tween: unknown ease {self.ease!r} (options: {', '.join(EASES)})")

    def progress(self, frame: int) -> float:
        if self.frames <= 0:
            return 1.0
        return min(1.0, max(0.0, (frame - self.start) / self.frames))

    def value(self, frame: int) -> float:
        curve = EASES[self.ease] if isinstance(self.ease, str) else self.ease
        return self.begin + (self.end - self.begin) * curve(self.progress(frame))

    def done(self, frame: int) -> bool:
        return frame - self.start >= self.frames

    def retarget(self, end: float, frame: int, frames: int | None = None) -> Tween:
        """New target starting from the current value (an interrupted animation stays smooth)."""
        return self.set(begin=self.value(frame), end=end, start=frame, frames=frames or self.frames)

    def started(self, fps: float = TWEEN_FPS) -> Tween:
        """The tween starting now on the App's clock (in `update`), to be read with `at(buf)` in a widget."""
        return self.set(start=int(time.monotonic() * fps))

    def at(self, buf: Any, fps: float = TWEEN_FPS) -> float:
        """The value on the App's clock while drawing; asks for the next frame until it is done. Without an
        App: the end value."""
        now = clock(buf)
        if now is None:
            return self.end
        frame = int(now * fps)
        if not self.done(frame):
            again(buf, 1 / fps)
        return self.value(frame)


def _spring(x0: float, v0: float, omega: float, zeta: float, t: float) -> tuple[float, float]:
    """Displacement and velocity after `t` seconds of a unit-mass spring (closed form: any `t` in one step)."""
    if zeta < 1:  # underdamped: oscillates around the target while it settles
        wd = omega * math.sqrt(1 - zeta * zeta)
        a, e = zeta * omega, math.exp(-zeta * omega * t)
        b = (v0 + a * x0) / wd
        c, s = math.cos(wd * t), math.sin(wd * t)
        x = e * (x0 * c + b * s)
        return x, e * wd * (b * c - x0 * s) - a * x
    if zeta == 1:  # critically damped: the fastest that never overshoots
        e, b = math.exp(-omega * t), v0 + omega * x0
        x = e * (x0 + b * t)
        return x, e * b - omega * x
    root = omega * math.sqrt(zeta * zeta - 1)  # overdamped: slower, never overshoots
    r1, r2 = -zeta * omega + root, -zeta * omega - root
    c2 = (v0 - r1 * x0) / (r2 - r1)
    c1 = x0 - c2
    e1, e2 = math.exp(r1 * t), math.exp(r2 * t)
    return c1 * e1 + c2 * e2, c1 * r1 * e1 + c2 * r2 * e2


class Spring(Model):
    """A value that follows `target` with spring physics (unit mass): `stiffness` pulls it, `damping` slows it
    (below 2*sqrt(stiffness) it overshoots and bounces). `value` and `velocity` are what it had at `start`
    (seconds on the App's clock); a new target keeps the velocity, so an interrupted motion stays smooth.

        m.set(x=m.x.to(40))        # in update: from where it is now toward 40
        m.x.at(buf)                # in a widget: the value on the App's clock, asking for frames until it rests
        m.x.step(1 / 60)           # by hand: the spring 1/60 s later
    """

    value: float = 0.0
    target: float = 0.0
    velocity: float = 0.0
    stiffness: float = 170.0
    damping: float = 26.0
    start: float = 0.0

    def __post_init__(self) -> None:
        if self.stiffness <= 0 or self.damping < 0:
            raise ValueError(f"Spring: stiffness must be > 0 and damping >= 0 (got {self.stiffness}, {self.damping})")

    @property
    def done(self) -> bool:
        """At rest on its target."""
        return abs(self.value - self.target) < SPRING_REST and abs(self.velocity) < SPRING_REST

    def _after(self, seconds: float) -> tuple[float, float]:
        omega = math.sqrt(self.stiffness)
        x, v = _spring(self.value - self.target, self.velocity, omega, self.damping / (2 * omega), max(0.0, seconds))
        return self.target + x, v

    def step(self, dt: float) -> Spring:
        """The spring `dt` seconds later."""
        value, velocity = self._after(dt)
        return self.set(value=value, velocity=velocity, start=self.start + dt)

    def to(self, target: float, now: float | None = None) -> Spring:
        """Follow `target` from where the spring is `now` (default: the App's clock, in `update`)."""
        now = time.monotonic() if now is None else now
        moved = self.step(now - self.start) if self.start else self
        return moved.set(target=target, start=now)

    def at(self, buf: Any) -> float:
        """The value on the App's clock while drawing; asks for the next frame until it rests. Without an App:
        the target."""
        now = clock(buf)
        if now is None:
            return self.target
        value, velocity = self._after(now - self.start)
        if abs(value - self.target) < SPRING_REST and abs(velocity) < SPRING_REST:
            return self.target
        again(buf, 1 / SPRING_FPS)
        return value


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
    ra, ga, ba = hex_rgb(ha)
    rb, gb, bb = hex_rgb(hb)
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
