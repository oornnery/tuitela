"""Scrolling: Viewport."""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from ..core.keys import WHEEL_LINES, Scroll
from ..core.state import Model
from ..render.buffer import Buffer
from ..render.node import Child, Rect, Widget, as_node
from ..render.style import StyleLike, as_style
from .stack import Stack

PAGE = 10  # lines pgup/pgdn scroll
SCROLL_KEYS = ("pgup", "pgdn", "home", "end")
END = 1 << 30  # "the end": clamped at draw time

WIDE = 4096  # width the child is measured at when it scrolls sideways (its natural width, up to this)


class ScrollState(Model):
    """The scroll position the App keeps for a `Viewport()` without `offset`, and the focus it last followed."""

    offset: int = 0
    followed: Any = None

    def handles(self, msg: Any) -> bool:
        return isinstance(msg, Scroll) or getattr(msg, "name", None) in SCROLL_KEYS

    def handle(self, msg: Any) -> ScrollState:
        if isinstance(msg, Scroll):
            return self.set(offset=max(0, self.offset + msg.delta * WHEEL_LINES))
        name = getattr(msg, "name", None)
        if name in ("pgup", "pgdn"):
            return self.set(offset=max(0, self.offset + (PAGE if name == "pgdn" else -PAGE)))
        return self.set(offset=0 if name == "home" else END)


class Viewport(Widget):
    """Area with scrolling.

        Viewport(content)              # scrolls by itself: wheel over it, pgup/pgdn/home/end while the focus is
                                       # inside it, and it brings the focused widget into view
        Viewport(content, m.offset)    # the scroll position (`offset`, and `x` sideways) lives in your model

    `focusable=True`: the Viewport itself takes the focus (tab, a click), for content with nothing focusable.
    An `offset` larger than possible is clamped at draw time. With `anchor="bottom"`
    the offset counts from the end (0 = shows the end, like in a chat or log).
    With `x` (columns scrolled to the right) the child keeps its natural width instead of
    being fitted to the area, so wide content (a table, a diagram) can be scrolled sideways.
    """

    __slots__ = ("anchor", "auto", "child", "focusable", "offset", "scrollbar", "x")

    def __init__(self, child: Child, offset: int | None = None, *, x: int | None = None, scrollbar: bool = True,
                 anchor: str = "top", focusable: bool = False, key: Hashable | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, state=ScrollState() if offset is None else None, key=key, **layout)
        # False: it scrolls, but tab and clicks give the focus to the widgets inside it; True: it takes the focus
        # itself (content with nothing focusable, like a long Markdown, scrolls with pgup/pgdn/home/end)
        self.focusable = focusable
        if anchor not in ("top", "bottom"):
            raise ValueError("anchor: top or bottom")
        self.child = as_node(child)
        self.auto = offset is None
        self.offset = max(0, offset or 0)
        self.x = None if x is None else max(0, x)
        self.scrollbar = scrollbar
        self.anchor = anchor

    def wired(self) -> bool:
        return self.auto

    def adopt(self, state: Any) -> None:
        super().adopt(state)
        if isinstance(self.state, ScrollState):
            self.offset = self.state.offset

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        if self.anchor == "bottom" and isinstance(msg, Scroll):  # the offset counts from the end
            msg = Scroll(msg.x, msg.y, -msg.delta)
        return self.state.handle(msg), ()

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
        if self.auto or not self._render_window(buf, view, full, offset, x, clip):
            offset, tmp = self._render_auto(buf, view, full, offset, limit)
            buf.blit(tmp, view.x - x, view.y, 0, view.h, clip)
        if self.scrollbar and ch > view.h:
            self._draw_scrollbar(buf, view, offset, ch)
        if self.scrollbar and sideways:
            self._draw_hbar(buf, Rect(view.x, view.y + view.h, cw, 1), x, width)

    def _window(self, buf: Buffer, full: Rect, offset: int, height: int) -> Buffer:
        """The child drawn into a buffer the size of the window: the whole child is laid out (its widgets take
        part in tab and focus even out of view) but only the cells in the window are written."""
        tmp = buf.sub(full.w, height)
        self.child.render(tmp, Rect(0, -offset, full.w, full.h))
        return tmp

    def _render_auto(self, buf: Buffer, view: Rect, full: Rect, offset: int, limit: int) -> tuple[int, Buffer]:
        """Draw the window; in auto mode, when the focus moved to a widget out of view, scroll to it and draw
        again. The offset used and the buffer drawn."""
        ctx = buf.ctx
        count, focused = (ctx.count, ctx.focused) if ctx is not None else (0, None)
        tmp = self._window(buf, full, offset, view.h)
        top = self._follow(buf, tmp, offset, view.h, limit) if self.auto else offset
        if top != offset and ctx is not None:
            ctx.count, ctx.focused = count, focused  # drawn again: the widgets keep the keys of the first pass
            tmp = self._window(buf, full, top, view.h)
        return top, tmp

    def _follow(self, buf: Buffer, tmp: Buffer, top: int, height: int, limit: int) -> int:
        """A newly focused widget inside comes into view; the kept offset is corrected (clamped, followed).
        `tmp` was drawn with the window at `top`: its widget rects are relative to it."""
        ctx, state = buf.ctx, self.state
        if ctx is None or not isinstance(state, ScrollState):
            return top
        followed = state.followed
        if ctx.focus != state.followed:
            for key, _, r, _ in tmp.widgets:
                if key == ctx.focus:
                    y = r.y + top
                    if y < top:
                        top = y
                    elif y + r.h > top + height:
                        top = min(limit, y + r.h - height)
                    followed = key
                    break
        stored = limit - top if self.anchor == "bottom" else top
        if (stored, followed) != (state.offset, state.followed):
            ctx.keep(self.focus_key, state.set(offset=stored, followed=followed))
        return top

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
        tmp = buf.sub(full.w, bottom - top)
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
