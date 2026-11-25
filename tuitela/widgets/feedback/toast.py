"""Toasts: the short messages (`Toast`, from `toast(...)`) stacked in a corner, each one in a box."""

from __future__ import annotations

from collections.abc import Sequence

from ...core.effects import Toast
from ...layout.box import Box
from ...render.buffer import Buffer
from ...render.node import Col, Node, Rect, Text

_TOAST_COLORS = {"info": "$primary", "success": "$success", "warning": "$warning", "error": "$error"}


class Toasts(Node):
    """Notification stack: a box per toast, its border in the color of the kind, the title on the top border
    and the subtitle on the bottom one. Place it with `Align(Toasts(...), "right", "bottom")` inside `Layers`."""

    __slots__ = ("items", "toast_width")

    def __init__(self, items: Sequence[Toast], *, width: int = 40, **layout) -> None:
        super().__init__(**layout)
        self.items = items
        self.toast_width = width

    def _stack(self) -> Col:
        boxes = []
        for t in self.items:
            color = _TOAST_COLORS.get(t.kind, "$primary")
            boxes.append(Box(Text(t.message), border=True, border_style=color, padding=(0, 1), title=t.title,
                             title_style=f"bold {color}", subtitle=t.subtitle, style="$fg on $surface"))
        return Col(*boxes)

    def _measure(self, max_w: int) -> tuple[int, int]:
        w = min(self.toast_width, max_w)
        return w, self._stack().measure(w)[1]

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._stack().render(buf, rect)
