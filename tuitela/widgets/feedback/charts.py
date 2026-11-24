"""Charts: Sparkline, BarChart, LineChart (braille) and BrailleCanvas."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise

from ...render.buffer import Buffer
from ...render.node import Node, Rect
from ...render.style import Style, StyleLike, as_style
from ...render.text import str_width, truncate

BLOCKS = "▁▂▃▄▅▆▇█"


class Sparkline(Node):
    """Mini chart ▁▂▅▇ of the most recent values that fit the width."""

    __slots__ = ("maximum", "values")

    def __init__(self, values: Sequence[float], *, maximum: float | None = None,
                 style: StyleLike = "$primary", **layout) -> None:
        super().__init__(style, **layout)
        self.values = values
        self.maximum = maximum

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, len(self.values)), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        vals = list(self.values)[-rect.w :]
        top = self.maximum if self.maximum is not None else max(vals, default=0)
        if top <= 0:
            line = BLOCKS[0] * len(vals)
        else:
            line = "".join(BLOCKS[min(7, max(0, int(v / top * 7.999)))] for v in vals)
        buf.put(rect.x, rect.y, line, self.style.cell, rect)


class BarChart(Node):
    """Horizontal bars: [("cpu", 0.7), ("mem", 0.4)]."""

    __slots__ = ("items", "maximum")

    def __init__(self, items: Sequence[tuple[str, float]], *, maximum: float | None = None,
                 style: StyleLike = "$primary", **layout) -> None:
        super().__init__(style, **layout)
        self.items = items
        self.maximum = maximum

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, len(self.items)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        label_w = min(max((str_width(k) for k, _ in self.items), default=0), rect.w // 3)
        top = self.maximum if self.maximum is not None else max((v for _, v in self.items), default=0)
        bar_w = max(0, rect.w - label_w - 8)
        muted = Style(fg="$muted").cell
        for i, (k, v) in enumerate(self.items[: rect.h]):
            y = rect.y + i
            buf.put(rect.x, y, truncate(k, label_w), muted, rect)
            eighths = round(bar_w * 8 * (v / top)) if top > 0 else 0
            bar = "█" * (eighths // 8) + (BLOCKS[eighths % 8 - 1] if eighths % 8 else "")
            x = buf.put(rect.x + label_w + 1, y, bar, self.style.cell, rect)
            buf.put(x + 1, y, f"{v:g}", muted, rect)

# ---------------------------------------------------------------- braille

# bit of each dot in a braille character (column, row) -> offset from U+2800
_DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))


class BrailleCanvas:
    """Dot grid with a 2x4 resolution per cell."""

    def __init__(self, cols: int, rows: int) -> None:
        self.cols, self.rows = cols, rows
        self.w, self.h = cols * 2, rows * 4
        self.cells = [[0] * cols for _ in range(rows)]

    def set(self, x: int, y: int) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.cells[y // 4][x // 2] |= _DOTS[y % 4][x % 2]

    def line(self, x0: int, y0: int, x1: int, y1: int) -> None:
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self.set(x0, y0)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def rows_text(self) -> list[str]:
        return ["".join(chr(0x2800 + c) for c in r) for r in self.cells]


class LineChart(Node):
    """Line chart with braille dots. Several series, each with its own color.

        LineChart([cpu, memory], colors=("$primary", "$secondary"), labels=True)
    """

    __slots__ = ("colors", "labels", "maximum", "minimum", "series")

    def __init__(self, series: Sequence[Sequence[float]], *, colors: Sequence[StyleLike] = ("$primary",),
                 minimum: float | None = None, maximum: float | None = None, labels: bool = True,
                 **layout) -> None:
        super().__init__(**layout)
        self.series = [list(s) for s in series]
        self.colors = colors
        self.minimum = minimum
        self.maximum = maximum
        self.labels = labels

    def _range(self) -> tuple[float, float]:
        values = [v for s in self.series for v in s]
        lo = self.minimum if self.minimum is not None else min(values, default=0)
        hi = self.maximum if self.maximum is not None else max(values, default=1)
        return lo, hi if hi > lo else lo + 1

    def _label_w(self) -> int:
        lo, hi = self._range()
        return max(len(f"{lo:g}"), len(f"{hi:g}")) + 1 if self.labels else 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 8

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lo, hi = self._range()
        lw = self._label_w()
        cols = max(1, rect.w - lw)
        if self.labels:
            muted = Style(fg="$muted").cell
            buf.put(rect.x, rect.y, f"{hi:g}".rjust(lw - 1), muted, rect)
            buf.put(rect.x, rect.y + rect.h - 1, f"{lo:g}".rjust(lw - 1), muted, rect)
        for i, s in enumerate(self.series):
            if len(s) < 2:
                continue
            canvas = BrailleCanvas(cols, rect.h)
            pts = [(round(j * (canvas.w - 1) / (len(s) - 1)),
                    round((1 - (v - lo) / (hi - lo)) * (canvas.h - 1))) for j, v in enumerate(s)]
            for (x0, y0), (x1, y1) in pairwise(pts):
                canvas.line(x0, y0, x1, y1)
            cell = as_style(self.colors[i % len(self.colors)]).cell
            for r, line in enumerate(canvas.rows_text()):
                for c, ch in enumerate(line):
                    if ch != "⠀":  # an empty cell does not erase the previous series
                        buf.put(rect.x + lw + c, rect.y + r, ch, cell, rect)
