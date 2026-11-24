"""Grid: columns by count, by sizes or by a minimum cell width; cells that span columns and rows."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import accumulate
from typing import Union

from ..render.buffer import Buffer
from ..render.node import Child, Container, Node, Rect, RenderContext, as_node
from ..render.style import StyleLike

FR = "fr"
Columns = Union[int, str, Sequence[Union[int, str]]]
Track = tuple[int, float]  # (fixed width, share of the free width): one of the two is 0
Cell = tuple[Node, int, int, int, int]  # (node, row, column, rows, columns)


class Span(Node):
    """A `Grid` cell over `cols` columns and `rows` rows: `Grid(Span(chart, cols=2), a, b, columns=3)`."""

    __slots__ = ("child", "cols", "rows")

    def __init__(self, child: Child, cols: int = 1, rows: int = 1) -> None:
        super().__init__()
        if cols < 1 or rows < 1:
            raise ValueError(f"Span: cols and rows must be >= 1 (got cols={cols}, rows={rows})")
        self.child, self.cols, self.rows = as_node(child), cols, rows

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self.child.render(buf, rect)


def _track(size: int | str) -> Track:
    """20 (a fixed width) or "2fr" (two shares of what the fixed columns leave)."""
    if isinstance(size, int) and not isinstance(size, bool) and size > 0:
        return size, 0.0
    if isinstance(size, str) and size.endswith(FR):
        try:
            share = float(size[: -len(FR)] or 1)
        except ValueError:
            share = 0.0
        if share > 0:
            return 0, share
    if isinstance(size, str) and size.isdigit() and int(size) > 0:
        return int(size), 0.0
    raise ValueError(f"Grid: a column is a width (20) or a share ('1fr'), not {size!r}")


def _tracks(columns: Columns) -> tuple[Track, ...]:
    if isinstance(columns, int):
        if columns < 1:
            raise ValueError("Grid: columns must be >= 1")
        return ((0, 1.0),) * columns
    sizes = columns.split() if isinstance(columns, str) else list(columns)
    if not sizes:
        raise ValueError("Grid: columns is a count, or sizes like '20 1fr 2fr'")
    return tuple(_track(s) for s in sizes)


class Grid(Container):
    """Cells in columns, filled row by row. With height to spare (grow/height), the rows stretch evenly.

        Grid(a, b, c, d, columns=2, gap=1)            # 2 equal columns
        Grid(menu, page, notes, columns="20 2fr 1fr") # a width, or shares of what is left
        Grid(*cards, min_cell=24)                     # as many columns of at least 24 as fit
        Grid(Span(chart, cols=2), cpu, mem, columns=3)    # a cell over 2 columns (rows= for rows)

    `gap` is one number, or (between rows, between columns).
    """

    __slots__ = ("_laid", "children", "col_gap", "min_cell", "row_gap", "tracks")
    children: Sequence[Node]  # a tuple once filled by `with`

    def __init__(self, *children: Child, columns: Columns | None = None, min_cell: int | None = None,
                 gap: int | tuple[int, int] = 1, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        if columns is not None and min_cell is not None:
            raise ValueError("Grid: give columns= or min_cell=, not both")
        if min_cell is not None and min_cell < 1:
            raise ValueError("Grid: min_cell must be >= 1")
        self.children = [as_node(c) for c in children]
        self.tracks = _tracks(2 if columns is None else columns)
        self.min_cell = min_cell
        self.row_gap, self.col_gap = (gap, gap) if isinstance(gap, int) else gap
        self._laid: tuple = ()  # (width, frame's context, layout): measure and render of one frame share it

    def _held(self) -> bool:
        return bool(self.children)

    def _hold(self, children: tuple[Node, ...]) -> None:
        self.children = children

    def _widths(self, w: int) -> list[int]:
        tracks = self.tracks
        if self.min_cell is not None:
            tracks = ((0, 1.0),) * max(1, (w + self.col_gap) // (self.min_cell + self.col_gap))
        free = max(0, w - self.col_gap * (len(tracks) - 1) - sum(fixed for fixed, _ in tracks))
        shares = sum(share for _, share in tracks) or 1.0
        return [fixed or int(free * share / shares) for fixed, share in tracks]

    def _cells(self, count: int) -> list[Cell]:
        """Each child with its place: row by row, a cell where its span fits and no other cell is."""
        if not any(type(child) is Span for child in self.children):  # the common grid: one cell each
            return [(child, i // count, i % count, 1, 1) for i, child in enumerate(self.children)]
        taken: set[tuple[int, int]] = set()
        out: list[Cell] = []
        r = c = 0
        for child in self.children:
            node, cols, rows = (child.child, min(child.cols, count), child.rows) if isinstance(child, Span) \
                else (child, 1, 1)
            while c + cols > count or any((r + i, c + j) in taken for i in range(rows) for j in range(cols)):
                c += 1
                if c + cols > count:
                    r, c = r + 1, 0
            taken.update((r + i, c + j) for i in range(rows) for j in range(cols))
            out.append((node, r, c, rows, cols))
            c += cols
        return out

    def _width_of(self, widths: list[int], c: int, cols: int) -> int:
        return widths[c] if cols == 1 else sum(widths[c : c + cols]) + self.col_gap * (cols - 1)

    def _layout(self, w: int) -> tuple[list[int], list[Cell], list[int]]:
        """Column widths, cells and row heights at width `w`."""
        key = (w, RenderContext.active)
        if self._laid and self._laid[0] == key:
            return self._laid[1]
        widths = self._widths(w)
        cells = self._cells(len(widths))
        heights = [0] * max((r + rows for _, r, _, rows, _ in cells), default=0)
        tall = []
        for node, r, c, rows, cols in cells:
            h = node.measure(self._width_of(widths, c, cols))[1]
            if rows == 1:
                heights[r] = max(heights[r], h)
            else:
                tall.append((r, rows, h))
        for r, rows, h in tall:  # a cell over rows taller than them: its last row grows
            short = h - sum(heights[r : r + rows]) - self.row_gap * (rows - 1)
            if short > 0:
                heights[r + rows - 1] += short
        self._laid = (key, (widths, cells, heights))
        return widths, cells, heights

    def _measure(self, max_w: int) -> tuple[int, int]:
        hs = self._layout(max_w)[2]
        return max_w, sum(hs) + self.row_gap * max(0, len(hs) - 1)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        widths, cells, hs = self._layout(rect.w)
        if not hs:
            return
        extra = rect.h - sum(hs) - self.row_gap * (len(hs) - 1)
        if extra > 0:
            hs = [h + extra // len(hs) + (1 if i < extra % len(hs) else 0) for i, h in enumerate(hs)]
        xs = list(accumulate((w + self.col_gap for w in widths[:-1]), initial=rect.x))
        ys = list(accumulate((h + self.row_gap for h in hs[:-1]), initial=rect.y))
        bottom = rect.y + rect.h
        for node, r, c, rows, cols in cells:
            h = sum(hs[r : r + rows]) + self.row_gap * (rows - 1)
            if ys[r] < bottom:
                node.render(buf, Rect(xs[c], ys[r], self._width_of(widths, c, cols), min(h, bottom - ys[r])))
