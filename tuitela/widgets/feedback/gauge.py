"""Gauge: a braille arc.

    Gauge(m.cpu / 100, label="cpu")
"""

from __future__ import annotations

import math

from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import Node
from ...render.style import Style, StyleLike
from ...render.text import str_width
from .charts import BrailleCanvas

# ---------------------------------------------------------------- gauge

GAUGE_WIDTH = 20  # columns when there is room
DOTS_PER_ROW = 4
ARC_THICKNESS = 2  # in braille dots


class Gauge(Node):
    """Half-arc gauge drawn with braille; the filled part uses `style`, the rest `$border`.

        Gauge(0.72, label="cpu", style="$warning")
    """

    __slots__ = ("label", "ratio")

    def __init__(self, ratio: float, *, label: str = "", style: StyleLike = "$primary", **layout) -> None:
        super().__init__(style, **layout)
        if not 0 <= ratio <= 1:
            raise ValueError(f"Gauge: ratio must be between 0 and 1 (got {ratio})")
        self.ratio, self.label = ratio, label

    @staticmethod
    def _rows(cols: int) -> int:
        return math.ceil(cols / DOTS_PER_ROW)  # radius (cols - 1) dots + the base row

    def _measure(self, max_w: int) -> tuple[int, int]:
        w = min(max_w, GAUGE_WIDTH)
        return w, self._rows(w) + 1

    def _arc(self, cols: int, rows: int, until: float) -> BrailleCanvas:
        canvas = BrailleCanvas(cols, rows)
        radius = cols - 1
        center_x, center_y = (canvas.w - 1) / 2, radius
        samples = max(1, round(math.pi * radius * 2))
        for i in range(round(samples * until) + 1):
            angle = math.pi * (1 - i / samples)
            for r in range(radius - ARC_THICKNESS + 1, radius + 1):
                canvas.set(round(center_x + r * math.cos(angle)), round(center_y - r * math.sin(angle)))
        return canvas

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cols, rows = rect.w, min(self._rows(rect.w), max(0, rect.h - 1))
        back, full = self._arc(cols, rows, 1.0), self._arc(cols, rows, self.ratio) if self.ratio else None
        empty, on = Style(fg="$border").cell, self.style.cell
        for r, line in enumerate(back.rows_text()):
            filled = full.cells[r] if full else [0] * cols
            for c, ch in enumerate(line):
                if filled[c]:  # the cell's other arc dots too: a cell where the fill ends would show a hole
                    buf.put(rect.x + c, rect.y + r, chr(0x2800 + (filled[c] | back.cells[r][c])), on, rect)
                elif ch != "⠀":
                    buf.put(rect.x + c, rect.y + r, ch, empty, rect)
        text = f"{self.label} {self.ratio:.0%}".strip()
        x = rect.x + max(0, (rect.w - str_width(text)) // 2)
        buf.put(x, rect.y + rows, text, (self.style | Style(bold=True)).cell, rect)
