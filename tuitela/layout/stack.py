"""Rows, columns, placement (Align), wrapping and spacers."""

from __future__ import annotations

from ..render.anim import Tween
from ..render.buffer import Buffer
from ..render.node import Child, Node, Rect, as_node, hide_cursor
from ..render.style import StyleLike

CROSS = ("stretch", "start", "center", "end")


class Stack(Node):
    """Row or column. Children with grow share the remaining space.

    `align` positions the children on the cross axis: "stretch" (fill it all, default), "start", "center" or "end".
    A None child is left out: `col(header if m.header else None, body)`.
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
        self.children = [as_node(c) for c in children if c is not None]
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

    def __init__(self, *children: Child | None, gap: int = 0, style: StyleLike = None, align: str = "stretch",
                 **layout) -> None:
        super().__init__(children, True, gap, style, align=align, **layout)


class Col(Stack):
    """Children stacked vertically. `col(...)` is the shorthand."""

    __slots__ = ()

    def __init__(self, *children: Child | None, gap: int = 0, style: StyleLike = None, align: str = "stretch",
                 **layout) -> None:
        super().__init__(children, False, gap, style, align=align, **layout)


class Spacer(Node):
    inert = True
    __slots__ = ()

    def __init__(self, grow: int = 1) -> None:
        super().__init__(grow=grow)


H_ALIGN = ("left", "center", "middle", "right")
V_ALIGN = ("top", "center", "middle", "bottom")
MIDDLE = ("center", "middle")  # both words mean the middle, on either axis


def box_values(v) -> tuple[int, int, int, int]:
    """1, 2 or 4 values, like CSS padding: (top, right, bottom, left)."""
    if isinstance(v, int):
        return v, v, v, v
    if len(v) == 2:
        return (v[0], v[1], v[0], v[1])
    if len(v) == 4:
        return tuple(v)  # type: ignore[return-value]
    raise ValueError("padding: use 1, 2 or 4 values (like in CSS)")


def place(area: Rect, w: int, h: int, align: str, valign: str) -> Rect:
    """Rect of size (w, h), clamped to `area` and positioned in it: left/center/right, top/middle/bottom."""
    w, h = min(w, area.w), min(h, area.h)

    def offset(free: int, how: str) -> int:
        return 0 if how in ("left", "top") else free // 2 if how in MIDDLE else free

    return Rect(area.x + offset(area.w - w, align), area.y + offset(area.h - h, valign), w, h)


class Align(Node):
    """Place the child in the area, at its own size: `align` left/center/right, `valign` top/middle/bottom
    ("center" and "middle" both mean the middle). Inside `layers`, it floats above what is drawn before it.

        Align(status, "right")                                   # right edge, at the top
        Align(button, "center", "bottom", margin=1)
        layers(view, Align(menu, "left", slide=m.slide, shadow=True))       # m.slide: a Tween

    `margin` keeps it away from the edges (1, 2 or 4 values, like padding); `backdrop=True` darkens the area around
    it; `shadow=True` draws a shadow. `slide` (0.0 to 1.0, or a `Tween` started with `.started()`, which then moves
    by itself) slides the child in from the edge it is anchored to: left/right by `align`, else top/bottom by
    `valign` (from the bottom when in the middle). At 0 it is fully outside the area, at 1 in place.
    """

    __slots__ = ("align", "backdrop", "child", "margin", "shadow", "slide", "valign")

    def __init__(self, child: Child, align: str = "left", valign: str = "top", *, margin=0, backdrop: bool = False,
                 shadow: bool = False, slide: float | Tween | None = None, style: StyleLike = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        if align not in H_ALIGN or valign not in V_ALIGN:
            raise ValueError("align: left, center, right; valign: top, middle, bottom")
        self.child = as_node(child)
        self.align = align
        self.valign = valign
        self.margin = box_values(margin)
        self.backdrop = backdrop
        self.shadow = shadow
        self.slide = slide

    def _measure(self, max_w: int) -> tuple[int, int]:
        top, right, bottom, left = self.margin
        w, h = self.child.measure(max(0, max_w - left - right))
        return w + left + right, h + top + bottom + int(self.shadow)

    def _slid(self, rect: Rect, at: Rect, slide: float | None) -> Rect:
        """`at` moved toward its edge of `rect` by the part of the slide still missing."""
        hidden = 1.0 - (1.0 if slide is None else min(1.0, max(0.0, slide)))
        if not hidden:
            return at
        if self.align == "left":
            return Rect(at.x - round(hidden * (at.x + at.w - rect.x)), at.y, at.w, at.h)
        if self.align == "right":
            return Rect(at.x + round(hidden * (rect.x + rect.w - at.x)), at.y, at.w, at.h)
        if self.valign == "top":
            return Rect(at.x, at.y - round(hidden * (at.y + at.h - rect.y)), at.w, at.h)
        return Rect(at.x, at.y + round(hidden * (rect.y + rect.h - at.y)), at.w, at.h)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.backdrop:
            buf.shade(rect)
        opening = isinstance(self.slide, Tween) and self.slide.end > 0.0
        slide = self.slide.at(buf) if isinstance(self.slide, Tween) else self.slide
        if slide is not None and slide <= 0.0 and not opening:  # drawn while it opens: its widgets take the focus
            return
        area = rect.inset(*self.margin)
        w, h = self.child.measure(area.w)
        at = self._slid(rect, place(area, w, h, self.align, self.valign), slide)
        if self.shadow:
            buf.shadow(at)
        hide_cursor(buf, rect if self.backdrop else at)
        if rect.x <= at.x and rect.y <= at.y and at.x + at.w <= rect.x + rect.w and at.y + at.h <= rect.y + rect.h:
            self.child.render(buf, at)
            return
        # partly outside the area: draw it whole off screen and copy the visible part (regions are clipped too)
        tmp = buf.sub(at.w, at.h)
        self.child.render(tmp, Rect(0, 0, at.w, at.h))
        buf.blit(tmp, at.x, at.y, 0, at.h, rect)


class Center(Align):
    """Center the child horizontally and vertically."""

    __slots__ = ()

    def __init__(self, child: Child, style: StyleLike = None, **layout) -> None:
        super().__init__(child, "center", "middle", style=style, **layout)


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


# lowercase aliases to build the view with less noise
row, col, center, spacer, wrap = Row, Col, Center, Spacer, Wrap
