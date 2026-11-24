"""Geometry: the rectangle used by nodes and the buffer."""

from __future__ import annotations

from typing import NamedTuple


def first_shown(index: int, height: int) -> int:
    """The first row shown in `height` rows so that row `index` is visible (scrolled as little as possible)."""
    return max(0, index - height + 1)


class Rect(NamedTuple):
    x: int
    y: int
    w: int
    h: int

    def contains(self, x: int, y: int) -> bool:
        """True when the cell (x, y) is inside the rectangle."""
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h

    def inset(self, top: int, right: int, bottom: int, left: int) -> Rect:
        return Rect(self.x + left, self.y + top, max(0, self.w - left - right), max(0, self.h - top - bottom))
