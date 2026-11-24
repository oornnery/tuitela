"""Select (a closed field that opens a dropdown), SelectState and Dropdown.

    Select(m.mode, on_change=mode_changed)                                 # a SelectState in the model
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from ...core.keys import PICK_KEYS, Click, row_step
from ...core.state import Model, clamp
from ...render.buffer import Buffer
from ...render.node import UNSET, Node, Rect, Widget
from ...render.style import Style, StyleLike
from ...render.text import str_width, truncate
from ..data.list import Rows

SELECT_CLOSE_KEYS = ("esc", "tab", "shift+tab")
SELECT_MARKER = " ›"  # with a leading space, so it does not touch the dropdown border


class SelectState(Model):
    """A select box's options, the chosen one and whether the dropdown is open.

        mode: SelectState = SelectState(options=("auto", "manual", "off"))     # in the model
        Select(m.mode, on_change=mode_changed)                                # mode_changed(m, option)
        m.mode.value                                                          # "auto"

    Closed: enter or space opens. Open: ↑/↓ move, enter picks, esc or tab closes. While open, the App gives it
    every key and click (an open dropdown is never interrupted by the app's shortcuts); the `Select` widget
    handles the clicks: on an option picks it, on the box toggles it, anywhere else closes it.
    """

    options: tuple = ()
    index: int = 0
    open: bool = False
    highlighted: int = 0

    def __post_init__(self) -> None:  # the options may shrink under the index (a reload with fewer of them)
        last = max(0, len(self.options) - 1)
        object.__setattr__(self, "index", clamp(self.index, 0, last))
        object.__setattr__(self, "highlighted", clamp(self.highlighted, 0, last))

    @property
    def value(self) -> Any:
        return self.options[self.index] if self.options else None

    @property
    def keeps(self) -> tuple[str, ...]:
        return ("tab",) if self.open else ()  # tab closes the open dropdown instead of moving the focus

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        return (("↑/↓", "move"), ("enter", "pick"), ("esc", "close")) if self.open else (("enter", "open"),)

    def handles(self, msg: Any) -> bool:
        if self.open:  # an open dropdown takes every key until it closes
            return getattr(msg, "name", None) is not None
        return getattr(msg, "name", None) in PICK_KEYS

    def handle(self, msg: Any) -> SelectState:
        name = getattr(msg, "name", None)
        if not self.open:
            return self.set(open=True, highlighted=self.index) if name in PICK_KEYS else self
        if name in ("enter", " "):
            return self.set(index=self.highlighted, open=False)
        if name in SELECT_CLOSE_KEYS:
            return self.set(open=False)
        step = row_step(msg, self.highlighted, len(self.options))
        return self if step is None else self.set(highlighted=step)


class Select(Widget):
    """Select box over a `SelectState`. Closed, it shows the value; open, it lists the options in a floating
    dropdown, over whatever is below (it does not push the layout).

        Select(m.mode, on_change=mode_changed)            # the App routes keys and clicks

    Picking an option calls `on_change(model, option)`.
    """

    own_targets = True

    def __init__(self, state: SelectState, *, on_change: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, style: StyleLike = None, **layout) -> None:
        super().__init__(style, state=state, key=key, value=value, on={"change": on_change},
                         **layout)

    def handles(self, msg: Any) -> bool:
        state = self.state
        if isinstance(msg, Click):
            return state.open or msg.target == self._tag()
        return state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        if isinstance(msg, Click):
            target, tag = msg.target, self._tag()
            if state.open and isinstance(target, tuple) and len(target) == 2 and target[0] == tag:
                new = state.set(index=target[1], open=False)
            elif target == tag:
                new = state.set(open=not state.open, highlighted=state.index)
            else:
                new = state.set(open=False)
        else:
            new = state.handle(msg)
        changed = new.index != state.index and new.options
        return new, ((("change", new.value),) if changed else ())

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max((str_width(o) for o in self.state.options), default=0) + 4, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        state, head = self.state, Rect(rect.x, rect.y, rect.w, 1)
        buf.regions.append((self._tag(), head))
        style = self.style | Style(bg="$surface")
        if self.focused:
            style = style | Style(fg="$primary", bold=True)
        buf.fill(head, " ", style.cell)
        value = state.value if state.options else ""
        buf.put(rect.x + 1, rect.y, truncate(value, rect.w - 4), style.cell, head)
        buf.put(rect.x + rect.w - 2, rect.y, "▴" if state.open else "▾", style.cell, head)
        if state.open and state.options:
            options = Rows(state.options, state.highlighted, style=Style(bg="$surface"), marker=SELECT_MARKER,
                           id=self._tag())
            buf.float(Dropdown(options), Rect(rect.x, rect.y + 1, rect.w, len(state.options)))


class Dropdown(Node):
    """Background of a floating menu: fills the area, draws the content on top and the shadow
    (one column to the right and one row below; `shadow=False` removes it)."""

    __slots__ = ("child", "shadow")

    def __init__(self, child: Node, style: StyleLike = "$fg on $surface", *, shadow: bool = True,
                 **layout) -> None:
        super().__init__(style, **layout)
        self.child = child
        self.shadow = shadow

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.shadow:
            buf.shadow(rect)
        buf.fill(rect, " ", self.style.cell)
        self.child.render(buf, rect)
