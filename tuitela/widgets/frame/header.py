"""Header (the title bar) and Clock."""

from __future__ import annotations

import time
from typing import Any

from ...layout.box import Box
from ...layout.stack import Spacer
from ...render.buffer import Buffer
from ...render.node import Component, Node, Rect, Row, Text
from ...render.style import StyleLike, is_solid
from ...render.text import str_width
from ..feedback.spinner import Spinner

CLOCK_SECONDS, CLOCK_MINUTES = 1.0, 60.0  # how often a clock needs a new frame


def now_text(format: str) -> str:
    """The time now. `time.strftime(format)` alone reads the kernel's coarse clock, which can still show the
    second before for a few milliseconds after it turns: a clock redrawn right then would skip a second."""
    return time.strftime(format, time.localtime(time.time()))


class Clock(Node):
    """The current time, redrawn by the app as it changes: `Clock()` or `Clock("%H:%M")`."""

    __slots__ = ("format",)

    def __init__(self, format: str = "%H:%M:%S", *, style: StyleLike = "$muted", **layout) -> None:
        super().__init__(style, **layout)
        self.format = format

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, str_width(now_text(self.format))), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        buf.put(rect.x, rect.y, now_text(self.format), self.style.cell, rect)
        step = CLOCK_SECONDS if "%S" in self.format else CLOCK_MINUTES
        buf.refresh = step if buf.refresh is None else min(buf.refresh, step)


class Header(Component):
    """Standard header: [spinner] title · subtitle ............ right  clock.

        Header("app", "3 tasks", right="v1.2", busy=m.saving, clock=True)

    `busy=True` shows a spinner that turns by itself; `clock=True` shows the current time (or pass a format,
    e.g. `clock="%H:%M"`). `solid=True` draws a bar from edge to edge (`$surface`) with the title as a block.
    """

    __slots__ = ("busy", "clock", "right", "solid", "subtitle", "title")

    def __init__(self, title: str, subtitle: str | None = None, *, right: Any = None, busy: bool = False,
                 clock: bool | str = False, solid: bool | None = None, **layout) -> None:
        super().__init__(**layout)
        self.solid = is_solid(solid)
        self.busy = busy
        self.clock = clock
        self.title = title
        self.subtitle = subtitle
        self.right = right

    def build(self) -> Node:
        parts: list = []
        if self.busy:
            parts += [Spinner(), Text(" ")]
        title = (f" {self.title} ", "bold $bg on $primary") if self.solid else (self.title, "bold $primary")
        parts.append(Text(title, (f" · {self.subtitle}" if self.subtitle else "", "$muted"), wrap=False))
        parts += [Spacer(), Text("  ")]  # the right side never touches the title, however narrow
        if self.right is not None:
            right = self.right
            parts.append(right if isinstance(right, Node) else Text(str(right), style="$muted", wrap=False))
        if self.clock:
            parts += [Text("  "), Clock(self.clock) if isinstance(self.clock, str) else Clock()]
        return Box(Row(*parts), style="on $surface") if self.solid else Row(*parts)
