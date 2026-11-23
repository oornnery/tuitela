"""Mouse text selection inside `selectable` areas, for `App(select=True)`.

A node with `selectable=True` registers its text area in `buf.areas`. A left-button drag that starts in
an area and moves to another cell selects text from the start cell to the end cell (whole lines in
between), clipped to that area; on release the App copies it. Nested areas: the innermost one under
the press wins. A press on a click target drawn inside the area (a list row, a slider) leaves the drag
to that widget.

    Panel(log_text, title="Log", selectable=True)
    App(model, update, view, select=True)
    area_text(app._last, rect)          # plain text of a whole area (for a "copy this block" key)
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from ..render.buffer import CONT, Buffer
from ..render.geometry import Rect
from ..render.style import CellStyle, as_style
from .keys import Click, Key, MouseMove, Release, Scroll

HIGHLIGHT = "$bg on $primary"
Point = tuple[int, int]


@dataclass(frozen=True, slots=True)
class TextRange:
    """Cells from `start` to `end` (either order) in text flow, inside `area`."""

    area: Rect
    start: Point
    end: Point


@dataclass(frozen=True, slots=True)
class MouseSelection:
    """App view state: where the left button went down in an area, and the range dragged since."""

    anchor: Point | None = None
    area: Rect | None = None
    range: TextRange | None = None
    dragging: bool = False


def _inside(r: Rect, x: int, y: int) -> bool:
    return r.x <= x < r.x + r.w and r.y <= y < r.y + r.h


def _covers(outer: Rect, inner: Rect) -> bool:
    return outer.x <= inner.x and outer.y <= inner.y and \
        inner.x + inner.w <= outer.x + outer.w and inner.y + inner.h <= outer.y + outer.h


def area_at(buf: Buffer, x: int, y: int) -> Rect | None:
    """Innermost selectable area at (x, y), clipped to the screen; None outside one or on a click target
    drawn inside it (a target that covers the whole area, like a scrolling Viewport, does not count)."""
    found = next(((r, first) for r, first in reversed(buf.areas) if _inside(r, x, y)), None)
    if found is None:
        return None
    area, first = found
    for _, r in buf.regions[first:]:
        if _inside(r, x, y) and not _covers(r, area):
            return None
    left, top = max(area.x, 0), max(area.y, 0)
    return Rect(left, top, min(area.x + area.w, buf.w) - left, min(area.y + area.h, buf.h) - top)


def _rows(buf: Buffer, rng: TextRange) -> Iterator[tuple[int, int, int]]:
    """(y, x0, x1) of each selected row, x1 exclusive, widened to keep wide characters whole."""
    (sx, sy), (ex, ey) = sorted((rng.start, rng.end), key=lambda p: (p[1], p[0]))
    left, right = rng.area.x, rng.area.x + rng.area.w
    chars = buf.chars
    for y in range(sy, ey + 1):
        row = y * buf.w
        x0 = sx if y == sy else left
        x1 = ex + 1 if y == ey else right
        if x0 > left and chars[row + x0] == CONT:
            x0 -= 1
        if x1 < right and chars[row + x1] == CONT:
            x1 += 1
        yield y, x0, x1


def selected_text(buf: Buffer, rng: TextRange) -> str:
    """Plain text of the range: wide characters once, trailing spaces of each line trimmed."""
    lines = []
    for y, x0, x1 in _rows(buf, rng):
        row = y * buf.w
        lines.append("".join(c for c in buf.chars[row + x0 : row + x1] if c != CONT).rstrip())
    return "\n".join(lines)


def area_text(buf: Buffer, area: Rect) -> str:
    """Plain text of a whole area (e.g. one from `buf.areas`), without the blank lines at the end."""
    if area.w <= 0 or area.h <= 0:
        return ""
    end = (area.x + area.w - 1, area.y + area.h - 1)
    return selected_text(buf, TextRange(area, (area.x, area.y), end)).rstrip("\n")


def highlight(buf: Buffer, rng: TextRange) -> None:
    """Draw the selected cells in the highlight colors (their text attributes stay)."""
    fg, bg, _, _ = as_style(HIGHLIGHT).cell

    def paint(cs: CellStyle) -> CellStyle:
        return fg, bg, cs[2], cs[3]

    for y, x0, x1 in _rows(buf, rng):
        buf.recolor(Rect(x0, y, x1 - x0, 1), paint)


def _clamp(area: Rect, x: int, y: int) -> Point:
    return min(max(x, area.x), area.x + area.w - 1), min(max(y, area.y), area.y + area.h - 1)


def select_step(state: MouseSelection, msg: Any, buf: Buffer | None) -> tuple[MouseSelection, bool, str | None]:
    """Next selection state for `msg`: (state, consumed, text to copy or None).

    `consumed` is True for the moves and release of a selecting drag, and for esc clearing a selection.
    """
    if isinstance(msg, Key):
        if state.range is None:
            return state, False, None
        return MouseSelection(), msg.name == "escape", None
    if isinstance(msg, Scroll):  # the text moves under the screen coordinates of the range
        return MouseSelection(), False, None
    if isinstance(msg, Click):
        area = area_at(buf, msg.x, msg.y) if buf is not None and msg.button == "left" else None
        return MouseSelection((msg.x, msg.y) if area else None, area), False, None
    if state.anchor is None or state.area is None:
        return state, False, None
    if isinstance(msg, MouseMove) and msg.button == "left":
        end = _clamp(state.area, msg.x, msg.y)
        if not state.dragging and end == state.anchor:
            return state, False, None
        return MouseSelection(state.anchor, state.area, TextRange(state.area, state.anchor, end), True), True, None
    if isinstance(msg, Release):
        if not state.dragging or state.range is None or buf is None:
            return MouseSelection(), False, None
        return MouseSelection(range=state.range), True, selected_text(buf, state.range)
    return state, False, None
