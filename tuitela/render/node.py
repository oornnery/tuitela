"""Base of the layout tree and the text node.

Each node knows two things:
  measure(max_w) -> (w, h)   natural size fitting in max_w columns
  render(buf, rect)          draws inside rect

Layout (grow, width, height, id, selectable) is a node argument; appearance lives in `style`.
`selectable=True` marks the node's text as an area the mouse can select in `App(select=True)`.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Iterator, Sequence
from contextvars import ContextVar
from functools import lru_cache
from typing import Any, TypeVar, Union, get_args

from .buffer import Buffer, CellStyle
from .geometry import Rect
from .options import Cross, Justify, Side, Variant
from .style import EMPTY, Style, StyleLike, as_style
from .text import fit, str_width, wrap_ranges

Width = Union[int, str, None]  # columns or a percentage of the available width ("50%")
Hints = tuple[list[tuple[str, str]], frozenset[tuple[str, str]]]  # the shortcuts to show, those to show dimmed
TEXT_LAYOUT_CACHE = 4096  # (text, width) pairs whose line breaks are kept between frames


def _percent(value: str) -> float:
    if not value.endswith("%"):
        raise ValueError(f"invalid width: {value!r} (use an integer or something like '50%')")
    return float(value[:-1]) / 100


class Node:
    # `_size`: (width, token, height) a Viewport remembers for a child it got again (`lazy`), see `Viewport`
    __slots__ = ("_size", "grow", "height", "id", "max_height", "max_width", "min_height", "min_width", "selectable",
                 "style", "width")
    _size: tuple[int, object, int]
    own_targets = False  # True: the widget registers click targets per item, not the whole area
    # True: it only draws cells (no widget, float, clock or animation), so a column may skip it where it does
    # not show; a container is inert when everything in it is
    inert = False

    def __init__(
        self,
        style: StyleLike = None,
        *,
        grow: int = 0,
        width: Width = None,
        height: int | None = None,
        min_width: int | None = None,
        max_width: int | None = None,
        min_height: int | None = None,
        max_height: int | None = None,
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
        self.min_height = min_height
        self.max_height = max_height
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
            return w, self.height
        if self.max_height is not None:
            h = min(h, self.max_height)
        if self.min_height is not None:
            h = max(h, self.min_height)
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

    `build` may also yield the nodes, like a view (they make a column).
    """

    __slots__ = ("_built",)

    def __init__(self, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self._built: Node | None = None

    def build(self) -> Child:
        raise NotImplementedError(f"{type(self).__name__} must implement build()")

    def tree(self) -> Node:
        if self._built is None:
            self._built = as_node(self.build())
        return self._built

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.tree().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self.tree().render(buf, rect)


class _Unset:
    """Marker for "no value given" where None is a valid value."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "UNSET"


UNSET: Any = _Unset()


def key_path(key: Hashable) -> Hashable:
    """A focus key as a path: "page.form" -> ("page", "form"), "items.2" -> ("items", 2); other keys as they are."""
    if isinstance(key, str):
        return tuple(int(p) if p.isdigit() else p for p in key.split("."))
    return key


FRAME_COUNT = ("#", "frames")  # key of the frame counter in the views


class RenderContext:
    """What the App tells the widgets while it draws: which widget has the focus, where each state lives in the
    model (`paths`: id(state) -> path), the view state the App keeps for widgets (`views`: key -> state), the
    App's clock (`now`, monotonic seconds), the shortcuts to show (`hints()`: all, and those the focused widget
    takes first), the callbacks widgets report while drawing (`calls`: a timer that ran out, an animation that
    ended), which the App runs after the frame, and where the mouse pointer is (`pointer`: (x, y) or None, for
    widgets that react to hovering, like `Tooltip`). Reading `pointer` sets `pointer_read`: the App draws again when
    the mouse moves only if the frame read it. `hovered(rect)` is cheaper: it records `rect` in `watched`, and the App
    draws again only when the pointer enters or leaves one of those rects."""

    __slots__ = ("_pointer", "calls", "count", "cursor_on", "focus", "focused", "frame", "hints", "meter", "now",
                 "paths", "pointer_read", "real_cursor", "scope", "views", "watched")
    active: RenderContext | None = None  # the context of the frame being drawn (`measure` has no Buffer to ask)

    def __init__(self, paths: dict[int, tuple], focus: Hashable | None = None, *, views: dict | None = None,
                 now: float = 0.0, hints: Callable[[], Hints] | None = None,
                 pointer: tuple[int, int] | None = None) -> None:
        self.paths = paths
        self._pointer = pointer
        self.pointer_read = False
        self.watched: list[Rect] = []  # rects asked through `hovered`
        self.focus = focus
        self.views = {} if views is None else views
        self.now = now
        self.hints = hints
        # widgets drawn without a state in the model, so far, per type: their key is ("#", type name, n), so a
        # widget of another type drawn earlier does not take their kept state (`key=` names one for good)
        self.count: dict[str, int] = {}
        self.focused: Widget | None = None  # the focused widget, once it is drawn
        self.calls: list[tuple[Callable, Any]] = []  # (callback, value) to run after the frame
        self.frame: int = self.views.get(FRAME_COUNT, 0) + 1  # frames drawn with these views: tells an animation
        self.views[FRAME_COUNT] = self.frame  # whether it was drawn in the frame before (else it starts over)
        self.scope: tuple = ()  # path of the sub-model the widgets drawn now belong to (set by `Scope`)
        self.real_cursor = False  # the App shows the terminal's own cursor at `buf.cursor`: fields draw none
        self.cursor_on = True  # a drawn cursor is in its visible half of the blink
        self.meter: Any = None  # the App's frame meter (`App(meter=True)`), read by `FrameMeter`

    @property
    def pointer(self) -> tuple[int, int] | None:
        self.pointer_read = True
        return self._pointer

    def hovered(self, rect: Rect) -> bool:
        """Whether the pointer is inside `rect`; the App draws again only when this answer changes."""
        self.watched.append(rect)
        return self._pointer is not None and rect.contains(*self._pointer)

    def key_of(self, key: Hashable) -> Hashable:
        """The focus key of a widget's `key=`: a path, relative to the scope being drawn."""
        path = key_path(key)
        return (*self.scope, *path) if self.scope and isinstance(path, tuple) else path

    def claim(self, buf: Buffer, node: Widget, rect: Rect) -> bool:
        """Register a wired widget in drawing order and say whether it has the focus. A widget whose state is not
        in the model gets the state the App kept for it (`views`), if any."""
        state = node.state
        path = self.paths.get(id(state)) if state is not None else None
        if path is not None:
            key: Hashable = path
        elif node.key is not None:
            key = self.key_of(node.key)
        else:
            kind = type(node).__name__
            n = self.count.get(kind, 0)
            self.count = {**self.count, kind: n + 1}  # a new dict: a Viewport drawn twice puts the old one back
            key = ("#", kind, n)
        node.focus_key = key
        if path is None and key in self.views:
            node.adopt(self.views[key])
        buf.widgets.append((key, node, rect, path))
        if key != self.focus:
            return False
        self.focused = node
        return True

    def keep(self, key: Hashable, state: Any) -> None:
        """A widget corrects the state the App keeps for it while it draws (a clamped or followed scroll)."""
        self.views[key] = state


class Widget(Node):
    """Base of the widgets that take part in focus and callbacks.

    `state` is the widget's state object (a `Field`, `ListState`...) or None; `on` maps event names to callbacks
    (`{"submit": save}` from `on_submit=save`); `value` (when given) is passed to the callbacks instead of the
    event's value; `key` names a widget without state for focus. `focusable=False`: the widget is wired (it gets
    clicks, the wheel, or keys while the focus is inside it) but tab and clicks never give it the focus.
    """

    __slots__ = ("focus_key", "focusable", "focused", "inside", "key", "on", "pinned", "state", "value")
    default_focus = False  # how it looks when drawn without an App

    def __init__(self, style: StyleLike = None, *, state: Any = None, key: Hashable | None = None,
                 value: Any = UNSET, on: dict[str, Callable | None] | None = None, focusable: bool = True,
                 **layout) -> None:
        if layout:
            super().__init__(style, **layout)
        else:  # no layout keywords, the common case: no dict to build and unpack
            super().__init__(style)
        self.state = state
        self.pinned: bool | None = None
        self.focused = self.default_focus
        self.focusable = focusable
        self.key = key
        self.value = value
        self.on = {name: fn for name, fn in (on or {}).items() if fn is not None}
        self.focus_key: Hashable = None  # set by the App while drawing: its state's path, its key or ("#", type, n)
        self.inside = 0  # set while drawing: how many of the widgets registered right after it are inside it

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        """The keys `Footer()` shows while this widget has the focus: its state's `hints`, by default."""
        hints: Any = getattr(self.state, "hints", ())
        return tuple(hints() if callable(hints) else hints)

    def pin(self: W, focused: bool) -> W:
        """Fix the look (focused or not) and leave the widget out of the App's focus and routing: for a widget
        drawn as part of another one (a form field, a dialog's button). Returns the widget."""
        self.pinned = self.focused = focused
        return self

    def wired(self) -> bool:
        """True when the App routes keys and clicks to it: it has a state or a callback, and it is not pinned."""
        return self.pinned is None and (self.state is not None or bool(self.on))

    def _tag(self) -> Hashable:
        """The first item of this widget's click targets `(tag, ...)`: its `id`, else the widget itself."""
        return self.id if self.id is not None else self

    def _mine(self, target: Any, size: int = 2) -> bool:
        """True when a click `target` is one of this widget's `(tag, ...)` targets with `size` items."""
        return isinstance(target, tuple) and len(target) == size and target[0] == self._tag()

    def _clicked_row(self, target: Any) -> int | None:
        """The row of a click target `(tag, row)` of this widget, or None."""
        return row_of(target, self._tag())

    def measure(self, max_w: int) -> tuple[int, int]:
        ctx = RenderContext.active
        if ctx is not None and self.key is not None and self.wired():
            self._adopt_kept(ctx)  # a widget with a key gets its kept state before it is measured
        return super().measure(max_w)

    def _adopt_kept(self, ctx: RenderContext) -> None:
        state = self.state
        if state is None or id(state) not in ctx.paths:
            kept = ctx.views.get(ctx.key_of(self.key))
            if kept is not None:
                self.adopt(kept)

    def render(self, buf: Buffer, rect: Rect) -> None:
        if buf.ctx is None or rect.w <= 0 or rect.h <= 0 or not self.wired():
            super().render(buf, rect)
            return
        self.focused = buf.ctx.claim(buf, self, rect)
        first = len(buf.widgets)
        super().render(buf, rect)
        # shortcut: one count per node, not per place it is drawn at; keep it in the entry if a view ever draws the
        # same node twice at sizes that show different widgets
        self.inside = len(buf.widgets) - first

    def adopt(self, state: Any) -> None:
        """Take the state the App kept for this widget (it is not in the model)."""
        if type(state) is type(self.state):
            self.state = state

    def spot(self, rect: Rect) -> Rect | None:
        """The part a `Viewport` around the widget keeps in view, with the widget drawn in `rect` (the marked step
        of a ladder); None: the widget as a whole, when it takes the focus."""
        return None

    def handles(self, msg: Any) -> bool:
        """True when the widget takes `msg` (a key, paste, click or wheel), before the app's shortcuts.
        The App sets `state` to the current one (from the model) before it asks."""
        return self.state is not None and self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        """Apply `msg`: the new state (None for a widget without state) and the events, `(name, value)` pairs
        that call `on_<name>`."""
        return split_events(self.state.handle(msg))


W = TypeVar("W", bound=Widget)


def row_of(target: Any, tag: Hashable) -> int | None:
    """The row of a click target `(tag, row)`, or None."""
    mine = isinstance(target, tuple) and len(target) == 2 and target[0] == tag
    return target[1] if mine and isinstance(target[1], int) else None


def split_events(result: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
    """A state's `handle` returns the new state, or (new state, events): always give the pair."""
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], tuple) \
            and all(isinstance(e, tuple) and len(e) == 2 and isinstance(e[0], str) for e in result[1]):
        return result[0], result[1]
    return result, ()


Span = tuple[str, Style]
Part = Union[str, tuple[str, StyleLike], "Text"]
ALIGNS = get_args(Side)


class Text(Node):
    """Text with spans of different styles.

        Text("hello")
        Text(("tuitela", "bold $primary"), " · tasks", style="$muted")
        Text("x", Text("y", style="italic"))     # Text inside Text becomes a span
        Text("new", badge="success")             # a chip: " new " on the variant's color

    `badge` is a `Button` variant: "default" (on `$border`), "primary", "success", "warning" or "error". Only the
    label and a space on each side take the color, however wide the text is laid out.
    """

    inert = True
    __slots__ = ("_ends", "_force", "align", "plain", "spans", "wrap")

    def __init__(
        self,
        *parts: Part,
        style: StyleLike = None,
        align: Side = "left",
        wrap: bool = True,
        badge: Variant | None = None,
        **layout,
    ) -> None:
        if badge is not None:
            look = _badge(badge)
            parts = ((" ", look), Text(*parts, style=look), (" ", look))
        if layout:
            super().__init__(style, **layout)
        else:  # no layout keywords, the common case: no dict to build and unpack
            super().__init__(style)
        if align not in ALIGNS:
            raise ValueError(f"align: {', '.join(ALIGNS)}")
        if len(parts) == 1 and parts[0].__class__ is str and parts[0]:  # one plain string: the common case
            plain = parts[0].expandtabs(4) if "\t" in parts[0] else parts[0]
            self.spans: tuple[Span, ...] = ((plain, EMPTY),)
            self.plain = plain
            self._ends = [len(plain)]
        else:
            self.spans = tuple(_spans(parts))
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
        lines = self._lines(rect.w)
        # only the lines inside the buffer: a long text in a Viewport is laid out whole but drawn by window
        for i in range(max(0, -rect.y), min(rect.h, len(lines), buf.h - rect.y)):
            a, b, ell = lines[i]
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


BADGE_VARIANTS = get_args(Variant)


def _badge(variant: str) -> str:
    """The style of a badge of this variant: the colors of a solid `Button`."""
    if variant not in BADGE_VARIANTS:
        raise ValueError(f"unknown badge: {variant!r} (options: {', '.join(BADGE_VARIANTS)})")
    return "bold $fg on $border" if variant == "default" else f"bold $bg on ${variant}"


def _spans(parts: Sequence[Part]):
    for p in parts:
        if isinstance(p, str):
            text, style = p, EMPTY
        elif isinstance(p, Text):
            for t, st in p.spans:
                yield t, p.style | st
            continue
        elif isinstance(p, tuple) and len(p) == 2 and isinstance(p[0], str):
            text, style = p[0], as_style(p[1])
        else:
            raise TypeError(f"invalid text span: {p!r} (use str, (str, style) or Text)")
        if text:
            yield text.expandtabs(4), style


Child = Union[Node, str, Iterator[Any]]  # an iterator (a view that yields) is a column of what it yields


def as_node(x: Child) -> Node:
    if isinstance(x, Node):
        return x
    if isinstance(x, str):
        return Text(x)
    if isinstance(x, Iterator):
        return collect(x)
    raise TypeError(f"expected a node, str or generator, got {type(x).__name__}")


# while a view that yields is collected: the open lists, the view's own first and one per `with` container
_open: ContextVar[list[list[Node]] | None] = ContextVar("tuitela_open", default=None)


def collect(items: Iterator[Child | None]) -> Col:
    """What a view yields, as a column (None is left out) that grows when something in it grows. A container opened
    with `with` in the view takes what is yielded inside its block:

        def view(m):
            yield Header("todo")
            with Row(gap=1):
                yield Button("Add", on_click=add)
            yield Footer()
    """
    root: list[Node] = []
    stack = [root]
    token = _open.set(stack)
    try:
        for item in items:
            if not isinstance(item, Node):  # the common case, a node, skips as_node
                if item is None:
                    continue
                item = as_node(item)
            stack[-1].append(item)
    finally:
        _open.reset(token)
    column = Col(grow=1 if any(n.grow for n in root) else 0)  # it grows when something in it does
    column.children = root  # already nodes: no second pass through as_node
    return column


class Container(Node):
    """A node with children, that a view that yields can also fill with `with` (see `collect`). The container
    joins the open one when its block starts and takes what is yielded inside it when the block ends; from then on
    it never changes, like any built node."""

    __slots__ = ()

    def _held(self) -> bool:
        """True when it already has children (given as arguments)."""
        raise NotImplementedError

    def _hold(self, children: tuple[Node, ...]) -> None:
        """Take the children yielded inside its `with` block."""
        raise NotImplementedError

    def __enter__(self) -> Container:
        stack = _open.get()
        if stack is None:
            raise RuntimeError(f"`with {type(self).__name__}(...)` works only in a view that yields its nodes")
        if self._held():
            raise ValueError(f"{type(self).__name__}: give the children as arguments or yield them inside `with`,"
                             " not both")
        stack[-1].append(self)
        stack.append([])
        return self

    def __exit__(self, _kind: object, _error: object, _trace: object) -> None:
        stack = _open.get()
        if stack is not None:
            self._hold(tuple(stack.pop()))


def one_node(children: Sequence[Child]) -> Node:
    """A single child as it is; none or several as a column."""
    return as_node(children[0]) if len(children) == 1 else Col(*children)


CROSS = get_args(Cross)
JUSTIFY = get_args(Justify)  # where the free room of the main axis goes


class Stack(Container):
    """Row or column. Children with grow share the remaining space.

    `align` positions the children on the cross axis: "stretch" (fill it all, default), "start", "center" or "end".
    `justify` places them on the main axis when they leave room free (no child grows): "start" (default),
    "center", "end", "between" (the room between them), "around" (a share around each, half of it at the ends) or
    "evenly" (the same share at the ends and between). A None child is left out: `Col(header if m.header else
    None, body)`.
    """

    __slots__ = ("align", "children", "gap", "justify")
    children: Sequence[Node]  # a tuple once filled by `with`
    horizontal = False  # Row sets it: one constructor for both, so building a Row or a Col is one call shorter

    @property
    def inert(self) -> bool:  # type: ignore[override]  # a class attribute in Node, worked out here
        return all(c.inert for c in self.children)

    def __init__(self, *children: Child | None, gap: int = 0, style: StyleLike = None, align: Cross = "stretch",
                 justify: Justify = "start", **layout) -> None:
        if layout:
            super().__init__(style, **layout)
        else:  # the common case: no keyword dict to build and unpack
            super().__init__(style)
        if align not in CROSS:
            raise ValueError(f"align: {', '.join(CROSS)}")
        if justify not in JUSTIFY:
            raise ValueError(f"justify: {', '.join(JUSTIFY)}")
        self.children = [c if isinstance(c, Node) else as_node(c) for c in children if c is not None]
        self.gap = gap
        self.align = align
        self.justify = justify

    def _held(self) -> bool:
        return bool(self.children)

    def _hold(self, children: tuple[Node, ...]) -> None:
        self.children = children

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
        used = total_grow = last = 0  # last: the position of the last child with grow
        remaining = main - gaps
        for c in kids:
            if c.grow:
                last = len(sizes)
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
            self._share(sizes, max(0, main - gaps - used), total_grow, last)
        return sizes

    def _share(self, sizes: list[int], free: int, total_grow: int, last: int) -> None:
        """The children with grow (a negative size so far) share the `free` cells by their weight; the last
        one takes what the rounding left. A row respects a child's `max_width`."""
        kids = self.children
        given = 0
        for i, s in enumerate(sizes):
            if s >= 0:
                continue
            share = free - given if i == last else free * (-s) // total_grow
            limit = kids[i].max_width if self.horizontal else kids[i].max_height
            sizes[i] = share if limit is None else min(share, limit)
            given += sizes[i]

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        pos = rect.x if self.horizontal else rect.y
        end = pos + (rect.w if self.horizontal else rect.h)
        sizes = self._sizes(rect)
        if self.justify != "start":
            self._render_justified(buf, rect, sizes, pos, end)
            return
        for c, size in zip(self.children, sizes, strict=True):
            if pos >= end:
                break
            n = min(size, end - pos)
            off_buffer = not self.horizontal and (pos >= buf.h or pos + n <= 0)  # a long column in a Viewport
            if n > 0 and not (off_buffer and c.inert):  # an empty child takes no room, the ones after it still draw
                c.render(buf, self._cross(c, rect, pos, n))
            pos += size + self.gap

    def _render_justified(self, buf: Buffer, rect: Rect, sizes: list[int], pos: int, end: int) -> None:
        """Draw the children with the free room of the main axis placed as `justify` says (kept apart from the
        usual loop: most rows and columns start at the start, and that loop is the hot path of a frame)."""
        for c, size, shift in zip(self.children, sizes, self._shifts(sizes, end - pos), strict=True):
            pos += shift
            if pos >= end:
                break
            n = min(size, end - pos)
            if n > 0:
                c.render(buf, self._cross(c, rect, pos, n))
            pos += size + self.gap

    def _shifts(self, sizes: list[int], main: int) -> list[int]:
        """The cells of free room to leave before each child for `justify`: none when nothing is left over."""
        n = len(sizes)
        free = main - sum(sizes) - self.gap * max(0, n - 1)
        if free <= 0 or not n:
            return [0] * n
        mode = self.justify
        if mode in ("end", "center"):
            return [free if mode == "end" else free // 2] + [0] * (n - 1)
        if mode == "between":
            starts = [free * i / max(1, n - 1) for i in range(n)] if n > 1 else [0.0]
        else:  # around: half a share at each end; evenly: a whole share at each end
            share = free / (n if mode == "around" else n + 1)
            first = share / 2 if mode == "around" else share
            starts = [first + share * i for i in range(n)]
        offsets = [round(s) for s in starts]  # where each child starts, past the room before it
        return [b - a for a, b in zip([0, *offsets], offsets, strict=False)]

    def _cross(self, c: Node, rect: Rect, pos: int, n: int) -> Rect:
        """Child area: the main axis is already decided; here `align` applies on the cross axis."""
        if self.horizontal:
            if self.align == "stretch":  # as tall as the row, up to the child's own max_height
                h = rect.h if c.max_height is None else min(rect.h, c.max_height)
                return Rect(pos, rect.y, n, h)
            h = min(c.measure(n)[1], rect.h)
            off = {"start": 0, "center": (rect.h - h) // 2, "end": rect.h - h}[self.align]
            return Rect(pos, rect.y + off, n, h)
        if self.align == "stretch":
            return Rect(rect.x, pos, rect.w, n)
        w = min(c.measure(rect.w)[0], rect.w)
        off = {"start": 0, "center": (rect.w - w) // 2, "end": rect.w - w}[self.align]
        return Rect(rect.x + off, pos, w, n)


class Row(Stack):
    """Children side by side."""

    __slots__ = ()
    horizontal = True


class Col(Stack):
    """Children stacked vertically."""

    __slots__ = ()


NOTHING = Col()  # the child of a single-child container that gets it in a `with` block


LAZY_SLOTS = 16384  # (fn, key) pairs whose last subtree is kept between frames
LazySlots = dict[tuple[Callable, Hashable], tuple[tuple, Node]]
_unowned: LazySlots = {}  # the slots of `lazy` calls made outside an App's frame (a test, `render_to_string`)
# set by the App while it draws (its own slots); a ContextVar, so Apps in two threads keep theirs apart too
lazy_slots: ContextVar[LazySlots] = ContextVar("tuitela_lazy", default=_unowned)


def lazy(fn: Callable[..., Child], *args: Any, key: Hashable = None) -> Node:
    """`fn(*args)`, called only when `args` changed (by equality) since the last call for this `fn` and `key`;
    otherwise the subtree built last time is used again. For a part of a big view that rarely changes:

        Col(header(m.title), *(lazy(message_view, msg, key=msg.id) for msg in m.messages))

    `fn` may yield its nodes (collected once, then kept). `fn` must depend only on `args`. Give each call of the
    same `fn` in one view its own `key` (an item's id), or they take turns in one slot and every call builds again.
    Each App keeps its own slots: two Apps in one process never share a subtree."""
    slots = lazy_slots.get()
    slot = (fn, key)
    cached = slots.get(slot)
    if cached is not None and cached[0] == args:
        return cached[1]
    node = as_node(fn(*args))
    if cached is None and len(slots) >= LAZY_SLOTS:
        del slots[next(iter(slots))]  # shortcut: drops the oldest slot, not the least used; fine for one view
    slots[slot] = (args, node)
    return node


def each(items: Iterable[Any], fn: Callable[..., Child], *shared: Any,
         key: Callable[[Any], Hashable] | None = None) -> list[Node]:
    """`lazy(fn, item, *shared)` for every item: the node of an item is built again only when the item (or
    `shared`) changed. The easy way to draw a long list of items:

        Viewport(Col(*each(m.messages, message_view, m.compact)), m.scroll)   # message_view(msg, compact)

    Each item has its own slot: its position, or `key(item)` (an id) when items move or get removed."""
    return [lazy(fn, item, *shared, key=i if key is None else key(item))
            for i, item in enumerate(items)]


def render(node: Child, w: int, h: int, base: CellStyle | None = None, ctx: RenderContext | None = None) -> Buffer:
    node = as_node(node)
    buf = Buffer(w, h, ctx=ctx) if base is None else Buffer(w, h, base, ctx)
    outer, RenderContext.active = RenderContext.active, ctx
    try:
        node.render(buf, Rect(0, 0, w, h))
        while buf.floats:  # a float may register another; draw until empty
            floating, rect = buf.floats.pop(0)
            area = place_float(rect, w, h)
            hide_cursor(buf, area)
            floating.render(buf, area)
    finally:
        RenderContext.active = outer
    return buf


def hide_cursor(buf: Buffer, area: Rect) -> None:
    """Something is drawn over `area`: the terminal cursor below it (a field's) must not show through."""
    if buf.cursor is not None and area.contains(buf.cursor[0], buf.cursor[1]):
        buf.cursor = None


def place_float(rect: Rect, w: int, h: int) -> Rect:
    """Keep the float on screen: if it does not fit below, move it above the origin line."""
    height = min(rect.h, h)
    y = rect.y
    if y + height > h:
        above = rect.y - 1 - height  # rect.y is the line right below the field that opened the float
        y = above if above >= 0 else max(0, h - height)
    x = max(0, min(rect.x, w - rect.w))
    return Rect(x, y, min(rect.w, w), height)


def render_to_string(node: Child, w: int, h: int) -> str:
    """Render without a terminal and return the plain text. Good for tests."""
    return "\n".join(render(node, w, h).lines()).rstrip("\n")
