"""RadioGroup: exclusive options over a plain value. (Several choices: `List(..., multi=True)`.)

    RadioGroup(SIZES, m.size, on_change=set_size)          # set_size(m, option): a plain value and a callback
    RadioGroup(SIZES, m.size, on_change=set_size, solid=True)      # the marks as blocks of color
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any

from ...core.keys import Click, Key, row_step
from ...render.buffer import Buffer
from ...render.geometry import Rect, first_shown
from ...render.node import UNSET, Widget
from ...render.style import Style, StyleLike, is_solid
from ...render.text import str_width


class RadioGroup(Widget):
    """Exclusive options: (●) selected, ( ) the others.

        RadioGroup(["pix", "card", "invoice"], m.payment, on_change=set_payment)   # set_payment(m, option)

    `selected` is the chosen option or its index. ↑/↓ (k/j), pgup/pgdn, home/end or a click choose another one
    and call `on_change(model, option)`. It scrolls to keep the chosen option visible. `solid=True` draws
    each mark as a block of color instead of the parentheses.
    """

    __slots__ = ("options", "selected", "solid")

    def __init__(self, options: Sequence[str], selected: int | str = 0, *, on_change: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, solid: bool | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, key=key, value=value, on={"change": on_change}, **layout)
        self.options = options
        self.solid = is_solid(solid)
        self.selected = options.index(selected) if isinstance(selected, str) else selected

    def _choice(self, msg: Any) -> int | None:
        """The option `msg` chooses: a click on one, or a list key (not the wheel: it scrolls what is around)."""
        if isinstance(msg, Click):
            row = self._clicked_row(msg.target)
            return row if row is not None and 0 <= row < len(self.options) else None
        return row_step(msg, self.selected, len(self.options)) if isinstance(msg, Key) else None

    def handles(self, msg: Any) -> bool:
        return "change" in self.on and self._choice(msg) is not None

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        new = self._choice(msg)
        if new is None or new == self.selected or not self.options:
            return None, ()
        return None, (("change", self.options[new]),)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, max((str_width(o) + 4 for o in self.options), default=0)), len(self.options)

    def _mark(self, on: bool) -> tuple[str, Style]:
        if self.solid:
            return (" ● ", Style(fg="$bg", bg="$primary", bold=True)) if on else ("   ", Style(bg="$border"))
        return ("(●)", Style(fg="$primary", bold=True)) if on else ("( )", Style(fg="$muted"))

    def _render(self, buf: Buffer, rect: Rect) -> None:
        tag = self._tag()
        start = first_shown(self.selected, rect.h)
        for row, i in enumerate(range(start, min(len(self.options), start + rect.h))):
            line, option = Rect(rect.x, rect.y + row, rect.w, 1), self.options[i]
            on = i == self.selected
            mark, look = self._mark(on)
            x = buf.put(line.x, line.y, mark, (self.style | look).cell, line) + 1
            label = self.style | (Style(fg="$primary", bold=True) if on and self.focused else Style())
            buf.put(x, line.y, option, label.cell, line)
            buf.regions.append(((tag, i), line))
