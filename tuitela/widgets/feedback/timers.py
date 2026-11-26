"""Time: Timer and TimerState (on the App's clock) and format_duration.

timer: TimerState = TimerState(5 * 60)                    # in the model: a 5 minute countdown (0: a stopwatch)
m.set(timer=m.timer.toggle())                             # in update: start / pause, no ticks
Timer(m.timer, on_done=ring, big=True)                    # in the view: counts by itself, ring(m) at zero
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Hashable
from typing import Any

from ...core.state import Model
from ...render.anim import again, clock
from ...render.buffer import Buffer
from ...render.node import UNSET, Node, Rect, Text
from ...render.style import StyleLike
from .bigtext import BigText

# ---------------------------------------------------------------- duration

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600


def format_duration(seconds: float) -> str:
    """Seconds as "mm:ss" (or "h:mm:ss" from one hour on). Fractions are dropped."""
    if seconds < 0:
        raise ValueError(f"format_duration: seconds cannot be negative (got {seconds})")
    total = int(seconds)
    hours, rest = divmod(total, SECONDS_PER_HOUR)
    minutes, secs = divmod(rest, SECONDS_PER_MINUTE)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes:02}:{secs:02}"


# ---------------------------------------------------------------- on the App's clock

TIMER_REFRESH = 0.25  # seconds between two redraws of a running Timer (and the most its on_done is late)
CLOCK_DIGITS = 6  # a Timer reads the clock to the microsecond: finer digits are float noise


def _now(now: float | None) -> float:
    return time.monotonic() if now is None else now


class TimerState(Model):
    """A countdown of `length` seconds or, with `length=0`, a stopwatch, measured on the App's clock (the
    monotonic clock): it needs no ticks, so the model only changes when it starts, pauses or resets.

        timer: TimerState = TimerState(25 * 60)              # in the model
        m.set(timer=m.timer.toggle())                        # start / pause (also .start(), .pause(), .reset())
        m.timer.left() / .elapsed() / .ratio() / .finished() # read at any time (`now=` for tests)
    """

    length: float = 0.0
    counted: float = 0.0  # seconds counted before the current run
    since: float | None = None  # clock reading when the current run started; None: paused

    def __post_init__(self) -> None:
        if self.length < 0:
            raise ValueError(f"TimerState: length cannot be negative (got {self.length})")

    @property
    def running(self) -> bool:
        return self.since is not None

    def elapsed(self, now: float | None = None) -> float:
        """Seconds counted so far (a countdown stops at its length)."""
        total = self.counted + (_now(now) - self.since if self.since is not None else 0.0)
        return min(total, self.length) if self.length else total

    def left(self, now: float | None = None) -> float:
        """Seconds left of a countdown (0 for a stopwatch)."""
        return max(0.0, self.length - self.elapsed(now)) if self.length else 0.0

    def ratio(self, now: float | None = None) -> float:
        """Fraction of a countdown already gone (0 to 1): ready for Gauge or Progress."""
        return self.elapsed(now) / self.length if self.length else 0.0

    def finished(self, now: float | None = None) -> bool:
        """A countdown that reached zero."""
        return bool(self.length) and self.elapsed(now) >= self.length

    def start(self, now: float | None = None) -> TimerState:
        if self.running or self.finished(now):
            return self
        return self.set(since=_now(now))

    def pause(self, now: float | None = None) -> TimerState:
        return self.set(counted=self.elapsed(now), since=None) if self.running else self

    def toggle(self, now: float | None = None) -> TimerState:
        return self.pause(now) if self.running else self.start(now)

    def reset(self) -> TimerState:
        return TimerState(self.length)


class Timer(Node):
    """Shows a `TimerState` as "mm:ss" (BigText digits with `big=True`) and counts by itself while it runs: the
    App draws it again 4 times a second, with no `@update.every` and no ticks in the model. A countdown that
    reaches zero calls `on_done(model)` (or `on_done(model, value)`) once, the first time it is drawn finished.

        Timer(m.timer, on_done=ring)                # ring(m) -> m.set(timer=m.timer.reset()), toast(...)
        Timer(m.lap, big=True, colors=("$primary", "$secondary"))
    """

    __slots__ = ("big", "colors", "key", "on_done", "state", "value")

    def __init__(self, state: TimerState, *, on_done: Callable | None = None, value: Any = UNSET, big: bool = False,
                 colors: tuple[str, ...] | None = None, key: Hashable | None = None, style: StyleLike = None,
                 **layout) -> None:
        if not isinstance(state, TimerState):
            raise TypeError(f"Timer: expected a TimerState, got {type(state).__name__}")
        super().__init__(style, **layout)
        self.state, self.on_done, self.value, self.big, self.colors, self.key = state, on_done, value, big, colors, key

    def text(self, now: float | None = None) -> str:
        """What it shows at `now`: the seconds left of a countdown (rounded up), or the elapsed ones."""
        t = self.state
        # the clock's float noise (2 s read as 1.99999999999999) must not cross a whole second either way
        seconds = round(t.left(now) if t.length else t.elapsed(now), CLOCK_DIGITS)
        return format_duration(math.ceil(seconds) if t.length else seconds)

    def _node(self, now: float | None) -> Node:
        text = self.text(now)
        if self.big:
            return BigText(text, colors=self.colors) if self.style.fg is None else BigText(text, style=self.style)
        return Text(text, style=self.style, wrap=False)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._node(None).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        now, t = clock(buf), self.state
        self._node(now).render(buf, rect)
        if now is None or not t.running:
            return
        if not t.finished(now):
            again(buf, TIMER_REFRESH)
            return
        ctx, key = buf.ctx, ("timer", self.key, t.since, t.counted, t.length)  # one report per run
        if self.on_done is not None and key not in ctx.views:
            ctx.keep(key, True)
            ctx.calls.append((self.on_done, self.value))
