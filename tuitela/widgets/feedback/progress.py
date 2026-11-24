"""Progress: a progress bar."""

from __future__ import annotations

from collections.abc import Sequence

from ...render.anim import gradient as make_gradient
from ...render.buffer import Buffer
from ...render.node import Node, Rect
from ...render.style import Style, StyleLike


class Progress(Node):
    """Progress bar (0.0 to 1.0). `label=True` shows the percentage next to it.
    `gradient=("$primary", "$success")` paints the filled part as a gradient."""

    __slots__ = ("empty", "fill", "gradient", "label", "ratio")

    def __init__(self, ratio: float, *, style: StyleLike = "$primary", label: bool = False,
                 fill: str = "━", empty: str = "─", gradient: Sequence[str] | None = None, **layout) -> None:
        super().__init__(style, **layout)
        self.ratio = min(1.0, max(0.0, ratio))
        self.label = label
        self.fill = fill
        self.empty = empty
        self.gradient = gradient

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, 20), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        w = rect.w - (5 if self.label else 0)
        n = round(max(0, w) * self.ratio)
        if self.gradient:
            for i, color in enumerate(make_gradient(self.gradient, max(1, w))[:n]):
                buf.put(rect.x + i, rect.y, self.fill, Style(fg=color).cell, rect)
        else:
            buf.put(rect.x, rect.y, self.fill * n, self.style.cell, rect)
        buf.put(rect.x + n, rect.y, self.empty * (w - n), Style(fg="$border").cell, rect)
        if self.label:
            buf.put(rect.x + w + 1, rect.y, f"{self.ratio:4.0%}", Style(fg="$muted").cell, rect)
