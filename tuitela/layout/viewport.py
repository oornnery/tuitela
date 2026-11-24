"""Scrolling: Viewport."""

from __future__ import annotations

from ..render.buffer import Buffer
from ..render.node import Child, Node, Rect, as_node
from ..render.style import StyleLike, as_style
from .stack import Stack

WIDE = 4096  # width the child is measured at when it scrolls sideways (its natural width, up to this)


class Viewport(Node):
    """Area with scrolling. The scroll position (`offset`, and `x` sideways) lives in your model.

    An `offset` larger than possible is clamped at draw time. With `anchor="bottom"`
    the offset counts from the end (0 = shows the end, like in a chat or log).
    With `x` (columns scrolled to the right) the child keeps its natural width instead of
    being fitted to the area, so wide content (a table, a diagram) can be scrolled sideways.
    """

    __slots__ = ("anchor", "child", "offset", "scrollbar", "x")

    def __init__(self, child: Child, offset: int = 0, *, x: int | None = None, scrollbar: bool = True,
                 anchor: str = "top", style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        if anchor not in ("top", "bottom"):
            raise ValueError("anchor: top or bottom")
        self.child = as_node(child)
        self.offset = max(0, offset)
        self.x = None if x is None else max(0, x)
        self.scrollbar = scrollbar
        self.anchor = anchor

    def _bar(self) -> int:
        return 1 if self.scrollbar else 0

    def text_area(self, rect: Rect) -> Rect:
        return Rect(rect.x, rect.y, max(0, rect.w - self._bar()), rect.h)  # leaves out the scrollbar

    def _content_w(self, cw: int) -> int:
        """Width the child is laid out at: the area, or its natural width when it scrolls sideways."""
        if self.x is None:
            return cw
        return max(cw, self.child.measure(WIDE)[0])

    def _measure(self, max_w: int) -> tuple[int, int]:
        cw = max_w - self._bar()
        w, h = self.child.measure(self._content_w(cw))
        if self.x is not None and w > cw:
            return max_w, h + self._bar()  # the bottom row holds the horizontal scrollbar
        return w + self._bar(), h

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cw = rect.w - self._bar()
        width = self._content_w(cw)
        sideways = width > cw
        view = Rect(rect.x, rect.y, cw, rect.h - (self._bar() if sideways else 0))
        _, ch = self.child.measure(width)
        limit = max(0, ch - view.h)
        offset = min(self.offset, limit)
        if self.anchor == "bottom":
            offset = limit - offset
        x = min(self.x or 0, width - cw)
        full = Rect(0, 0, width, max(ch, view.h))
        clip = Rect(view.x, view.y, rect.w if not sideways else cw, view.h)
        if not self._render_window(buf, view, full, offset, x, clip):
            tmp = Buffer(full.w, full.h)
            self.child.render(tmp, full)
            buf.blit(tmp, view.x - x, view.y, offset, view.h, clip)
        if self.scrollbar and ch > view.h:
            self._draw_scrollbar(buf, view, offset, ch)
        if self.scrollbar and sideways:
            self._draw_hbar(buf, Rect(view.x, view.y + view.h, cw, 1), x, width)

    def _render_window(self, buf: Buffer, view: Rect, full: Rect, offset: int, x: int, clip: Rect) -> bool:
        """A plain column: draw only the children that show in the window. False: not a plain column."""
        stack = self.child
        if type(stack)._render is not Stack._render or stack.horizontal or full.w <= 0:
            return False
        if any(c.grow for c in stack.children):  # grow children share the full height: lay out everything
            return False
        placed = []
        pos = 0
        for c, size in zip(stack.children, stack._sizes(full), strict=True):
            n = min(size, full.h - pos)
            if n <= 0:
                break
            if pos < offset + view.h and pos + n > offset:
                placed.append((c, pos, n))
            pos += size + stack.gap
        top = min([offset] + [p for _, p, _ in placed])
        bottom = max([offset + view.h] + [p + n for _, p, n in placed])
        tmp = Buffer(full.w, bottom - top)
        if stack.id is not None and not stack.own_targets:
            tmp.regions.append((stack.id, Rect(0, -top, full.w, full.h)))
        if stack.selectable:
            tmp.areas.append((stack.text_area(Rect(0, -top, full.w, full.h)), len(tmp.regions)))
        if stack.style.bg is not None:
            tmp.fill(Rect(0, 0, tmp.w, tmp.h), " ", stack.style.cell)
        shifted = Rect(0, 0, full.w, full.h)
        for c, p, n in placed:
            c.render(tmp, stack._cross(c, shifted, p - top, n))
        buf.blit(tmp, view.x - x, view.y, offset - top, view.h, clip)
        return True

    def _draw_scrollbar(self, buf: Buffer, rect: Rect, offset: int, ch: int) -> None:
        x = rect.x + rect.w
        thumb = max(1, rect.h * rect.h // ch)
        top = (rect.h - thumb) * offset // max(1, ch - rect.h)
        track, bar = as_style("$border").cell, as_style("$primary").cell
        for i in range(rect.h):
            on = top <= i < top + thumb
            buf.put(x, rect.y + i, "┃" if on else "│", bar if on else track, Rect(x, rect.y, 1, rect.h))

    def _draw_hbar(self, buf: Buffer, rect: Rect, x: int, width: int) -> None:
        thumb = max(1, rect.w * rect.w // width)
        left = (rect.w - thumb) * x // max(1, width - rect.w)
        track, bar = as_style("$border").cell, as_style("$primary").cell
        buf.put(rect.x, rect.y, "─" * left, track, rect)
        buf.put(rect.x + left, rect.y, "━" * thumb, bar, rect)
        buf.put(rect.x + left + thumb, rect.y, "─" * (rect.w - left - thumb), track, rect)
