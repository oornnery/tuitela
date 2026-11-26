"""Button and Clickable: a pressable label, and any node as a click target.

    Button("Remove", on_click=remove, value=i)                                 # remove(m, i)
    Button("Save", on_click=save, variant="primary", solid=True)               # a block of color, no brackets
    Button("docs", link="https://tuitela.dev", on_click=opened)                 # a focusable link
    Clickable(Text("≡"), on_click=toggle_raw, value=i, tip="view raw")         # toggle_raw(m, i)
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from ...core.keys import PICK_KEYS, Click, Key
from ...render.anim import blend
from ...render.buffer import Buffer
from ...render.node import UNSET, Child, Rect, Widget, as_node
from ...render.options import Variant
from ...render.style import Style, StyleLike, is_solid, safe_link
from ...render.text import str_width
from .field import Callback

BRACKETS = 4  # columns of "[ " and " ]" around the label
LIT = 0.5  # share of `$fg` mixed into the focused solid button's color: it stands out from the ones at rest


class Button(Widget):
    """Button. variant: "primary", "default", "success", "warning" or "error".

        Button("Save", on_click=save)                  # save(m)
        Button("Remove", on_click=remove, value=i)     # remove(m, i): per-item actions without lambdas

    Only the focused button is filled; without focus it is text in the variant color between
    brackets, so two buttons never look selected at once. A click, enter or space calls `on_click`.

    `solid=True` is the other look: always a block of the variant color (`$border` for "default"), with no
    brackets; the focused one is lighter and bold. Left out, `set_solid` decides.

    `link="https://..."` is a third look: the label underlined in `$primary`, with no brackets, as an OSC 8 link
    the terminal opens itself. With `on_click` it takes the focus (filled while focused) and enter or a click
    calls it; without, it is only the link. Only http, https and mailto links are accepted (`safe_link`).
    """

    __slots__ = ("label", "link", "solid", "variant")

    def __init__(self, label: str, *, on_click: Callback = None, value: Any = UNSET, key: Hashable | None = None,
                 variant: Variant = "default", solid: bool | None = None, link: str | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, key=key, value=value, on={"click": on_click}, **layout)
        self.label = label
        self.variant = variant
        self.solid = is_solid(solid)
        self.link = safe_link(link) if link is not None else None
        if link is not None and self.link is None:
            raise ValueError(f"Button: invalid link {link!r} (use http://, https:// or mailto:)")

    def handles(self, msg: Any) -> bool:
        return "click" in self.on and (isinstance(msg, Click) or (isinstance(msg, Key) and msg.name in PICK_KEYS))

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        return None, (("click", None),)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return str_width(self.label) + (0 if self.link else BRACKETS), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        line = Rect(rect.x, rect.y, rect.w, 1)
        if self.link:
            # a link is underlined at rest; under the focus the filled block says it (an underline would touch the text)
            look = Style(fg="$bg", bg="$primary", bold=True) if self.focused else Style(fg="$primary", underline=True)
            buf.put(rect.x, rect.y, self.label, (self.style | look | Style(link=self.link)).cell, line)
            return
        x = rect.x + max(0, (rect.w - str_width(self.label)) // 2)
        if self.solid or self.focused:
            st = self.style | (self._solid() if self.solid else self._focused())
            buf.fill(line, " ", st.cell)
            buf.put(x, rect.y, self.label, st.cell, line)
            return
        st = self.style | Style(fg="$fg" if self.variant == "default" else f"${self.variant}")
        edge = (self.style | Style(fg="$muted")).cell
        buf.put(rect.x, rect.y, "[", edge, line)
        buf.put(rect.x + rect.w - 1, rect.y, "]", edge, line)
        inner = Rect(rect.x + 1, rect.y, max(0, rect.w - 2), 1)  # a squeezed label is cut, the brackets stay
        buf.put(max(x, inner.x), rect.y, self.label, st.cell, inner)

    def _focused(self) -> Style:
        """The plain button under the focus: the only one filled."""
        return Style(fg="$bg", bg="$primary" if self.variant == "default" else f"${self.variant}", bold=True)

    def _solid(self) -> Style:
        """A solid button: the variant's color at rest, lighter and bold under the focus."""
        plain = self.variant == "default"
        color, text = ("$border", "$fg") if plain else (f"${self.variant}", "$bg")
        if not self.focused:
            return Style(fg=text, bg=color)
        return Style(fg=text, bg=blend(color, "$fg", LIT), bold=True)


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
