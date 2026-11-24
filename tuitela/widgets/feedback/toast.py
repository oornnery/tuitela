"""Toast and Toasts: short messages stacked in a corner."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ...render.buffer import Buffer
from ...render.node import Node, Rect, Text
from ...render.style import Style


@dataclass(frozen=True)
class Toast:
    message: str
    kind: str = "info"  # info, success, warning, error
    title: str | None = None
    id: int = 0


_TOAST_COLORS = {"info": "$primary", "success": "$success", "warning": "$warning", "error": "$error"}


class Toasts(Node):
    """Notification stack. Place it with `Overlay(Toasts(...), align="right", valign="bottom")`."""

    __slots__ = ("items", "toast_width")

    def __init__(self, items: Sequence[Toast], *, width: int = 40, **layout) -> None:
        super().__init__(**layout)
        self.items = items
        self.toast_width = width

    def _texts(self, w: int) -> list[Text]:
        out = []
        for t in self.items:
            color = _TOAST_COLORS.get(t.kind, "$primary")
            parts = [(f"{t.title}\n", f"bold {color}")] if t.title else []
            out.append(Text(*parts, t.message, style=Style(bg="$surface", fg="$fg")))
        return out

    def _measure(self, max_w: int) -> tuple[int, int]:
        w = min(self.toast_width, max_w)
        hs = [t.measure(w - 3)[1] + 2 for t in self._texts(w)]
        return w, sum(hs) + max(0, len(hs) - 1)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        y = rect.y
        for toast, t in zip(self.items, self._texts(rect.w), strict=True):
            h = t.measure(rect.w - 3)[1] + 2
            area = Rect(rect.x, y, rect.w, min(h, rect.y + rect.h - y))
            buf.fill(area, " ", Style(fg="$fg", bg="$surface").cell)
            bar = Style(fg=_TOAST_COLORS.get(toast.kind, "$primary"), bg="$surface").cell
            for yy in range(area.y, area.y + area.h):
                buf.put(area.x, yy, "▌", bar, area)
            t.render(buf, area.inset(1, 1, 1, 2))
            y += h + 1
