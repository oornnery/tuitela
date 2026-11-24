"""Breadcrumbs: a path of clickable segments.

    Breadcrumbs(("home", "docs", "guide"), on_pick=go_to)       # go_to(m, index): a click, or ←/→ and enter
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any

from ...core.keys import PICK_KEYS, SIDE_STEPS, Click
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import UNSET, Widget
from ...render.style import Style, StyleLike
from ...render.text import str_width
from ..data.list import ListState

CRUMB_ENDS = ("home", "end")
CRUMB_TARGET = 2  # a part's click target: (tag, index)


class CrumbState(ListState):
    """The parts and the marked one, kept by the App for a `Breadcrumbs` with `on_pick`."""

    hints = (("←/→", "move"), ("enter", "open"))


class Breadcrumbs(Widget):
    """Navigable path: home › docs › guide.

        Breadcrumbs(("home", "docs", "guide"), on_pick=go_to)     # go_to(m, index)

    A click on a part, or ←/→ (h/l) to mark one while focused and enter, calls `on_pick(model, index)`.
    The App keeps the marked part (it starts on the last one). With `id` and no `on_pick`, each part
    is a click target `(id, index)` for the app's update.
    """

    __slots__ = ("parts", "separator")

    def __init__(self, parts: Sequence[str], *, on_pick: Callable | None = None, separator: str = " › ",
                 value: Any = UNSET, key: Hashable | None = None, focused: bool | None = None,
                 style: StyleLike = None, **layout) -> None:
        state = CrumbState(tuple(parts), index=len(parts) - 1) if on_pick is not None else None
        super().__init__(style, state=state, focused=focused, key=key, value=value, on={"pick": on_pick}, **layout)
        self.parts = parts
        self.separator = separator

    def adopt(self, state: Any) -> None:
        if isinstance(state, CrumbState) and state.items == self.state.items:  # a new path marks its last part
            self.state = state

    def handles(self, msg: Any) -> bool:
        if self.state is None:
            return False
        if isinstance(msg, Click):
            t = msg.target
            return self._mine(t, CRUMB_TARGET)
        name = getattr(msg, "name", None)
        return name in SIDE_STEPS or name in CRUMB_ENDS or name in PICK_KEYS

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        if isinstance(msg, Click):
            return state.to(msg.target[1]), (("pick", msg.target[1]),)
        name = getattr(msg, "name", None)
        if name in PICK_KEYS:
            return state, (("pick", state.index),)
        if name in CRUMB_ENDS:
            return state.to(0 if name == "home" else len(state.items) - 1), ()
        return state.move(SIDE_STEPS.get(name, 0)), ()

    def _measure(self, max_w: int) -> tuple[int, int]:
        text = self.separator.join(self.parts)
        return min(max_w, str_width(text)), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        x = rect.x
        last = len(self.parts) - 1
        tag = self._tag() if self.state is not None else self.id
        marked = self.state.index if self.state is not None and self.focused else None
        for i, part in enumerate(self.parts):
            st = self.style | (Style(fg="$fg", bold=True) if i == last else Style(fg="$primary"))
            if i == marked:
                st = st | Style(underline=True)
            end = buf.put(x, rect.y, part, st.cell, rect)
            if tag is not None:
                buf.regions.append(((tag, i), Rect(x, rect.y, end - x, 1)))
            x = end
            if i < last:
                x = buf.put(x, rect.y, self.separator, Style(fg="$muted").cell, rect)
