"""Geometry: the rectangle used by nodes and the buffer."""

from __future__ import annotations

from typing import NamedTuple


class Rect(NamedTuple):
    x: int
    y: int
    w: int
    h: int

    def inset(self, top: int, right: int, bottom: int, left: int) -> Rect:
        return Rect(self.x + left, self.y + top, max(0, self.w - left - right), max(0, self.h - top - bottom))
