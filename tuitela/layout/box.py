"""Boxes: Box, Panel, Collapsible and Rule."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from functools import lru_cache, partial
from typing import Any

from ..core.keys import PICK_KEYS, Click
from ..core.state import Model
from ..render.buffer import Buffer, mix_sgr
from ..render.node import UNSET, Child, Node, Rect, Text, Widget, as_node
from ..render.style import BORDERS, DIM, CellStyle, Style, StyleLike, as_style, default_border, hex_rgb
from ..render.text import str_width, truncate
from ..render.theme import current_theme
from ..widgets.feedback.spinner import Spinner
from .stack import Col

FADE = 0.4  # how close the content of a Panel(dim=True) gets to the background


def box_values(v) -> tuple[int, int, int, int]:
    if isinstance(v, int):
        return v, v, v, v
    if len(v) == 2:
        return (v[0], v[1], v[0], v[1])
    if len(v) == 4:
        return tuple(v)  # type: ignore[return-value]
    raise ValueError("padding: use 1, 2 or 4 values (like in CSS)")


def _child(children: tuple[Child, ...]) -> Node | None:
    if not children:
        return None
    if len(children) == 1:
        return as_node(children[0])
    return Col(*children)


class Box(Node):
    """Border, padding, title and background around a child.

    `loading=True` (or a label: `loading="fetching…"`) fades the content and shows a spinner that turns by
    itself over it, with the label.
    """

    __slots__ = ("border", "border_style", "child", "loading", "padding", "title", "title_align", "title_style")

    @property
    def inert(self) -> bool:
        return not self.loading and (self.child is None or self.child.inert)

    def __init__(
        self,
        *children: Child,
        style: StyleLike = None,
        border: str | bool | None = None,
        border_style: StyleLike = None,
        padding=0,
        title: str | Text | None = None,
        title_style: StyleLike = "bold",
        title_align: str = "left",
        loading: bool | str = False,
        **layout,
    ) -> None:
        super().__init__(style, **layout)
        self.loading = loading
        if border is True:
            border = default_border()
        elif border is False:
            border = None
        if border is not None and border not in BORDERS:
            raise ValueError(f"unknown border: {border!r} (options: {', '.join(BORDERS)})")
        self.child = _child(children)
        self.border = border
        self.border_style = as_style(border_style)
        self.padding = box_values(padding)
        self.title = title
        self.title_style = as_style(title_style)
        self.title_align = title_align

    def _extras(self) -> tuple[int, int, int, int]:
        b = 1 if self.border else 0
        top, right, bottom, left = self.padding
        return top + b, right + b, bottom + b, left + b

    def _measure(self, max_w: int) -> tuple[int, int]:
        t, r, b, left = self._extras()
        cw, ch = self.child.measure(max(0, max_w - left - r)) if self.child else (0, 0)
        if self.title is not None and self.border:
            cw = max(cw, self._title_width() + 4)
        return cw + left + r, ch + t + b

    def text_area(self, rect: Rect) -> Rect:
        return rect.inset(*self._extras())

    def _title_width(self) -> int:
        t = self.title
        return str_width(t.plain if isinstance(t, Text) else t or "") + 2

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._paint(buf, rect)
        if self.loading:
            self._draw_loading(buf, rect.inset(*self._extras()))

    def _draw_loading(self, buf: Buffer, inner: Rect) -> None:
        """The content faded, with a spinner and the label in the middle."""
        if inner.w <= 0 or inner.h <= 0:
            return
        buf.recolor(inner, partial(_fade_cell, bg_hex=current_theme().bg))
        label = self.loading if isinstance(self.loading, str) else ""
        width = 1 + (str_width(label) + 1 if label else 0)
        x, y = inner.x + max(0, (inner.w - width) // 2), inner.y + (inner.h - 1) // 2
        line = Rect(inner.x, y, inner.w, 1)
        Spinner(style="$primary").render(buf, Rect(x, y, 1, 1))
        if label:
            buf.put(x + 2, y, label, as_style("$fg").cell, line)

    def _paint(self, buf: Buffer, rect: Rect) -> None:
        cell = self.style.cell
        buf.fill(rect, " ", cell)
        if self.border and rect.w >= 2 and rect.h >= 2:
            self._draw_border(buf, rect)
        if self.child is not None:
            self.child.render(buf, rect.inset(*self._extras()))

    def _draw_border(self, buf: Buffer, rect: Rect) -> None:
        tl, tr, bl, br, hz, vt = BORDERS[self.border or default_border()]
        bc = (self.style | self.border_style).cell
        x, y, w, h = rect
        buf.put(x, y, tl + hz * (w - 2) + tr, bc, rect)
        buf.put(x, y + h - 1, bl + hz * (w - 2) + br, bc, rect)
        for yy in range(y + 1, y + h - 1):
            buf.put(x, yy, vt, bc, rect)
            buf.put(x + w - 1, yy, vt, bc, rect)
        if self.title is None or w < 6:
            return
        title = self.title if isinstance(self.title, Text) else Text(self.title)
        tw = min(self._title_width() - 2, w - 6)
        free = w - 6 - tw
        tx = x + 3 + {"left": 0, "center": free // 2, "right": free}.get(self.title_align, 0)
        line = Rect(tx - 1, y, tw + 2, 1)
        buf.fill(line, " ", bc)
        Text(title, style=self.style | self.title_style, wrap=False).render(buf, Rect(tx, y, tw, 1))


@lru_cache(maxsize=4096)
def _fade_cell(cs: CellStyle, bg_hex: str) -> CellStyle:
    """Cell foreground blended with the theme background (same math as `anim.blend`); without truecolor, it gets DIM."""
    faded = mix_sgr(cs[0], hex_rgb(bg_hex), FADE)
    if faded is None:
        return cs[0], cs[1], cs[2] | DIM, cs[3]
    return faded, cs[1], cs[2], cs[3]


class Padding(Box):
    """Space around the child: `Padding(child, 1)`, `Padding(child, (1, 2))` or 4 values, like `Box(padding=...)`."""

    __slots__ = ()

    def __init__(self, child: Child, padding=1, style: StyleLike = None, **layout) -> None:
        super().__init__(child, style=style, padding=padding, **layout)


LIT_BORDER, LIT_TITLE = Style(fg="$primary"), Style(fg="$primary", bold=True)


class Panel(Box):
    """Box with a border, a title and a highlight when focused.

        Panel(items, title="Tasks", grow=1)     # lights up when the focused widget is inside it
        Panel(items, title="Log", dim=True)     # inactive panel: faded content
        Panel(items, title="Repos", loading="fetching…")     # faded content under a spinner

    `focused=True/False` pins the highlight (it is decided by the App's focus when left out).
    `dim=True` blends the text color with `$bg` (40%), like `blend(color, "$bg", 0.4)`.
    """

    __slots__ = ("auto", "dim")

    def __init__(
        self,
        *children: Child,
        title: str | Text | None = None,
        focused: bool | None = None,
        dim: bool = False,
        border: str | bool = True,
        padding=(0, 1),
        style: StyleLike = None,
        **kwargs,
    ) -> None:
        self.auto = focused is None and "border_style" not in kwargs
        kwargs.setdefault("border_style", "$primary" if focused else "$border")
        kwargs.setdefault("title_style", "bold $primary" if focused else "bold $fg")
        super().__init__(*children, style=style, border=border, padding=padding, title=title, **kwargs)
        self.dim = dim

    def _paint(self, buf: Buffer, rect: Rect) -> None:
        first = len(buf.widgets)
        super()._paint(buf, rect)
        if self.auto and self.border and buf.ctx is not None and rect.w >= 2 and rect.h >= 2 \
                and any(entry[0] == buf.ctx.focus for entry in buf.widgets[first:]):
            lit = Box(border=self.border, border_style=LIT_BORDER, title=self.title, title_style=LIT_TITLE,
                      title_align=self.title_align, style=self.style)
            lit._draw_border(buf, rect)  # the focus is inside: draw the border again, lit
        if self.dim:
            bg_hex = current_theme().bg
            buf.recolor(rect.inset(*self._extras()), partial(_fade_cell, bg_hex=bg_hex))


class CollapsibleState(Model):
    """Whether a `Collapsible` is open; enter or space (or a click on its header) opens or closes it.

        details: CollapsibleState = CollapsibleState()          # in the model, when the app reads it
        Collapsible("Details", body, open=m.details)
    """

    open: bool = False

    hints = (("enter", "open/close"),)

    def toggle(self) -> CollapsibleState:
        return self.set(open=not self.open)

    def handles(self, msg: Any) -> bool:
        return getattr(msg, "name", None) in PICK_KEYS

    def handle(self, msg: Any) -> tuple[CollapsibleState, tuple[tuple[str, Any], ...]]:
        new = self.toggle()
        return new, (("toggle", new.open),)


class Collapsible(Widget):
    """Section that opens and closes with enter, space or a click on its header.

        Collapsible("Details", body)                                 # the App keeps whether it is open
        Collapsible("Details", body, open=m.details)                 # a CollapsibleState in the model
        Collapsible("Details", body, open=m.open, on_toggle=set_open)    # a bool: set_open(m, is_open)

    `on_toggle(model, is_open)` is called after each change. Kept by the App, a Collapsible is known by its title
    (or `key=`, `id=`): give a `key` when two titles repeat. `open=` a bool without `on_toggle` only
    draws; with `id` the header is the click target `id`.
    """

    __slots__ = ("body", "open", "summary", "title")
    own_targets = True

    def __init__(self, title: str | Text, *body: Child, open: bool | CollapsibleState | None = None,
                 summary: str | None = None, on_toggle: Callable | None = None, value: Any = UNSET,
                 key: Hashable | None = None, focused: bool | None = None, style: StyleLike = None,
                 **layout) -> None:
        state = open if isinstance(open, CollapsibleState) else CollapsibleState() if open is None else None
        if open is None and key is None:  # found by its key before it is measured (its height depends on it)
            key = layout.get("id") or ("collapsible", title if isinstance(title, str) else title.plain)
        super().__init__(style, state=state, focused=focused, key=key, value=value, on={"toggle": on_toggle},
                         **layout)
        self.title = title
        self.body = _child(body)
        self.open = state.open if state is not None else bool(open)
        self.summary = summary

    def adopt(self, state: Any) -> None:
        super().adopt(state)
        if isinstance(self.state, CollapsibleState):
            self.open = self.state.open

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return msg.target == self._tag()
        return getattr(msg, "name", None) in PICK_KEYS

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        if self.state is None:
            return None, (("toggle", not self.open),)
        new = self.state.toggle()
        return new, (("toggle", new.open),)

    def _header(self) -> Text:
        icon = ("▾ " if self.open else "▸ ", "$primary")
        look = "bold underline $primary" if self.focused and self.wired() else "bold"
        title = self.title if isinstance(self.title, Text) else Text(self.title, style=look)
        tail = [] if self.open or not self.summary else [(f"  {self.summary}", "$muted")]
        return Text(icon, title, *tail, style=self.style, wrap=False)

    def _measure(self, max_w: int) -> tuple[int, int]:
        hw, hh = self._header().measure(max_w)
        if not self.open or self.body is None:
            return hw, hh
        bw, bh = self.body.measure(max(0, max_w - 2))
        return max(hw, bw + 2), hh + bh

    def _render(self, buf: Buffer, rect: Rect) -> None:
        header = Rect(rect.x, rect.y, rect.w, 1)
        tag = self._tag() if self.wired() else self.id
        if tag is not None:
            buf.regions.append((tag, header))
        self._header().render(buf, header)
        if self.open and self.body is not None and rect.h > 1:
            self.body.render(buf, Rect(rect.x + 2, rect.y + 1, max(0, rect.w - 2), rect.h - 1))


class Rule(Node):
    """Horizontal line, with an optional title."""

    inert = True
    __slots__ = ("char", "title")

    def __init__(self, title: str | None = None, *, style: StyleLike = "$border", char: str = "─", **layout) -> None:
        super().__init__(style, **layout)
        self.title = title
        self.char = char

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cell = self.style.cell
        buf.put(rect.x, rect.y, self.char * rect.w, cell, rect)
        if self.title:
            t = truncate(f" {self.title} ", max(0, rect.w - 4))
            buf.put(rect.x + 2, rect.y, t, (self.style | Style(bold=True)).cell, rect)


# lowercase alias to build the view with less noise
box = Box
