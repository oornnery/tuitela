"""Toasts: the short messages (`Toast`, from `toast(...)`) stacked in a corner, each one in a box."""

from __future__ import annotations

from collections.abc import Sequence

from ...core.effects import Toast
from ...layout.box import Box
from ...render.anim import again, clock
from ...render.buffer import Buffer
from ...render.node import Col, Node, Rect, Text
from ...render.options import Horizontal, ToastPlace, Vertical
from ...render.style import Style

_TOAST_COLORS = {"info": "$primary", "success": "$success", "warning": "$warning", "error": "$error"}
# where `App(toasts=...)` puts the stack: (align, valign) of an `Align`
PLACES: dict[ToastPlace, tuple[Horizontal, Vertical]] = {
    "bottom-right": ("right", "bottom"), "top-right": ("right", "top"), "top-left": ("left", "top"),
    "bottom-left": ("left", "bottom"), "top": ("center", "top"), "bottom": ("center", "bottom"),
}
BAR_FPS = 10  # frames a second while a bar runs down
BAR_LEFT, BAR_GONE = "━", "─"


class TimeLeft(Node):
    """A line that runs down with the time a toast has left: `seconds` from `shown` on the App's clock. Full
    without an App, or for a toast the App did not show (`shown` 0: one drawn by hand)."""

    __slots__ = ("color", "seconds", "shown")

    def __init__(self, shown: float, seconds: float, color: str) -> None:
        super().__init__()
        self.shown, self.seconds, self.color = shown, seconds, color

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        now = clock(buf)
        left = 1.0
        if now is not None and self.shown and self.seconds > 0:
            left = max(0.0, min(1.0, 1 - (now - self.shown) / self.seconds))
            again(buf, 1 / BAR_FPS)
        cells = round(rect.w * left)
        end = buf.put(rect.x, rect.y, BAR_LEFT * cells, Style(fg=self.color).cell, rect)
        buf.put(end, rect.y, BAR_GONE * (rect.w - cells), Style(fg="$border").cell, rect)


class Toasts(Node):
    """Notification stack: a box per toast, its border in the color of the kind, the title on the top border
    and the subtitle on the bottom one. Place it with `Align(Toasts(...), "right", "bottom")` inside `Layers`.
    `bar=True` adds a line under each message that runs down with the time the toast has left."""

    __slots__ = ("bar", "items", "toast_width")

    def __init__(self, items: Sequence[Toast], *, width: int = 40, bar: bool = False, **layout) -> None:
        super().__init__(**layout)
        self.items = items
        self.toast_width = width
        self.bar = bar

    def _stack(self) -> Col:
        boxes = []
        for t in self.items:
            color = _TOAST_COLORS.get(t.kind, "$primary")
            body = Col(Text(t.message), TimeLeft(t.shown, t.seconds, color)) if self.bar else Text(t.message)
            boxes.append(Box(body, border=True, border_style=color, padding=(0, 1), title=t.title,
                             title_style=f"bold {color}", subtitle=t.subtitle, style="$fg on $surface"))
        return Col(*boxes)

    def _measure(self, max_w: int) -> tuple[int, int]:
        w = min(self.toast_width, max_w)
        return w, self._stack().measure(w)[1]

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._stack().render(buf, rect)
