"""Diff: the line differences between two texts."""

from __future__ import annotations

import difflib

from ...render.buffer import Buffer
from ...render.node import Node, Rect
from ...render.style import Style
from ...render.text import str_width


class Diff(Node):
    """Difference between two texts, line by line (+ green, - red)."""

    __slots__ = ("lines",)

    def __init__(self, old: str, new: str, *, context: int = 3, **layout) -> None:
        super().__init__(**layout)
        diff = difflib.unified_diff(old.splitlines(), new.splitlines(), "before", "after", n=context, lineterm="")
        self.lines = list(diff)[2:]  # without the ---/+++ header

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max((str_width(line) for line in self.lines), default=0), len(self.lines)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        for i, line in enumerate(self.lines[: rect.h]):
            if line.startswith("@@"):
                st = Style(fg="$secondary")
            elif line.startswith("+"):
                st = Style(fg="$success", bg=None)
            elif line.startswith("-"):
                st = Style(fg="$error")
            else:
                st = Style(fg="$muted")
            buf.put(rect.x, rect.y + i, line, st.cell, rect)
