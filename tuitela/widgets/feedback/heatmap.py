"""Heatmap: values per day (or any grid) as shaded cells. A value that is not finite (NaN, infinity) is left blank."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import Union

from ...render.anim import gradient
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import Node
from ...render.style import Style

# ---------------------------------------------------------------- heatmap

LEVELS = 5  # map shades (the first one is "zero")
CELL = "■"
CELL_WIDTH = 2  # small square + space
DAYS_IN_WEEK = 7
HeatValues = Union[Mapping[date, float], Sequence[Sequence[float]]]


def _grid_from_days(values: Mapping[date, float]) -> list[list[float | None]]:
    """One column per week (Monday to Sunday), as on GitHub. Days outside the range are None."""
    first, last = min(values), max(values)
    start = first - timedelta(days=first.weekday())
    weeks = (last - start).days // DAYS_IN_WEEK + 1
    grid: list[list[float | None]] = [[None] * weeks for _ in range(DAYS_IN_WEEK)]
    for week in range(weeks):
        for weekday in range(DAYS_IN_WEEK):
            day = start + timedelta(days=week * DAYS_IN_WEEK + weekday)
            if first <= day <= last:
                grid[weekday][week] = values.get(day, 0)
    return grid


class Heatmap(Node):
    """Heatmap in the style of GitHub contributions. Accepts {date: value} or a grid (rows of values).

        Heatmap({date(2024, 1, 1): 3, date(2024, 1, 2): 7}, colors=("$surface", "$success"))
    """

    __slots__ = ("colors", "grid")

    def __init__(self, values: HeatValues, *, colors: Sequence[str] = ("$surface", "$success"), **layout) -> None:
        super().__init__(**layout)
        if not colors:
            raise ValueError("Heatmap: pass at least one color")
        rows = (_grid_from_days(values) if values else ()) if isinstance(values, Mapping) else values
        grid: list[list[float | None]] = [[v if v is None or math.isfinite(v) else None for v in r] for r in rows]
        if any(v is not None and v < 0 for r in grid for v in r):
            raise ValueError("Heatmap: values cannot be negative")
        self.grid, self.colors = grid, gradient(colors, LEVELS)

    def _level(self, value: float, top: float) -> int:
        return 0 if value <= 0 or top <= 0 else max(1, math.ceil(value / top * (LEVELS - 1)))

    def _measure(self, max_w: int) -> tuple[int, int]:
        cols = max((len(r) for r in self.grid), default=0)
        return min(max_w, max(0, cols * CELL_WIDTH - 1)), len(self.grid)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        top = max((v for r in self.grid for v in r if v is not None), default=0)
        for r, values in enumerate(self.grid[: rect.h]):
            for c, value in enumerate(values):
                if value is not None:
                    color = self.colors[self._level(value, top)]
                    buf.put(rect.x + c * CELL_WIDTH, rect.y + r, CELL, Style(fg=color).cell, rect)
