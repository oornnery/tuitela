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

    def intersect(self, other: Rect) -> Rect:
        """The part of this rectangle inside `other` (empty, with no width or height, when they do not meet)."""
        x0, y0 = max(self.x, other.x), max(self.y, other.y)
        x1, y1 = min(self.x + self.w, other.x + other.w), min(self.y + self.h, other.y + other.h)
        return Rect(x0, y0, max(0, x1 - x0), max(0, y1 - y0))

    def inset(self, top: int, right: int, bottom: int, left: int) -> Rect:
        return Rect(self.x + left, self.y + top, max(0, self.w - left - right), max(0, self.h - top - bottom))
