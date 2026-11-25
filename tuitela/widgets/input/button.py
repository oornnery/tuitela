"""Button and Clickable: a pressable label, and any node as a click target.

    Button("Remove", on_click=remove, value=i)                                 # remove(m, i)
    Clickable(Text("≡"), on_click=toggle_raw, value=i, tip="view raw")         # toggle_raw(m, i)
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from ...core.keys import PICK_KEYS, Click, Key
from ...render.anim import blend
from ...render.buffer import Buffer
from ...render.node import UNSET, Child, Rect, Widget, as_node
from ...render.style import Style, StyleLike
from ...render.text import str_width
from .field import Callback

LIT = 0.5  # share of `$fg` mixed into the focused button's color: it stands out from the ones at rest


class Button(Widget):
    """Button. variant: "primary", "default", "success", "warning" or "error".

        Button("Save", on_click=save)                  # save(m)
        Button("Remove", on_click=remove, value=i)     # remove(m, i): per-item actions without lambdas

    A block of the variant color (`$border` for "default") with the label in the middle. The focused one
    is lighter, bold and underlined, so it stands out in a row of buttons. A click, enter or space calls
    `on_click`.
    """

    __slots__ = ("label", "variant")

    def __init__(self, label: str, *, on_click: Callback = None, value: Any = UNSET, key: Hashable | None = None,
                 variant: str = "default", style: StyleLike = None, **layout) -> None:
        super().__init__(style, key=key, value=value, on={"click": on_click}, **layout)
        self.label = label
        self.variant = variant

    def handles(self, msg: Any) -> bool:
        return "click" in self.on and (isinstance(msg, Click) or (isinstance(msg, Key) and msg.name in PICK_KEYS))

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        return None, (("click", None),)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return str_width(self.label) + 4, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        line = Rect(rect.x, rect.y, rect.w, 1)
        st = self.style | self._look()
        buf.fill(line, " ", st.cell)
        buf.put(rect.x + max(0, (rect.w - str_width(self.label)) // 2), rect.y, self.label, st.cell, line)

    def _look(self) -> Style:
        """The block's colors: the variant's at rest, lighter (with bold and an underline) under the focus."""
        plain = self.variant == "default"
        color, text = ("$border", "$fg") if plain else (f"${self.variant}", "$bg")
        if not self.focused:
            return Style(fg=text, bg=color)
        return Style(fg=text, bg=blend(color, "$fg", LIT), bold=True, underline=True)


class Clickable(Widget):
    """Any node as a click target: a click calls `on_click(model)` (`on_click(model, value)` with `value=`).
    It never takes the focus, so clicking it leaves the focus where it was.

        Clickable(Text("⧉", style="$muted"), on_click=copy_answer, value=i, tip="copy this answer")

    With `tip` and `App(hover=True)`, the App lights it up under the pointer and shows the tip next to it.
    `key=` names it for `Tester.click(key)`. Without `on_click` it only draws its child.
    """

    __slots__ = ("child", "tip")
    own_targets = True  # the target is the widget itself: the App reads its `tip`

    def __init__(self, child: Child, *, on_click: Callback = None, value: Any = UNSET, tip: str = "",
                 key: Hashable | None = None, style: StyleLike = None, **layout) -> None:
        super().__init__(style, key=key, value=value, on={"click": on_click}, focusable=False, **layout)
        self.child = as_node(child)
        self.tip = tip

    def handles(self, msg: Any) -> bool:
        return "click" in self.on and isinstance(msg, Click) and msg.target is self

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        return None, (("click", UNSET),)  # no value of its own: `on_click(model)`, or `value=`

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.wired():
            buf.regions.append((self, rect))
        self.child.render(buf, rect)
