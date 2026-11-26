"""Where a `Table` puts its cells: the columns shown (the fixed ones, then the scrolled ones), the rows shown (the
fixed ones, then the scrolled ones) and the lines of its grid. Pure functions over widths and counts: only what
fits on screen is walked, never every row."""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple, get_args

from ...render.geometry import first_shown
from ...render.options import Border, TableGrid
from ...render.style import BORDERS

GRIDS = get_args(TableGrid)
TOP, MIDDLE, BOTTOM = 0, 1, 2  # the lines of a full grid: over the header, between rows, under the last row
EDGE_LEAD = 2  # "│ " before the first cell of a full grid
EDGE_SEP = 3  # " │ " between two cells of a full grid
EDGE_TRAIL = 2  # " │" after the last cell
RULE = "─"  # the line under the header of the grids with no edges

# the joints of each border: (top, bottom, left, right, cross)
TEES: dict[Border, tuple[str, str, str, str, str]] = {
    "rounded": ("┬", "┴", "├", "┤", "┼"),
    "square": ("┬", "┴", "├", "┤", "┼"),
    "double": ("╦", "╩", "╠", "╣", "╬"),
    "heavy": ("┳", "┻", "┣", "┫", "╋"),
    "ascii": ("+", "+", "+", "+", "+"),
    "dashed": ("┬", "┴", "├", "┤", "┼"),
    "dotted": ("┬", "┴", "├", "┤", "┼"),
}


class Lines(NamedTuple):
    """The lines a grid draws."""

    edges: bool  # a border around the table and a line between the columns
    between: bool  # a line between two rows
    rules: bool  # a line under the header and over the footer


LINES: dict[str, Lines] = {
    "none": Lines(edges=False, between=False, rules=False),
    "header": Lines(edges=False, between=False, rules=True),
    "lines": Lines(edges=False, between=True, rules=True),
    "full": Lines(edges=True, between=True, rules=True),
    "rounded": Lines(edges=True, between=True, rules=True),
}


def leftmost(widths: Sequence[int], fixed: int, room: int, sep: int, last: int) -> int:
    """The first scrolled column that still shows column `last` whole in `room` columns (scrolled as little as
    possible); `fixed` when `last` is a fixed column or everything up to it fits."""
    if last < fixed:
        return fixed
    first, used = last, widths[last]
    while first - 1 >= fixed and used + sep + widths[first - 1] <= room:
        first -= 1
        used += sep + widths[first]
    return first


def place_columns(widths: Sequence[int], fixed: int, first: int, x: int, end: int,
                  sep: int) -> tuple[tuple[int, int, int], ...]:
    """(column, x, width) of each column shown from `x` to `end`: the fixed ones, then from `first` on."""
    out = []
    for column in (*range(min(fixed, len(widths))), *range(first, len(widths))):
        if x >= end:
            break
        out.append((column, x, widths[column]))
        x += widths[column] + sep
    return tuple(out)


def row_window(index: int, count: int, fixed: int, fit: int, follow: bool) -> tuple[int, int, int]:
    """(fixed rows shown, first scrolled row, the largest scroll) for `fit` rows on screen. `follow`: `index` is
    the marked row and stays in view; else `index` is how far the rows are scrolled."""
    pinned = max(0, min(fixed, count, fit))
    room = fit - pinned
    limit = max(0, count - pinned - room)
    scroll = first_shown(max(0, index - pinned), room) if follow else min(index, limit)
    return pinned, pinned + scroll, limit


def rule(kind: int, stops: Sequence[int], width: int, border: Border) -> str:
    """A line of a full grid, `width` columns long, with a joint at each offset in `stops` (the first and the last
    are the edges). `kind`: TOP, MIDDLE or BOTTOM."""
    tl, tr, bl, br, line, _ = BORDERS[border]
    top, bottom, left, right, cross = TEES[border]
    first, inner, last = ((tl, top, tr), (left, cross, right), (bl, bottom, br))[kind]
    chars = [line] * width
    end = len(stops) - 1
    for i, stop in enumerate(stops):
        if 0 <= stop < width:
            chars[stop] = first if i == 0 else last if i == end else inner
    return "".join(chars)
