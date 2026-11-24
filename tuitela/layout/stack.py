"""Rows, columns, grid and spacers."""

from __future__ import annotations

from ..render.buffer import Buffer
from ..render.node import Child, Node, Rect, as_node
from ..render.style import StyleLike

CROSS = ("stretch", "start", "center", "end")


class Stack(Node):
    """Row or column. Children with grow share the remaining space.

    `align` positions the children on the cross axis: "stretch" (fill it all, default), "start", "center" or "end".
    """

    __slots__ = ("align", "children", "gap", "horizontal")

    @property
    def inert(self) -> bool:
        return all(c.inert for c in self.children)

    def __init__(self, children, horizontal: bool, gap: int = 0, style: StyleLike = None, *,
                 align: str = "stretch", **layout) -> None:
        super().__init__(style, **layout)
        if align not in CROSS:
            raise ValueError(f"align: {', '.join(CROSS)}")
        self.children = [as_node(c) for c in children]
        self.horizontal = horizontal
        self.gap = gap
        self.align = align

    def _measure(self, max_w: int) -> tuple[int, int]:
        kids = self.children
        gaps = self.gap * max(0, len(kids) - 1)
        w = h = 0
        if self.horizontal:
            # as in _sizes: fixed children first; the ones with grow share what is left
            remaining = max_w - gaps
            for c in kids:
                if not c.grow:
                    cw, ch = c.measure(max(0, remaining))
                    w, h, remaining = w + cw, max(h, ch), remaining - cw
            total_grow = sum(c.grow for c in kids)
            free = max(0, remaining)
            for c in kids:
                if c.grow:
                    cw, ch = c.measure(free * c.grow // total_grow)
                    w, h = w + cw, max(h, ch)
            return w + gaps, h
        for c in kids:
            cw, ch = c.measure(max_w)
            w = max(w, cw)
            h += ch
        return w, h + gaps

    def _sizes(self, rect: Rect) -> list[int]:
        main = rect.w if self.horizontal else rect.h
        kids = self.children
        gaps = self.gap * max(0, len(kids) - 1)
        sizes: list[int] = []
        used = total_grow = 0
        remaining = main - gaps
        for c in kids:
            if c.grow:
                sizes.append(-c.grow)
                total_grow += c.grow
                continue
            if self.horizontal:
                n = c.measure(max(0, remaining))[0]
                remaining -= n
            else:
                n = c.measure(rect.w)[1]
            sizes.append(n)
            used += n
        if total_grow:
            free = max(0, main - gaps - used)
            last = max(i for i, s in enumerate(sizes) if s < 0)
            given = 0
            for i, s in enumerate(sizes):
                if s < 0:
                    share = free - given if i == last else free * (-s) // total_grow
                    limit = kids[i].max_width
                    if self.horizontal and limit is not None:
                        share = min(share, limit)
                    sizes[i] = share
                    given += share
        return sizes

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        pos = rect.x if self.horizontal else rect.y
        end = pos + (rect.w if self.horizontal else rect.h)
        for c, size in zip(self.children, self._sizes(rect), strict=True):
            if pos >= end:
                break
            n = min(size, end - pos)
            off_buffer = not self.horizontal and (pos >= buf.h or pos + n <= 0)  # a long column in a Viewport
            if n > 0 and not (off_buffer and c.inert):  # an empty child takes no room, the ones after it still draw
                c.render(buf, self._cross(c, rect, pos, n))
            pos += size + self.gap

    def _cross(self, c: Node, rect: Rect, pos: int, n: int) -> Rect:
        """Child area: the main axis is already decided; here `align` applies on the cross axis."""
        if self.horizontal:
            if self.align == "stretch":
                return Rect(pos, rect.y, n, rect.h)
            h = min(c.measure(n)[1], rect.h)
            off = {"start": 0, "center": (rect.h - h) // 2, "end": rect.h - h}[self.align]
            return Rect(pos, rect.y + off, n, h)
        if self.align == "stretch":
            return Rect(rect.x, pos, rect.w, n)
        w = min(c.measure(rect.w)[0], rect.w)
        off = {"start": 0, "center": (rect.w - w) // 2, "end": rect.w - w}[self.align]
        return Rect(rect.x + off, pos, w, n)


class Row(Stack):
    """Children side by side. `row(...)` is the shorthand."""

    __slots__ = ()

    def __init__(self, *children: Child, gap: int = 0, style: StyleLike = None, align: str = "stretch",
                 **layout) -> None:
        super().__init__(children, True, gap, style, align=align, **layout)


class Col(Stack):
    """Children stacked vertically. `col(...)` is the shorthand."""

    __slots__ = ()

    def __init__(self, *children: Child, gap: int = 0, style: StyleLike = None, align: str = "stretch",
                 **layout) -> None:
        super().__init__(children, False, gap, style, align=align, **layout)


class Spacer(Node):
    inert = True
    __slots__ = ()

    def __init__(self, grow: int = 1) -> None:
        super().__init__(grow=grow)


H_ALIGN = ("left", "center", "right")
V_ALIGN = ("top", "center", "bottom")


def place(area: Rect, w: int, h: int, align: str, valign: str) -> Rect:
    """Rect of size (w, h), clamped to `area` and positioned in it: left/center/right, top/center/bottom
    ("middle" is accepted as center)."""
    w, h = min(w, area.w), min(h, area.h)

    def offset(free: int, how: str) -> int:
        return 0 if how in ("left", "top") else free // 2 if how in ("center", "middle") else free

    return Rect(area.x + offset(area.w - w, align), area.y + offset(area.h - h, valign), w, h)


class Align(Node):
    """Position the child in the area: `align` left/center/right, `valign` top/center/bottom.

        Align(status, "right")                 # right edge, at the top
        Align(button, "center", "bottom")
    """

    __slots__ = ("align", "child", "valign")

    def __init__(self, child: Child, align: str = "left", valign: str = "top", style: StyleLike = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        if align not in H_ALIGN or valign not in V_ALIGN:
            raise ValueError(f"align: {', '.join(H_ALIGN)}; valign: {', '.join(V_ALIGN)}")
        self.child = as_node(child)
        self.align = align
        self.valign = valign

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        w, h = self.child.measure(rect.w)
        self.child.render(buf, place(rect, w, h, self.align, self.valign))


class Center(Align):
    """Center the child horizontally and vertically."""

    __slots__ = ()

    def __init__(self, child: Child, style: StyleLike = None, **layout) -> None:
        super().__init__(child, "center", "center", style, **layout)


class Wrap(Node):
    """Children side by side that break onto a new line when they do not fit (tags, chips).
    `gap` separates the children on a line, `line_gap` the lines. A child wider than the line gets the whole line.

        Wrap(*(Text(f" {t} ", style="$bg on $primary") for t in tags), gap=1)
    """

    __slots__ = ("children", "gap", "line_gap")

    def __init__(self, *children: Child, gap: int = 1, line_gap: int = 0, style: StyleLike = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        self.children = [as_node(c) for c in children]
        self.gap = gap
        self.line_gap = line_gap

    def _lines(self, max_w: int) -> list[list[tuple[Node, int, int]]]:
        """Children per line, each with its (width, height); measure and render both use it."""
        lines: list[list[tuple[Node, int, int]]] = []
        line: list[tuple[Node, int, int]] = []
        used = 0
        for c in self.children:
            w, h = c.measure(max_w)
            w = min(w, max_w)
            if line and used + self.gap + w > max_w:
                lines.append(line)
                line, used = [], 0
            used += (self.gap if line else 0) + w
            line.append((c, w, h))
        if line:
            lines.append(line)
        return lines

    def _measure(self, max_w: int) -> tuple[int, int]:
        lines = self._lines(max_w)
        w = max((sum(cw for _, cw, _ in ln) + self.gap * (len(ln) - 1) for ln in lines), default=0)
        h = sum(max(ch for _, _, ch in ln) for ln in lines)
        return w, h + self.line_gap * max(0, len(lines) - 1)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        y, bottom = rect.y, rect.y + rect.h
        for ln in self._lines(rect.w):
            if y >= bottom:
                break
            x = rect.x
            for c, w, h in ln:
                c.render(buf, Rect(x, y, w, min(h, bottom - y)))
                x += w + self.gap
            y += max(h for _, _, h in ln) + self.line_gap


class Grid(Node):
    """Grid of equal columns. With height to spare (grow/height), the rows stretch evenly.

        Grid(a, b, c, d, columns=2, gap=1)
    """

    __slots__ = ("children", "col_gap", "columns", "row_gap")

    def __init__(self, *children: Child, columns: int = 2, gap: int | tuple[int, int] = 1,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        if columns < 1:
            raise ValueError("columns must be >= 1")
        self.children = [as_node(c) for c in children]
        self.columns = columns
        self.row_gap, self.col_gap = (gap, gap) if isinstance(gap, int) else gap

    def _cell_w(self, w: int) -> int:
        return max(0, (w - self.col_gap * (self.columns - 1)) // self.columns)

    def _rows(self) -> list[list[Node]]:
        c = self.columns
        return [self.children[i : i + c] for i in range(0, len(self.children), c)]

    def _heights(self, w: int) -> list[int]:
        cw = self._cell_w(w)
        return [max(n.measure(cw)[1] for n in r) for r in self._rows()]

    def _measure(self, max_w: int) -> tuple[int, int]:
        hs = self._heights(max_w)
        return max_w, sum(hs) + self.row_gap * max(0, len(hs) - 1)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        hs = self._heights(rect.w)
        if not hs:
            return
        extra = rect.h - sum(hs) - self.row_gap * (len(hs) - 1)
        if extra > 0:
            hs = [h + extra // len(hs) + (1 if i < extra % len(hs) else 0) for i, h in enumerate(hs)]
        cw = self._cell_w(rect.w)
        y = rect.y
        for r, h in zip(self._rows(), hs, strict=True):
            x = rect.x
            for n in r:
                n.render(buf, Rect(x, y, cw, min(h, rect.y + rect.h - y)))
                x += cw + self.col_gap
            y += h + self.row_gap


# lowercase aliases to build the view with less noise
row, col, center, spacer, wrap = Row, Col, Center, Spacer, Wrap
