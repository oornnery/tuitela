"""BigText (block font) and Shimmer (a glow sweeping across text)."""

from __future__ import annotations

from collections.abc import Sequence

from ...render.anim import blend, frame_now, gradient
from ...render.buffer import Buffer
from ...render.font import ROWS, SMALL, glyph
from ...render.node import Node, Rect
from ...render.style import Style, StyleLike
from ...render.text import str_width

# ---------------------------------------------------------------- big text

BIG_HEIGHT = ROWS
SHIMMER_WIDTH = 4  # half width of the glow, in characters
SHIMMER_FPS = 12  # frames per second of a Shimmer that drives itself
_BLOCKS = str.maketrans("#.", "█ ")  # font pixels as block characters


class BigText(Node):
    """Big block text (digits, unaccented letters, : . - %). With `colors`, a gradient per column."""

    __slots__ = ("colors", "text")

    def __init__(self, text: str, *, style: StyleLike = "$primary", colors: Sequence[str] | None = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        self.text = text.upper()
        self.colors = colors

    def _lines(self) -> list[str]:
        glyphs = [glyph(ch, SMALL) for ch in self.text]
        return [" ".join(g[r] for g in glyphs).translate(_BLOCKS) for r in range(BIG_HEIGHT)]

    def _measure(self, max_w: int) -> tuple[int, int]:
        return str_width(self._lines()[0]) if self.text else 0, BIG_HEIGHT

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lines = self._lines()
        width = len(lines[0]) if lines else 0
        colors = gradient(self.colors, width) if self.colors else None
        for r, line in enumerate(lines[: rect.h]):
            if colors is None:
                buf.put(rect.x, rect.y + r, line, self.style.cell, rect)
                continue
            for c, ch in enumerate(line):
                if ch != " ":
                    buf.put(rect.x + c, rect.y + r, ch, Style(fg=colors[c]).cell, rect)


class Shimmer(Node):
    """Text with a glow passing through it (good for "loading…"). `Shimmer("loading…")` sweeps by itself on the
    App's clock for as long as it is shown."""

    __slots__ = ("base", "glow", "text")

    def __init__(self, text: str, *, base: str = "$muted", glow: str = "$fg", **layout) -> None:
        super().__init__(**layout)
        self.text, self.base, self.glow = text, base, glow

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, str_width(self.text)), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        span = len(self.text) + SHIMMER_WIDTH * 2
        center = frame_now(buf, SHIMMER_FPS) % span - SHIMMER_WIDTH
        for i, ch in enumerate(self.text[: rect.w]):
            near = max(0.0, 1 - abs(i - center) / SHIMMER_WIDTH)
            buf.put(rect.x + i, rect.y, ch, Style(fg=blend(self.base, self.glow, near)).cell, rect)
