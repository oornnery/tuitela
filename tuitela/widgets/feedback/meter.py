"""`FrameMeter`: the App's frame meter on screen (frame time, frames, messages and bytes a second).

    App(model, update, view, meter=True)          # the App keeps the meter
    row(Text("stress"), spacer(), FrameMeter())    # in the view: no code in update
"""

from __future__ import annotations

from ...render.anim import again
from ...render.buffer import Buffer
from ...render.meter import MeterStats
from ...render.node import Rect, RenderContext, Text
from ...render.style import StyleLike

FRAME_BUDGET_MS = 1000 / 60  # a frame slower than this misses 60 fps
FAST_MS = FRAME_BUDGET_MS / 2
OFF = "meter off: App(meter=True)"
KILO = 1000


def _amount(value: float, unit: str) -> str:
    """12345 -> "12.3k"; small values as they are."""
    return f"{value / KILO:.1f}k {unit}" if value >= KILO else f"{value:.0f} {unit}"


def _parts(stats: MeterStats) -> tuple[tuple[str, str], ...]:
    """The line as (text, style) spans; the frame time colored by the 60 fps budget."""
    ms = stats.frame_ms
    color = "$success" if ms < FAST_MS else "$warning" if ms < FRAME_BUDGET_MS else "$error"
    return ((f"{ms:4.1f} ms", f"bold {color}"), (f" (max {stats.frame_ms_max:.1f})", "$muted"),
            (f" · {stats.fps:3.0f} fps", "bold"), (f" · {_amount(stats.messages_per_s, 'msg/s')}", ""),
            (f" · {_amount(stats.bytes_per_s / KILO, 'kB/s')}", ""))


class FrameMeter(Text):
    """One line with the last second of frames: mean and slowest frame time, frames, messages and kB per second,
    read from the App's meter (`App(meter=True)` or `TUITELA_PROFILE=1`). It draws itself again every second, so
    the numbers fall back when the screen goes idle."""

    inert = False  # it asks for its next frame
    __slots__ = ("seconds",)

    def __init__(self, *, seconds: float = 1.0, style: StyleLike = None, **layout) -> None:
        super().__init__(OFF, style=style, wrap=False, **layout)
        self.seconds = seconds

    def _line(self, ctx: RenderContext | None) -> Text:
        meter = ctx.meter if ctx is not None else None
        if meter is None:
            return Text(OFF, style="$muted", wrap=False)
        return Text(*_parts(meter.recent(self.seconds)), wrap=False)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._line(RenderContext.active).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        line = self._line(buf.ctx)
        line.style = self.style | line.style
        line.render(buf, rect)
        if buf.ctx is not None and buf.ctx.meter is not None:
            again(buf, self.seconds)
