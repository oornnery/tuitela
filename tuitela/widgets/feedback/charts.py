"""Charts: Sparkline, BarChart, LineChart (braille) and BrailleCanvas.

A value that is not finite (NaN from a 0/0, an infinity) is a gap: it draws nothing and does not set the scale.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from itertools import pairwise

from ...render.buffer import Buffer
from ...render.node import Node, Rect
from ...render.style import Style, StyleLike, as_style
from ...render.text import str_width, truncate

CHART_ROWS = 8
BLOCKS = "▁▂▃▄▅▆▇█"
GAP = " "
VALUE_COLS = 6  # columns kept for a BarChart value, more when its text is wider
SWATCH = "●"
LEGEND_GAP = 2  # columns between legend entries
Format = str | Callable[[float], str]  # "{:.1f} ms" or a named function


def shown(value: float, format: Format) -> str:
    """A value as text: a format string is applied with `str.format`, a function is called."""
    return format.format(value) if isinstance(format, str) else format(value)


def top_of(values: Sequence[float], maximum: float | None) -> float:
    """The scale's top: `maximum`, else the largest finite value (0 when there is none)."""
    if maximum is not None and math.isfinite(maximum):
        return maximum
    return max((v for v in values if math.isfinite(v)), default=0)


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
        top = top_of(vals, self.maximum)
        line = "".join(self._block(v, top) for v in vals)
        buf.put(rect.x, rect.y, line, self.style.cell, rect)

    @staticmethod
    def _block(value: float, top: float) -> str:
        if not math.isfinite(value):
            return GAP
        return BLOCKS[min(7, max(0, int(value / top * 7.999)))] if top > 0 else BLOCKS[0]


class BarChart(Node):
    """Horizontal bars: [("cpu", 0.7), ("mem", 0.4)]. `format` shapes the values: "{:.0%}" or a function."""

    __slots__ = ("format", "items", "maximum")

    def __init__(self, items: Sequence[tuple[str, float]], *, maximum: float | None = None, format: Format = "{:g}",
                 style: StyleLike = "$primary", **layout) -> None:
        super().__init__(style, **layout)
        self.items = items
        self.maximum = maximum
        self.format = format

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, len(self.items)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        label_w = min(max((str_width(k) for k, _ in self.items), default=0), rect.w // 3)
        top = top_of([v for _, v in self.items], self.maximum)
        texts = [shown(v, self.format) for _, v in self.items]
        bar_w = max(0, rect.w - label_w - 2 - max([VALUE_COLS, *(str_width(t) for t in texts)]))
        muted = Style(fg="$muted").cell
        for i, (k, v) in enumerate(self.items[: rect.h]):
            y = rect.y + i
            buf.put(rect.x, y, truncate(k, label_w), muted, rect)
            eighths = max(0, round(bar_w * 8 * min(1.0, v / top))) if top > 0 and math.isfinite(v) else 0
            bar = "█" * (eighths // 8) + (BLOCKS[eighths % 8 - 1] if eighths % 8 else "")
            x = buf.put(rect.x + label_w + 1, y, bar, self.style.cell, rect)
            buf.put(x + 1, y, texts[i], muted, rect)

# ---------------------------------------------------------------- braille


def line_points(x0: float, y0: float, x1: float, y1: float) -> tuple[tuple[int, int], ...]:
    """Points of a straight line (Bresenham), both ends included."""
    x0, y0, x1, y1 = round(x0), round(y0), round(x1), round(y1)
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    out = []
    while True:
        out.append((x0, y0))
        if x0 == x1 and y0 == y1:
            return tuple(out)
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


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
        for x, y in line_points(x0, y0, x1, y1):
            self.set(x, y)

    def rows_text(self) -> list[str]:
        return ["".join(chr(0x2800 + c) for c in r) for r in self.cells]


def _plotted(series: Sequence[float], cols: int, rows: int, lo: float, hi: float) -> BrailleCanvas:
    """One series drawn as a line on a canvas of `cols` x `rows` cells, `lo` at the bottom and `hi` at the top."""
    canvas = BrailleCanvas(cols, rows)
    pts = [(round(j * (canvas.w - 1) / (len(series) - 1)),
            round((1 - (v - lo) / (hi - lo)) * (canvas.h - 1))) if math.isfinite(v) else None
           for j, v in enumerate(series)]
    for a, b in pairwise(pts):
        if a is not None and b is not None:  # a gap breaks the line
            canvas.line(*a, *b)
    return canvas

class LineChart(Node):
    """Line chart with braille dots. Several series, each with its own color.

        LineChart([cpu, memory], colors=("$primary", "$secondary"), legend=("cpu", "memory"), format="{:.0f}%")

    `format` shapes the axis labels; `legend` is one name per series, in a row under the chart.
    """

    __slots__ = ("colors", "format", "labels", "legend", "maximum", "minimum", "series")

    def __init__(self, series: Sequence[Sequence[float]], *, colors: Sequence[StyleLike] = ("$primary",),
                 minimum: float | None = None, maximum: float | None = None, labels: bool = True,
                 format: Format = "{:g}", legend: Sequence[str] = (), **layout) -> None:
        super().__init__(**layout)
        self.series = [list(s) for s in series]
        self.colors = colors
        self.minimum = minimum
        self.maximum = maximum
        self.labels = labels
        self.format = format
        self.legend = tuple(legend)

    def _range(self) -> tuple[float, float]:
        values = [v for s in self.series for v in s if math.isfinite(v)]
        lo = self.minimum if self.minimum is not None and math.isfinite(self.minimum) else min(values, default=0)
        hi = self.maximum if self.maximum is not None and math.isfinite(self.maximum) else max(values, default=1)
        return lo, hi if hi > lo else lo + 1

    def _label_w(self) -> int:
        lo, hi = self._range()
        return max(str_width(shown(lo, self.format)), str_width(shown(hi, self.format))) + 1 if self.labels else 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, CHART_ROWS + (1 if self.legend else 0)

    def _draw_legend(self, buf: Buffer, rect: Rect, x: int) -> None:
        muted = Style(fg="$muted").cell
        for i, name in enumerate(self.legend):
            x = buf.put(x, rect.y + rect.h - 1, SWATCH, as_style(self.colors[i % len(self.colors)]).cell, rect)
            x = buf.put(x + 1, rect.y + rect.h - 1, name, muted, rect) + LEGEND_GAP

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lo, hi = self._range()
        lw = self._label_w()
        plot_h = rect.h - 1 if self.legend and rect.h > 1 else rect.h
        if self.legend:
            self._draw_legend(buf, rect, rect.x + lw)
        if self.labels:
            muted = Style(fg="$muted").cell
            buf.put(rect.x, rect.y, shown(hi, self.format).rjust(lw - 1), muted, rect)
            buf.put(rect.x, rect.y + plot_h - 1, shown(lo, self.format).rjust(lw - 1), muted, rect)
        for i, s in enumerate(self.series):
            if len(s) >= 2:
                self._draw_series(buf, rect, s, as_style(self.colors[i % len(self.colors)]).cell, (lo, hi, lw, plot_h))

    @staticmethod
    def _draw_series(buf: Buffer, rect: Rect, s: list[float], cell, scale: tuple[float, float, int, int]) -> None:
        lo, hi, lw, plot_h = scale
        for r, line in enumerate(_plotted(s, max(1, rect.w - lw), plot_h, lo, hi).rows_text()):
            for c, ch in enumerate(line):
                if ch != "⠀":  # an empty cell does not erase the previous series
                    buf.put(rect.x + lw + c, rect.y + r, ch, cell, rect)
