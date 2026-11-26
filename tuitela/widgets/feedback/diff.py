"""Diff: the line differences between two texts, unified or side by side."""

from __future__ import annotations

import difflib
from itertools import zip_longest

from ...render.buffer import Buffer
from ...render.node import Node, Rect
from ...render.style import Style
from ...render.text import str_width

Half = tuple[int, str, str] | None  # (line number, sign, text) of one side of a row; None: nothing on that side
SIGN_STYLES = {"-": Style(fg="$error"), "+": Style(fg="$success"), " ": Style(fg="$muted")}
HUNK = Style(fg="$secondary")
DIVIDER = "│ "  # between the halves, with room before the new text


def _hunk(group: list[tuple[str, int, int, int, int]]) -> str:
    """The "@@ -1,4 +1,5 @@" header of a group of changes."""
    i1, j1, i2, j2 = group[0][1], group[0][3], group[-1][2], group[-1][4]
    return f"@@ -{i1 + 1},{i2 - i1} +{j1 + 1},{j2 - j1} @@"


def _split(old: list[str], new: list[str], context: int) -> tuple[str | tuple[Half, Half], ...]:
    """The rows of a side by side diff: a hunk header (text), or the old and the new half of a line."""
    rows: list[str | tuple[Half, Half]] = []
    for group in difflib.SequenceMatcher(None, old, new, autojunk=False).get_grouped_opcodes(context):
        rows.append(_hunk(group))
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                pairs = zip(range(i1, i2), range(j1, j2), strict=True)
                rows += [((i + 1, " ", old[i]), (j + 1, " ", new[j])) for i, j in pairs]
                continue
            left = [(i + 1, "-", old[i]) for i in range(i1, i2)]
            right = [(j + 1, "+", new[j]) for j in range(j1, j2)]
            rows += zip_longest(left, right)
    return tuple(rows)


class Diff(Node):
    """Difference between two texts, line by line (+ green, - red). `side_by_side=True` puts the old text on the
    left and the new one on the right, with line numbers, changed lines face to face."""

    __slots__ = ("digits", "lines", "rows", "side_by_side")

    def __init__(self, old: str, new: str, *, context: int = 3, side_by_side: bool = False, **layout) -> None:
        super().__init__(**layout)
        self.side_by_side = side_by_side
        a, b = old.splitlines(), new.splitlines()
        if side_by_side:
            self.lines: list[str] = []
            self.rows = _split(a, b, context)
            self.digits = len(str(max(len(a), len(b), 1)))
        else:
            diff = difflib.unified_diff(a, b, "before", "after", n=context, lineterm="")
            self.lines = list(diff)[2:]  # without the ---/+++ header
            self.rows, self.digits = (), 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        if not self.side_by_side:
            return max((str_width(line) for line in self.lines), default=0), len(self.lines)
        texts = (half[2] for row in self.rows if isinstance(row, tuple) for half in row if half is not None)
        half = self.digits + 3 + max((str_width(text) for text in texts), default=0)  # "12 - text"
        return 2 * half + len(DIVIDER), len(self.rows)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.side_by_side:
            self._render_split(buf, rect)
            return
        for i, line in enumerate(self.lines[: rect.h]):
            if line.startswith("@@"):
                st = HUNK
            elif line.startswith("+"):
                st = Style(fg="$success", bg=None)
            elif line.startswith("-"):
                st = Style(fg="$error")
            else:
                st = Style(fg="$muted")
            buf.put(rect.x, rect.y + i, line, st.cell, rect)

    def _render_split(self, buf: Buffer, rect: Rect) -> None:
        half, gap = (rect.w - len(DIVIDER)) // 2, len(DIVIDER)
        left, right = Rect(rect.x, rect.y, half, rect.h), Rect(rect.x + half + gap, rect.y, rect.w - half - gap, rect.h)
        divider = Style(fg="$border").cell
        for i, row in enumerate(self.rows[: rect.h]):
            y = rect.y + i
            if isinstance(row, str):
                buf.put(rect.x, y, row, HUNK.cell, rect)
                continue
            self._half(buf, left, y, row[0])
            buf.put(rect.x + half, y, DIVIDER, divider, rect)
            self._half(buf, right, y, row[1])

    def _half(self, buf: Buffer, clip: Rect, y: int, half: Half) -> None:
        if half is not None:
            number, sign, text = half
            buf.put(clip.x, y, f"{number:>{self.digits}} {sign} {text}", SIGN_STYLES[sign].cell, clip)
