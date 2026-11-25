"""Toggles: Checkbox and Switch.

    Checkbox(m.agree, "I accept", on_change=set_agree)                         # set_agree(m, checked)
    Checkbox(m.agree, "I accept", on_change=set_agree, solid=True)             # a filled box, no brackets
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from ...core.keys import PICK_KEYS, Click
from ...render.buffer import Buffer
from ...render.node import UNSET, Rect, Widget
from ...render.style import Style, StyleLike, is_solid
from ...render.text import str_width
from .field import Callback


class _Toggle(Widget):
    """Checkbox and Switch: a plain bool (it cannot be found in the model by identity) and `on_change`."""

    __slots__ = ("checked", "label", "solid")

    def __init__(self, label: str, checked: bool, on_change: Callback, value: Any,
                 key: Hashable | None, solid: bool | None, style: StyleLike, layout: dict) -> None:
        super().__init__(style, key=key, value=value, on={"change": on_change}, **layout)
        self.label = label
        self.checked = checked
        self.solid = is_solid(solid)

    def handles(self, msg: Any) -> bool:
        return "change" in self.on and (isinstance(msg, Click) or getattr(msg, "name", None) in PICK_KEYS)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        return None, (("change", not self.checked),)

    def _mark(self) -> tuple[str, StyleLike]:
        raise NotImplementedError

    def _measure(self, max_w: int) -> tuple[int, int]:
        mark, _ = self._mark()
        return str_width(mark) + (1 + str_width(self.label) if self.label else 0), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        mark, mark_style = self._mark()
        x = buf.put(rect.x, rect.y, mark, (self.style | mark_style).cell, rect)
        if self.label:
            label = self.style | (Style(fg="$primary", bold=True) if self.focused else Style())
            buf.put(x + 1, rect.y, self.label, label.cell, rect)


class Checkbox(_Toggle):
    """[✓] label. `Checkbox(m.agree, "I accept", on_change=set_agree)`: space, enter or a click calls
    `set_agree(model, checked)`. `solid=True` draws the box as a block of color instead of the brackets."""

    __slots__ = ()

    def __init__(self, checked: bool = False, label: str = "", *,
                 on_change: Callback = None, value: Any = UNSET, key: Hashable | None = None,
                 solid: bool | None = None, style: StyleLike = None, **layout) -> None:
        super().__init__(label, checked, on_change, value, key, solid, style, layout)

    def _mark(self):
        if self.solid:
            return (" ✓ ", "bold $bg on $success") if self.checked else ("   ", "$muted on $border")
        return ("[✓]", "bold $success") if self.checked else ("[ ]", "$muted")


class Switch(_Toggle):
    """━━● label. `solid=True` draws a block that says ON or OFF instead of the knob."""

    __slots__ = ()

    def __init__(self, on: bool = False, label: str = "", *,
                 on_change: Callback = None, value: Any = UNSET, key: Hashable | None = None,
                 solid: bool | None = None, style: StyleLike = None, **layout) -> None:
        super().__init__(label, on, on_change, value, key, solid, style, layout)

    def _mark(self):
        if self.solid:
            return (" ON ", "bold $bg on $success") if self.checked else (" OFF", "$fg on $border")
        return ("━━●", "bold $success") if self.checked else ("●━━", "$muted")
