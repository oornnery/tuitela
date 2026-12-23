"""Scrolling: Viewport."""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any, NamedTuple

from ..core.keys import WHEEL_COLUMNS, WHEEL_LINES, Click, Key, MouseMove, Release, Scroll
from ..core.state import Model
from ..render.buffer import Buffer
from ..render.node import (
    NOTHING,
    Child,
    Component,
    Container,
    Node,
    Rect,
    RenderContext,
    Stack,
    Widget,
    as_node,
    one_node,
)
from ..render.options import Anchor
from ..render.style import StyleLike, as_style, default_border
from ..render.theme import current_theme

PAGE = 10  # lines pgup/pgdn scroll
BARS = ("bar", "hbar")  # the vertical and the horizontal scrollbar, as click targets
BAR_TARGET = 3  # (tag, bar, the offset or x it stands for)
SCROLL_KEYS = ("pgup", "pgdn", "home", "end")
OPPOSITE = {"pgup": "pgdn", "pgdn": "pgup", "home": "end", "end": "home"}
END = 1 << 30  # "the end": clamped at draw time

WIDE = 4096  # width the child is measured at when it scrolls sideways (its natural width, up to this)


_measured: list = [None, object()]  # what the kept heights were measured under, and the token for it


def _token(ctx: RenderContext | None) -> object:
    """Stays the same object while nothing a built node's height may depend on (besides the node itself and
    the width) changes: the App's kept views (a widget's write-back makes a new dict), the focus, the theme
    and the default border."""
    views, focus = (None, None) if ctx is None else (ctx.views, ctx.focus)
    under = (views, current_theme(), focus, default_border())  # the views and the theme compare by identity
    old = _measured[0]
    if old is None or views is not old[0] or under[1] is not old[1] or under[2:] != old[2:]:
        _measured[:] = [under, object()]
    return _measured[1]


def _heights(column: Stack, width: int, token: object) -> list[int]:
    """The height of each child of `column` at `width`. A child drawn again (from `lazy` or a cache) is measured
    once, not every frame: nodes do not change once built."""
    out = []
    for c in column.children:
        kept = getattr(c, "_size", None)
        if kept is not None and kept[1] is token and kept[0] == width:
            out.append(kept[2])
            continue
        h = c.measure(width)[1]
        c._size = (width, token, h)
        out.append(h)
    return out


def _plain(node: Node) -> bool:
    """No size of its own: it measures as its content."""
    return (node.width is None and node.height is None and node.min_width is None and node.max_width is None
            and node.min_height is None and node.max_height is None)


class ScrollState(Model):
    """The scroll position the App keeps for a `Viewport()` without `offset` (`x` sideways), the focus it last
    followed, and which scrollbar is being dragged ("bar" or "hbar")."""

    offset: int = 0
    followed: Any = None
    x: int = 0
    dragging: str | None = None

    def handles(self, msg: Any, tag: Hashable = None) -> bool:
        """`tag`: the tag of the click targets of the Viewport that draws it."""
        if isinstance(msg, Click):
            return _bar_target(msg.target, tag) is not None
        if isinstance(msg, (MouseMove, Release)):
            return self.dragging is not None
        return isinstance(msg, Scroll) or getattr(msg, "name", None) in SCROLL_KEYS

    def handle(self, msg: Any, tag: Hashable = None) -> ScrollState:
        """`tag`: as in `handles`."""
        if isinstance(msg, (Click, MouseMove, Release)):
            return self._drag(msg, tag)
        if isinstance(msg, Scroll) and msg.sideways:
            return self.set(x=max(0, self.x + msg.delta * WHEEL_COLUMNS))
        if isinstance(msg, Scroll):
            return self.set(offset=max(0, self.offset + msg.delta * WHEEL_LINES))
        name = getattr(msg, "name", None)
        if name in ("pgup", "pgdn"):
            return self.set(offset=max(0, self.offset + (PAGE if name == "pgdn" else -PAGE)))
        return self.set(offset=0 if name == "home" else END)

    def _drag(self, msg: Click | MouseMove | Release, tag: Hashable) -> ScrollState:
        """A click on a scrollbar jumps there and starts a drag; a move with the button follows the pointer, the
        release ends it (a move with no button ends a drag whose release was lost)."""
        if isinstance(msg, MouseMove) and msg.button is None:
            return self.set(dragging=None)
        found = _bar_target(msg.target, tag)
        state = self
        if found is not None and (isinstance(msg, Click) or found[0] == self.dragging):
            bar, value = found
            state = self.set(offset=value) if bar == "bar" else self.set(x=value)
            state = state.set(dragging=bar)
        return state.set(dragging=None) if isinstance(msg, Release) else state


def _bar_target(target: Any, tag: Hashable) -> tuple[str, int] | None:
    """("bar" or "hbar", the offset it stands for) from a target `(tag, bar, value)` of a Viewport's scrollbar."""
    if isinstance(target, tuple) and len(target) == BAR_TARGET and target[0] == tag and target[1] in BARS:
        return target[1], target[2]
    return None


def _from_the_end(msg: Any) -> Any:
    """The same scroll for an offset that counts from the end: up adds to it."""
    if isinstance(msg, Scroll) and not msg.sideways:
        return Scroll(msg.x, msg.y, -msg.delta)
    return Key(OPPOSITE[msg.name]) if isinstance(msg, Key) and msg.name in OPPOSITE else msg


def _to_follow(tmp: Buffer, focus: Hashable | None) -> tuple[Hashable, Rect, bool] | None:
    """What the window drawn in `tmp` keeps in view, as (widget key, its rect, True for a part it marks): the
    focused widget or, when the focus is outside, the first one that marks a part of itself (`Widget.spot`)."""
    other = None
    for key, node, r, _ in tmp.widgets:
        spot = node.spot(r)
        if key == focus:
            return key, r if spot is None else spot, spot is not None
        if other is None and spot is not None:
            other = (key, spot, True)
    return other


class _Mark(NamedTuple):
    """The marked part last kept in view (rows of the content), with the window and the last offset it was seen at."""

    key: Hashable
    y: int
    h: int
    height: int
    limit: int


def _revealed(top: int, height: int, limit: int, y: int, h: int) -> int:
    """The offset nearest to `top` that shows the rows y..y+h; `top` itself when they already fill the window."""
    if y <= top and y + h >= top + height:
        return top
    if y < top:
        return y
    return min(limit, y + h - height) if y + h > top + height else top


class Viewport(Container, Widget):
    """Area with scrolling.

        Viewport(content)              # scrolls by itself: wheel over it, pgup/pgdn/home/end while the focus is
                                       # inside it, and it brings the focused widget into view (or the
                                       # step marked in a SequenceView)
        Viewport(content, m.offset)    # the scroll position (`offset`, and `x` sideways) lives in your model

    `focusable=True`: the Viewport itself takes the focus (tab, a click), for content with nothing focusable.
    An `offset` larger than possible is clamped at draw time. With `anchor="bottom"`
    the offset counts from the end (0 = shows the end, like in a chat or log).
    With `x` (columns scrolled to the right) the child keeps its natural width instead of
    being fitted to the area, so wide content (a table, a diagram) can be scrolled sideways.
    """

    __slots__ = ("anchor", "auto", "child", "dragging", "offset", "scrollbar", "x")

    def __init__(self, child: Child | None = None, offset: int | None = None, *, x: int | None = None,
                 sideways: bool = False, scrollbar: bool = True, anchor: Anchor = "top", focusable: bool = False,
                 key: Hashable | None = None, style: StyleLike = None, **layout) -> None:
        # False: it scrolls, but tab and clicks give the focus to the widgets inside it; True: it takes the focus
        # itself (content with nothing focusable, like a long Markdown, scrolls with pgup/pgdn/home/end)
        super().__init__(style, state=ScrollState() if offset is None else None, key=key, focusable=focusable,
                         **layout)
        if anchor not in ("top", "bottom"):
            raise ValueError("anchor: top or bottom")
        self.child = NOTHING if child is None else as_node(child)
        self.auto = offset is None
        self.offset = max(0, offset or 0)
        # `sideways` in a Viewport that scrolls by itself: the child keeps its width and the App keeps `x` too
        self.x = None if x is None else max(0, x)
        if sideways and self.auto and self.x is None:
            self.x = 0
        self.dragging: str | None = None
        self.scrollbar = scrollbar
        self.anchor = anchor

    def _held(self) -> bool:
        return self.child is not NOTHING

    def _hold(self, children: tuple[Node, ...]) -> None:
        self.child = one_node(children)

    def wired(self) -> bool:
        return self.auto

    def adopt(self, state: Any) -> None:
        super().adopt(state)
        if isinstance(self.state, ScrollState):
            self.offset, self.dragging = self.state.offset, self.state.dragging
            if self.x is not None:
                self.x = self.state.x

    def handles(self, msg: Any) -> bool:
        return self.state is not None and self.state.handles(msg, self._tag())

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        if self.anchor == "bottom":
            msg = _from_the_end(msg)
        return self.state.handle(msg, self._tag()), ()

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

    def _content_h(self, column: Any, sizes: list[int], width: int) -> int:
        """Rows of the whole content. A plain column is measured once: its height is the sum of its children's."""
        if column is not None and _plain(column):
            return sum(sizes) + column.gap * max(0, len(sizes) - 1)
        return self.child.measure(width)[1]

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cw = rect.w - self._bar()
        width = self._content_w(cw)
        sideways = width > cw
        view = Rect(rect.x, rect.y, cw, rect.h - (self._bar() if sideways else 0))
        column = None if self.auto or width <= 0 else self._column()
        sizes = [] if column is None else _heights(column, width, _token(buf.ctx))
        ch = self._content_h(column, sizes, width)
        limit = max(0, ch - view.h)
        offset = min(self.offset, limit)
        if self.anchor == "bottom":
            offset = limit - offset
        x = min(self.x or 0, width - cw)
        if self.auto and self.x is not None and x != self.x:
            self._keep_x(buf, x)  # scrolled past the end: the kept x stops there, so scrolling back acts at once
        full = Rect(0, 0, width, max(ch, view.h))
        clip = Rect(view.x, view.y, rect.w if not sideways else cw, view.h)
        if column is not None:
            self._render_window(buf, view, full, offset, x, clip, column, sizes)
        else:
            offset, tmp = self._render_auto(buf, view, full, offset, limit)
            buf.blit(tmp, view.x - x, view.y, 0, view.h, clip)
        if self.scrollbar:
            self._bars(buf, rect, view, (offset, limit, ch), (x, width))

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
        """A newly focused widget inside, or a marked part that moved, comes into view; the kept offset is
        corrected (clamped, followed). `tmp` was drawn with the window at `top`: its widget rects are relative to it."""
        ctx, state = buf.ctx, self.state
        if ctx is None or not isinstance(state, ScrollState):
            return top
        followed, found = state.followed, _to_follow(tmp, ctx.focus)
        if found is not None:
            key, r, marked = found
            y = r.y + top
            # new rows or another size can push a marked part out of the window: look again then too
            now = _Mark(key, y, r.h, height, limit) if marked else key
            if now != followed and not self._left(followed, now):
                top = _revealed(top, height, limit, y, r.h)
            followed = now
        stored = limit - top if self.anchor == "bottom" else top
        if (stored, followed) != (state.offset, state.followed):
            ctx.keep(self.focus_key, state.set(offset=stored, followed=followed))
        return top

    def _left(self, before: Any, now: Any) -> bool:
        """The marked part is where it was and the window had been scrolled away from it: it stays away."""
        if not isinstance(before, _Mark) or not isinstance(now, _Mark) or before[:3] != now[:3]:
            return False
        top = max(0, before.limit - self.offset) if self.anchor == "bottom" else min(self.offset, before.limit)
        return _revealed(top, before.height, before.limit, before.y, before.h) != top

    def _column(self) -> Stack | None:
        """The plain column to draw by window: the child, or the tree of a Component child (a Markdown) that adds
        nothing of its own. None: the child is drawn whole."""
        node = self.child
        while isinstance(node, Component) and not isinstance(node, Widget) and _plain(node) and node.id is None \
                and not node.selectable and type(node)._render is Component._render:
            node = node.tree()
        if type(node)._render is not Stack._render or not isinstance(node, Stack) or node.horizontal \
                or node.justify != "start":  # a justified column places its rows by the room left: draw it whole
            return None
        if any(c.grow for c in node.children):  # grow children share the full height: lay out everything
            return None
        return node

    def _render_window(self, buf: Buffer, view: Rect, full: Rect, offset: int, x: int, clip: Rect, stack: Stack,
                       sizes: list[int]) -> None:
        """A plain column: draw only the children that show in the window."""
        placed = []
        pos = 0
        for c, size in zip(stack.children, sizes, strict=True):
            n = min(size, full.h - pos)
            if n <= 0:
                break
            if pos < offset + view.h and pos + n > offset:
                placed.append((c, pos, n))
            pos += size + stack.gap
        tmp = buf.sub(full.w, view.h)  # a child cut by the window's edge is drawn shifted: only its rows in it draw
        if stack.id is not None and not stack.own_targets:
            tmp.regions.append((stack.id, Rect(0, -offset, full.w, full.h)))
        if stack.selectable:
            tmp.areas.append((stack.text_area(Rect(0, -offset, full.w, full.h)), len(tmp.regions)))
        if stack.style.bg is not None:
            tmp.fill(Rect(0, 0, tmp.w, tmp.h), " ", stack.style.cell)
        shifted = Rect(0, 0, full.w, full.h)
        for c, p, n in placed:
            c.render(tmp, stack._cross(c, shifted, p - offset, n))
        buf.blit(tmp, view.x - x, view.y, 0, view.h, clip)

    def _draw_scrollbar(self, buf: Buffer, rect: Rect, offset: int, ch: int) -> None:
        x = rect.x + rect.w
        thumb = max(1, rect.h * rect.h // ch)
        top = (rect.h - thumb) * offset // max(1, ch - rect.h)
        track, bar = as_style("$border").cell, as_style("$primary").cell
        for i in range(rect.h):
            on = top <= i < top + thumb
            buf.put(x, rect.y + i, "┃" if on else "│", bar if on else track, Rect(x, rect.y, 1, rect.h))

    def _bars(self, buf: Buffer, rect: Rect, view: Rect, rows: tuple[int, int, int], cols: tuple[int, int]) -> None:
        """The scrollbars that are needed, and in a Viewport that scrolls by itself their click and drag targets.
        `rows`: (offset, limit, content height); `cols`: (x, content width)."""
        offset, limit, ch = rows
        x, width = cols
        if ch > view.h:
            self._draw_scrollbar(buf, view, offset, ch)
            if self.auto:
                self._bar_targets(buf, view, rect, limit)
        if width > view.w:
            bar = Rect(view.x, view.y + view.h, view.w, 1)
            self._draw_hbar(buf, bar, x, width)
            if self.auto:
                self._hbar_targets(buf, bar, rect, width - view.w)

    def _keep_x(self, buf: Buffer, x: int) -> None:
        ctx, state = buf.ctx, self.state
        if ctx is not None and isinstance(state, ScrollState):
            kept = ctx.views.get(self.focus_key, state)
            ctx.keep(self.focus_key, kept.set(x=x))

    def _bar_targets(self, buf: Buffer, view: Rect, rect: Rect, limit: int) -> None:
        """Each row of the scrollbar is a target with the offset it stands for (the top is 0, the bottom the end);
        while it is dragged, each row of the whole Viewport is one, so the pointer may leave the bar."""
        tag, x = self._tag(), view.x + view.w
        for i in range(view.h):
            top = round(i * limit / max(1, view.h - 1))
            stored = limit - top if self.anchor == "bottom" else top
            cell = Rect(rect.x, view.y + i, rect.w, 1) if self.dragging == "bar" else Rect(x, view.y + i, 1, 1)
            buf.regions.append(((tag, "bar", stored), cell))

    def _hbar_targets(self, buf: Buffer, bar: Rect, rect: Rect, limit: int) -> None:
        """As `_bar_targets`, for the horizontal scrollbar: each column stands for an `x`."""
        tag = self._tag()
        for i in range(bar.w):
            x = round(i * limit / max(1, bar.w - 1))
            cell = Rect(bar.x + i, rect.y, 1, rect.h) if self.dragging == "hbar" else Rect(bar.x + i, bar.y, 1, 1)
            buf.regions.append(((tag, "hbar", x), cell))

    def _draw_hbar(self, buf: Buffer, rect: Rect, x: int, width: int) -> None:
        thumb = max(1, rect.w * rect.w // width)
        left = (rect.w - thumb) * x // max(1, width - rect.w)
        track, bar = as_style("$border").cell, as_style("$primary").cell
        buf.put(rect.x, rect.y, "─" * left, track, rect)
        buf.put(rect.x + left, rect.y, "━" * thumb, bar, rect)
        buf.put(rect.x + left + thumb, rect.y, "─" * (rect.w - left - thumb), track, rect)
