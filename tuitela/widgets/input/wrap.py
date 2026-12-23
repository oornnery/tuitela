"""Soft wrapping of `TextArea` and `ModalEditor`: where the rows of a line start and which rows are on screen.

    wrap_starts("hello world this is long", 10)              # (0, 6, 12, 20)
    screen_rows(lines_of(text), first, line, col, 80, 24)    # the rows on screen with the cursor's row

A long line is wrapped from its start only as far as the screen needs, and the text's index (`Lines.wraps`) keeps
its rows: an edit wraps again from the row it touched.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterator, Sequence
from functools import lru_cache
from typing import NamedTuple

from ...core.state import LINES_CACHED_FROM, WRAPS_KEPT, Lines, clamp
from ...render.text import char_width, str_width

CURSOR_WIDTH = 1  # cursor columns at the end of the text
WRAP_CHUNK = 4096  # characters of a long line wrapped at once


class WrapRow(NamedTuple):
    """A row on screen: characters `a` to `b` of line number `line`, which is [start, end) in the text."""

    line: int
    start: int
    end: int
    a: int
    b: int

    def holds(self, cursor: int) -> bool:
        """True for the row the cursor is on: the end of a row is on the next one, but for the line's last row."""
        at = cursor - self.start
        return self.a <= at < self.b or at == self.b == self.end - self.start


@lru_cache(maxsize=4096)
def wrap_starts(line: str, width: int) -> tuple[int, ...]:
    """Where each row of `line` soft-wrapped to `width` columns starts: after the last space that fits, else
    at the character that does not fit. One column stays free for the cursor at the end of a row."""
    return tuple(_cut(line, max(1, width - CURSOR_WIDTH)))


def _cut(line: str, room: int) -> list[int]:
    if line.isascii():  # one column each: jump from row to row instead of looking at every character
        return _cut_ascii(line, room)
    starts, used, space = [0], 0, -1
    for i, ch in enumerate(line):
        w = char_width(ch)
        if used + w > room and i > starts[-1]:
            if space >= starts[-1]:
                starts.append(space + 1)
                used = str_width(line[space + 1 : i])
            if used + w > room and i > starts[-1]:  # no space, or a wide character that does not fit after it either
                starts.append(i)
                used = 0
            space = -1
        used += w
        if ch == " ":
            space = i
    return starts


def _cut_ascii(line: str, room: int) -> list[int]:
    starts = [0]
    while starts[-1] + room < len(line):
        edge = starts[-1] + room  # the first character that does not fit
        space = line.rfind(" ", starts[-1], edge)
        starts.append(space + 1 if space >= 0 else edge)
    return starts


def row_starts(index: Lines, start: int, end: int, width: int, col: int, more: int) -> Sequence[int]:
    """`wrap_starts` of the line [start, end) of the text. For a long line, only as far as the row of column `col`
    and the `more` rows after it (each of them with its end known), unless more are known already."""
    if end - start < LINES_CACHED_FROM:
        return wrap_starts(index.text[start:end], width)
    rows = index.wraps.get((start, width))
    if rows is None:
        while len(index.wraps) >= WRAPS_KEPT:
            index.wraps.pop(next(iter(index.wraps)))
        rows = index.wraps[start, width] = [0]
    while len(rows) - bisect_right(rows, col) <= more and _wrap_on(index, start, end, width, rows):
        pass
    return rows


def _wrap_on(index: Lines, start: int, end: int, width: int, rows: list[int]) -> bool:
    """Adds to `rows` the ones in the next chunk of the line; False when its last row is there already."""
    last, size = rows[-1], max(WRAP_CHUNK, 2 * width)
    while True:
        stop = min(end, start + last + size)
        found = _cut(index.text[start + last : stop], max(1, width - CURSOR_WIDTH))
        if len(found) > 1:
            rows += [last + a for a in found[1:]]
            return True
        if stop == end:
            return False
        size *= 2  # a very long run of zero-width characters


def _rows(span: tuple[int, int], line: int, starts: Sequence[int], lo: int, hi: int) -> Iterator[WrapRow]:
    """Rows `lo` to `hi - 1` of a line."""
    start, end = span
    for r in range(lo, min(hi, len(starts))):
        yield WrapRow(line, start, end, starts[r], starts[r + 1] if r + 1 < len(starts) else end - start)


def screen_rows(index: Lines, first: int, line: int, col: int, width: int, height: int) -> list[WrapRow]:
    """The rows on screen: from line `first`, scrolled only as much as the row of the cursor (at `line`, `col`)
    needs to show."""
    spans = list(index.spans(first, line + height))
    rows: list[WrapRow] = []  # up to the cursor's row, from the last line to the first
    for n in range(line, first - 1, -1):
        if len(rows) >= height:
            break
        span = spans[n - first]
        at, more = (col, height - 1) if n == line else (span[1] - span[0], 0)
        starts = row_starts(index, *span, width, at, more)
        upto = bisect_right(starts, at)
        rows = [*_rows(span, n, starts, max(0, upto - height + len(rows)), upto), *rows]
    after = rows[-1].a + 1  # the first column the next row may start at
    for n, span in enumerate(spans[line - first :], start=line):
        need = height - len(rows)
        if need <= 0:
            break
        starts = row_starts(index, *span, width, after, need)
        lo = bisect_right(starts, after - 1)
        rows += _rows(span, n, starts, lo, lo + need)
        after = 0
    return rows


def wrap_top(index: Lines, top: int, line: int, col: int, width: int, height: int) -> int:
    """The first line shown while wrapping at `width`: `top` moved as little as possible so the cursor's row fits
    in `height` rows, starting with a whole line as Vim does (a line taller than the view scrolls inside it)."""
    top = max(0, clamp(top, line - height + 1, line))
    spans = list(index.spans(top, line + 1))
    used = bisect_right(row_starts(index, *spans[-1], width, col, 0), col)
    for n in range(line - 1, top - 1, -1):
        used += len(row_starts(index, *spans[n - top], width, 0, height))
        if used > height:
            return n + 1
    return top
