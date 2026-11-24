"""Wire routing for the node editor: orthogonal paths between box ports that go around the boxes.

    route(start, end, source_rect, target_rect, rects)    # the corner points of one wire
"""

from __future__ import annotations

from itertools import pairwise

from ..render.geometry import Rect
from .graph import simplify

Cell = tuple[int, int]

RUN = 2  # columns a wire runs straight out of a port before it turns
PARALLEL_SHIFTS = (1, -1, 2, -2)  # offsets tried for a wire stretch that would run along another wire


def _blocked(x: int, y0: int, y1: int, rects: tuple[Rect, ...]) -> bool:
    return any(r.x <= x < r.x + r.w and r.y <= y1 and y0 < r.y + r.h for r in rects)


def _free_column(lo: int, hi: int, y0: int, y1: int, rects: tuple[Rect, ...]) -> int:
    """Column for the vertical stretch of a wire, nearest to the middle, that does not cross a box."""
    mid = (lo + hi) // 2
    near = tuple(r for r in rects if r.x <= hi and lo < r.x + r.w and r.y <= y1 and y0 < r.y + r.h)
    if not near:
        return mid
    for step in range(hi - lo + 1):
        for x in (mid - step, mid + step):
            if lo <= x <= hi and not _blocked(x, y0, y1, near):
                return x
    return mid


def _detour_row(a: Rect, b: Rect) -> int:
    """Row a backward wire runs along: the gap between the two boxes, or below both."""
    if b.y > a.y + a.h:
        return (a.y + a.h + b.y - 1) // 2
    if a.y > b.y + b.h:
        return (b.y + b.h + a.y - 1) // 2
    return max(a.y + a.h, b.y + b.h)


def _crosses_row(y: int, x0: int, x1: int, rects: tuple[Rect, ...]) -> bool:
    """Does the horizontal stretch from x0 to x1 on row y run through a box?"""
    return any(r.y <= y < r.y + r.h and r.x <= x1 and x0 < r.x + r.w for r in rects)


def _free_row(x0: int, x1: int, y: int, rects: tuple[Rect, ...]) -> int:
    """Row nearest to `y` where a horizontal stretch from x0 to x1 crosses no box (just above or below one)."""
    near = tuple(r for r in rects if r.x <= x1 and x0 < r.x + r.w)
    rows = {y} | {r.y - 1 for r in near} | {r.y + r.h for r in near}
    for row in sorted((r for r in rows if r >= 0), key=lambda r: (abs(r - y), r)):
        if not _crosses_row(row, x0, x1, near):
            return row
    return max((r.y + r.h for r in near), default=y)


def route(start: Cell, end: Cell, source: Rect, target: Rect, rects: tuple[Rect, ...] = ()) -> tuple[Cell, ...]:
    """Orthogonal path from an output's border cell to an input's border cell.

    Forward (target on the right): a Z with the vertical stretch in a column free of boxes; when a box sits on
    one of its horizontal stretches, the wire goes around it along a free row. Backward: out to the right, along
    the gap between the two boxes (or below both), and in from the left.
    """
    (sx, sy), (ex, ey) = start, end
    if ex - sx < 2 * RUN:
        y = _detour_row(source, target)
        out, back = sx + RUN, ex - RUN
        return simplify([start, (out, sy), (out, y), (back, y), (back, ey), end])
    x = _free_column(sx + RUN, ex - RUN, min(sy, ey), max(sy, ey), rects)
    if not _crosses_row(sy, sx + 1, x, rects) and not _crosses_row(ey, x, ex - 1, rects):
        return simplify([start, (x, sy), (x, ey), end])
    out, back = sx + RUN, ex - RUN
    y = _free_row(out, back, (sy + ey) // 2, rects)
    return simplify([start, (out, sy), (out, y), (back, y), (back, ey), end])


def band(start: Cell, end: Cell) -> tuple[Cell, ...]:
    """Rubber band from a port to the pointer: out to the right, then a Z (or an L) to the pointer."""
    (sx, sy), (ex, ey) = start, end
    x = max(sx + RUN, (sx + ex) // 2)
    return simplify([start, (x, sy), (x, ey), end])


def _collinear(a: Cell, b: Cell, c: Cell, d: Cell) -> bool:
    """Do stretches a-b and c-d lie on the same line and overlap (or touch)?"""
    if a[0] == b[0] == c[0] == d[0]:
        return max(min(a[1], b[1]), min(c[1], d[1])) <= min(max(a[1], b[1]), max(c[1], d[1]))
    if a[1] == b[1] == c[1] == d[1]:
        return max(min(a[0], b[0]), min(c[0], d[0])) <= min(max(a[0], b[0]), max(c[0], d[0]))
    return False


def _clear(points: list[Cell], rects: tuple[Rect, ...]) -> bool:
    """Does the path leave its port to the right, come into its port from the left and cross no box?"""
    (sx, sy), (ex, ey) = points[0], points[-1]
    if points[1][0] <= sx or points[-2][0] >= ex:
        return False
    for a, b in pairwise([(sx + 1, sy), *points[1:-1], (ex - 1, ey)]):
        r = span(a, b)
        if any(r.x < o.x + o.w and o.x < r.x + r.w and r.y < o.y + o.h and o.y < r.y + r.h for o in rects):
            return False
    return True


def spread(points: tuple[Cell, ...], taken: list[tuple[Cell, Cell]], rects: tuple[Rect, ...]) -> tuple[Cell, ...]:
    """Shift each inner stretch that would run along a stretch in `taken` by a cell or two, where there is room,
    so two wires never merge into one line (which reads as a junction)."""
    path = list(points)
    for k in range(1, len(path) - 2):
        a, b = path[k], path[k + 1]
        if not any(_collinear(a, b, c, d) for c, d in taken):
            continue
        dx, dy = (1, 0) if a[0] == b[0] else (0, 1)
        for step in PARALLEL_SHIFTS:
            moved = (a[0] + dx * step, a[1] + dy * step), (b[0] + dx * step, b[1] + dy * step)
            tried = [*path[:k], *moved, *path[k + 2:]]
            if _clear(tried, rects) and not any(_collinear(*moved, c, d) for c, d in taken):
                path = tried
                break
    return simplify(path)


def span(a: Cell, b: Cell) -> Rect:
    """The rectangle covered by the straight stretch from cell a to cell b."""
    x0, y0 = min(a[0], b[0]), min(a[1], b[1])
    return Rect(x0, y0, abs(a[0] - b[0]) + 1, abs(a[1] - b[1]) + 1)
