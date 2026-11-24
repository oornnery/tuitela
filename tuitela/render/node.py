"""Base of the layout tree and the text node.

Each node knows two things:
  measure(max_w) -> (w, h)   natural size fitting in max_w columns
  render(buf, rect)          draws inside rect

Layout (grow, width, height, id, selectable) is a node argument; appearance lives in `style`.
`selectable=True` marks the node's text as an area the mouse can select in `App(select=True)`.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from functools import lru_cache
from typing import Union

from .buffer import Buffer, CellStyle
from .geometry import Rect
from .style import EMPTY, Style, StyleLike, as_style
from .text import fit, str_width, wrap_ranges

Width = Union[int, str, None]  # columns or a percentage of the available width ("50%")
TEXT_LAYOUT_CACHE = 4096  # (text, width) pairs whose line breaks are kept between frames


def _percent(value: str) -> float:
    if not value.endswith("%"):
        raise ValueError(f"invalid width: {value!r} (use an integer or something like '50%')")
    return float(value[:-1]) / 100


class Node:
    __slots__ = ("grow", "height", "id", "max_width", "min_width", "selectable", "style", "width")
    own_targets = False  # True: the widget registers click targets per item, not the whole area

    def __init__(
        self,
        style: StyleLike = None,
        *,
        grow: int = 0,
        width: Width = None,
        height: int | None = None,
        min_width: int | None = None,
        max_width: int | None = None,
        id: Hashable | None = None,
        selectable: bool = False,
    ) -> None:
        self.style = as_style(style)
        self.grow = grow
        if isinstance(width, str):
            _percent(width)
        self.width = width
        self.height = height
        self.min_width = min_width
        self.max_width = max_width
        self.id = id
        self.selectable = selectable

    def clamp_width(self, w: int, max_w: int) -> int:
        """Apply min_width/max_width (without going past max_w)."""
        if self.max_width is not None:
            w = min(w, self.max_width)
        if self.min_width is not None:
            w = max(w, self.min_width)
        return min(w, max_w)

    def measure(self, max_w: int) -> tuple[int, int]:
        if self.width is not None:
            fixed = int(max_w * _percent(self.width)) if isinstance(self.width, str) else self.width
            w = self.clamp_width(min(fixed, max_w), max_w)
            _, h = self._measure(w)
        else:
            w, h = self._measure(self.clamp_width(max_w, max_w) if self.max_width is not None else max_w)
            w = self.clamp_width(w, max_w)
        if self.height is not None:
            h = self.height
        return w, h

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 0, 0

    def render(self, buf: Buffer, rect: Rect) -> None:
        if rect.w <= 0 or rect.h <= 0:
            return
        if self.id is not None and not self.own_targets:
            buf.regions.append((self.id, rect))
        if self.selectable:
            buf.areas.append((self.text_area(rect), len(buf.regions)))
        self._render(buf, rect)

    def text_area(self, rect: Rect) -> Rect:
        """Part of `rect` that holds text a selection may copy (a Box leaves out its border and padding)."""
        return rect

    def _render(self, buf: Buffer, rect: Rect) -> None:
        pass


class Component(Node):
    """Widget made of other nodes. Implement `build()` and return the tree.

        class Card(Component):
            def __init__(self, title, value, **layout):
                super().__init__(**layout)
                self.title, self.value = title, value

            def build(self):
                return Panel(Text(self.value, style="bold"), title=self.title)
    """

    __slots__ = ("_built",)

    def __init__(self, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self._built: Node | None = None

    def build(self) -> Node:
        raise NotImplementedError(f"{type(self).__name__} must implement build()")

    def tree(self) -> Node:
        if self._built is None:
            self._built = self.build()
        return self._built

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.tree().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self.tree().render(buf, rect)


Span = tuple[str, Style]
Part = Union[str, tuple[str, StyleLike], "Text"]
ALIGNS = ("left", "center", "right")


class Text(Node):
    """Text with spans of different styles.

        Text("hello")
        Text(("tuitela", "bold $primary"), " · tasks", style="$muted")
        Text("x", Text("y", style="italic"))     # Text inside Text becomes a span
    """

    __slots__ = ("_ends", "_force", "align", "plain", "spans", "wrap")

    def __init__(
        self,
        *parts: Part,
        style: StyleLike = None,
        align: str = "left",
        wrap: bool = True,
        **layout,
    ) -> None:
        super().__init__(style, **layout)
        if align not in ALIGNS:
            raise ValueError(f"align: {', '.join(ALIGNS)}")
        self.spans: tuple[Span, ...] = tuple(_spans(parts))
        self.plain = "".join(t for t, _ in self.spans)
        ends, pos = [], 0
        for t, _ in self.spans:
            pos += len(t)
            ends.append(pos)
        self._ends = ends
        self.align = align
        self.wrap = wrap
        self._force: Style | None = None

    def _lines(self, w: int) -> tuple[tuple[int, int, bool], ...]:
        """(start, end, ellipsis) of each visible line."""
        return _text_layout(self.plain, w, self.wrap)[0]

    def _measure(self, max_w: int) -> tuple[int, int]:
        lines, width = _text_layout(self.plain, max_w, self.wrap)
        return width, len(lines)

    def _span_cell(self, span_style: Style) -> CellStyle:
        st = self.style | span_style
        if self._force is not None:
            st = st | self._force
        return st.cell

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        s = self.plain
        single = len(self.spans) <= 1
        cell0 = self._span_cell(self.spans[0][1] if self.spans else EMPTY)
        for i, (a, b, ell) in enumerate(self._lines(rect.w)[: rect.h]):
            y = rect.y + i
            x = rect.x
            if self.align != "left":
                free = rect.w - str_width(s[a:b]) - ell
                x += free // 2 if self.align == "center" else free
            if single:
                x = buf.put(x, y, s[a:b], cell0, rect)
                cell = cell0
            else:
                x, cell = self._put_spans(buf, x, y, a, b, rect, cell0)
            if ell:
                buf.put(x, y, "…", cell, rect)

    def _put_spans(self, buf: Buffer, x: int, y: int, a: int, b: int, rect: Rect, cell: CellStyle):
        start = 0
        for (_, st), end in zip(self.spans, self._ends, strict=True):
            lo, hi = max(a, start), min(b, end)
            if lo < hi:
                cell = self._span_cell(st)
                x = buf.put(x, y, self.plain[lo:hi], cell, rect)
            start = end
            if start >= b:
                break
        return x, cell


@lru_cache(maxsize=TEXT_LAYOUT_CACHE)
def _text_layout(s: str, w: int, wrap: bool) -> tuple[tuple[tuple[int, int, bool], ...], int]:
    """Lines of `s` at width `w` and the widest one. Plain text only: themes and colors do not affect it."""
    if wrap:
        lines = tuple((a, b, False) for a, b in wrap_ranges(s, w))
    else:
        out, base = [], 0
        for line in s.split("\n"):
            end, ell = fit(s, base, base + len(line), w)
            out.append((base, end, ell))
            base += len(line) + 1
        lines = tuple(out)
    return lines, max((str_width(s[a:b]) + ell for a, b, ell in lines), default=0)


def _spans(parts: Sequence[Part]):
    for p in parts:
        if isinstance(p, str):
            if p:
                yield p.expandtabs(4), EMPTY
        elif isinstance(p, Text):
            for t, st in p.spans:
                yield t, p.style | st
        elif isinstance(p, tuple) and len(p) == 2 and isinstance(p[0], str):
            if p[0]:
                yield p[0].expandtabs(4), as_style(p[1])
        else:
            raise TypeError(f"invalid text span: {p!r} (use str, (str, style) or Text)")


Child = Union[Node, str]


def as_node(x: Child) -> Node:
    if isinstance(x, Node):
        return x
    if isinstance(x, str):
        return Text(x)
    raise TypeError(f"expected a node or str, got {type(x).__name__}")


def render(node: Node, w: int, h: int, base: CellStyle | None = None) -> Buffer:
    buf = Buffer(w, h) if base is None else Buffer(w, h, base)
    node.render(buf, Rect(0, 0, w, h))
    while buf.floats:  # a float may register another; draw until empty
        floating, rect = buf.floats.pop(0)
        floating.render(buf, place_float(rect, w, h))
    return buf


def place_float(rect: Rect, w: int, h: int) -> Rect:
    """Keep the float on screen: if it does not fit below, move it above the origin line."""
    height = min(rect.h, h)
    y = rect.y
    if y + height > h:
        above = rect.y - 1 - height  # rect.y is the line right below the field that opened the float
        y = above if above >= 0 else max(0, h - height)
    x = max(0, min(rect.x, w - rect.w))
    return Rect(x, y, min(rect.w, w), height)


def render_to_string(node: Node, w: int, h: int) -> str:
    """Render without a terminal and return the plain text. Good for tests."""
    return "\n".join(render(node, w, h).lines()).rstrip("\n")
