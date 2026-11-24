"""Button: a pressable label.

    Button("Remove", on_click=remove, value=i)                                 # remove(m, i)
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from ...core.keys import PICK_KEYS, Click, Key
from ...render.buffer import Buffer
from ...render.node import UNSET, Rect, Widget
from ...render.style import Style, StyleLike
from ...render.text import str_width
from .field import Callback


class Button(Widget):
    """Button. variant: "primary", "default", "success", "warning" or "error".

        Button("Save", on_click=save)                  # save(m)
        Button("Remove", on_click=remove, value=i)     # remove(m, i): per-item actions without lambdas

    Only the focused button is filled; without focus it is text in the variant color between
    brackets, so two buttons never look selected at once. A click, enter or space calls `on_click`.
    """

    __slots__ = ("label", "variant")

    def __init__(self, label: str, *, on_click: Callback = None, value: Any = UNSET, key: Hashable | None = None,
                 focused: bool | None = None, variant: str = "default", style: StyleLike = None, **layout) -> None:
        super().__init__(style, focused=focused, key=key, value=value, on={"click": on_click}, **layout)
        self.label = label
        self.variant = variant

    def handles(self, msg: Any) -> bool:
        return "click" in self.on and (isinstance(msg, Click) or (isinstance(msg, Key) and msg.name in PICK_KEYS))

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        return None, (("click", None),)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return str_width(self.label) + 4, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        color = "$fg" if self.variant == "default" else f"${self.variant}"
        line = Rect(rect.x, rect.y, rect.w, 1)
        free = rect.w - str_width(self.label)
        x = rect.x + max(0, free // 2)
        if self.focused:
            fill = "$primary" if self.variant == "default" else color
            st = self.style | Style(fg="$bg", bg=fill, bold=True)
            buf.fill(line, " ", st.cell)
            buf.put(x, rect.y, self.label, st.cell, line)
            return
        st = self.style | Style(fg=color)
        edge = (self.style | Style(fg="$muted")).cell
        buf.put(rect.x, rect.y, "[", edge, line)
        buf.put(rect.x + rect.w - 1, rect.y, "]", edge, line)
        buf.put(x, rect.y, self.label, st.cell, line)
