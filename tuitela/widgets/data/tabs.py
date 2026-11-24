"""Tabs and ClosableTabs: a row of tabs.

    Tabs(("Summary", "Notes"), m.tab, on_change=set_tab)                     # set_tab(m, index)
    ClosableTabs(m.files, m.tab, on_change=set_tab, on_close=close_file)    # close_file(m, index)
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any

from ...core.drag import DRAGGED, DROP, DROP_BAR, Drag, drop_bar_x, drop_index
from ...core.keys import SIDE_STEPS, Click
from ...core.state import clamp
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import UNSET, Widget
from ...render.style import Style, StyleLike
from ...render.text import str_width

CLOSE_KEYS = ("delete", "ctrl+w")
CLOSE = "×"
TAB_TARGET, CLOSE_TARGET = 2, 3  # click targets: (tag, index) for a tab, (tag, "close", index) for its ×

Events = tuple[tuple[str, Any], ...]


class Tabs(Widget):
    """Tabs with the active one underlined. Takes 2 rows.

        Tabs(("Summary", "Notes"), m.tab, on_change=set_tab)     # ←/→ (h/l) or a click: set_tab(m, index)

    Without `on_change` it only draws (with `id`, each tab is a click target `(id, index)`).
    With `drag=` and `id`, the dragged tab is dimmed and a bar shows where it will land (reorder with
    `tuitela.drag.reorder`); the clicks on the tabs then go to your update, where the Drag handles them.
    """

    __slots__ = ("active", "drag", "labels")
    closable = False

    def __init__(self, labels: Sequence[str], active: int = 0, *, on_change: Callable | None = None,
                 on_close: Callable | None = None, value: Any = UNSET, key: Hashable | None = None,
                 focused: bool | None = None, style: StyleLike = None, drag: Drag | None = None,
                 **layout) -> None:
        super().__init__(style, focused=focused, key=key, value=value,
                         on={"change": on_change, "close": on_close}, **layout)
        self.labels = labels
        self.active = active
        self.drag = drag

    def _target(self) -> Hashable:
        """The tag of the click targets: this widget when it is wired, else its `id` (or None) for a `Drag`."""
        return self._tag() if self.wired() else self.id

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            t = msg.target
            mine = isinstance(t, tuple) and len(t) in (TAB_TARGET, CLOSE_TARGET) and t[0] == self._tag()
            return mine and self.drag is None  # with a Drag, the press may start a drag: the app's update decides
        name = getattr(msg, "name", None)
        return name in SIDE_STEPS or (self.closable and name in CLOSE_KEYS and bool(self.labels))

    def react(self, msg: Any) -> tuple[Any, Events]:
        last = len(self.labels) - 1
        if isinstance(msg, Click):
            t = msg.target
            if len(t) == CLOSE_TARGET:
                return None, (("close", t[2]),)
            return None, ((("change", t[1]),) if t[1] != self.active else ())
        name = getattr(msg, "name", None)
        if name in CLOSE_KEYS:
            return None, (("close", self.active),)
        new = clamp(self.active + SIDE_STEPS.get(name, 0), 0, last)
        return None, ((("change", new),) if new != self.active else ())

    def _measure(self, max_w: int) -> tuple[int, int]:
        return sum(str_width(lbl) + 2 for lbl in self.labels) + len(self.labels) - 1, 2

    def _looks(self) -> tuple:
        on = (self.style | Style(fg="$primary", bold=True, underline=self.focused and self.wired())).cell
        off = (self.style | Style(fg="$muted")).cell
        return on, off

    def _render(self, buf: Buffer, rect: Rect) -> None:
        on, off = self._looks()
        line = (self.style | Style(fg="$border")).cell
        if rect.h > 1:
            buf.put(rect.x, rect.y + 1, "─" * rect.w, line, rect)
        x = rect.x
        tag = self._target()
        dragged, target = drop_index(self.drag, self.id)
        for i, label in enumerate(self.labels):
            w = str_width(label) + 2
            active = i == self.active
            buf.put(x, rect.y, f" {label} ", (self.style | DRAGGED).cell if i == dragged else on if active else off,
                    rect)
            if i == target and i != dragged:
                buf.put(drop_bar_x(x, x + w, dragged, i), rect.y, DROP_BAR, DROP.cell, rect)
            if rect.h > 1 and active:
                buf.put(x, rect.y + 1, "━" * w, (self.style | Style(fg="$primary", bold=True)).cell, rect)
            if tag is not None:
                buf.regions.append(((tag, i), Rect(x, rect.y, w, min(2, rect.h))))
            x += w + 1


# ---------------------------------------------------------------- closable tabs


class ClosableTabs(Tabs):
    """Tabs with a × to close.

        ClosableTabs(m.files, m.tab, on_change=set_tab, on_close=close_file)     # close_file(m, index)

    A click on the × or del (ctrl+w) on the active tab calls `on_close(model, index)`.
    Without callbacks and with `id`, the label is a target `(id, index)` and the × is `(id, "close", index)`.
    With `drag=` (a `tuitela.drag.Drag`), tabs reorder by dragging the label, as in `Tabs`.
    """

    __slots__ = ()
    closable = True

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, sum(str_width(lbl) + 5 for lbl in self.labels)), 2

    def _render(self, buf: Buffer, rect: Rect) -> None:
        on, off = self._looks()
        if rect.h > 1:
            buf.put(rect.x, rect.y + 1, "─" * rect.w, (self.style | Style(fg="$border")).cell, rect)
        x = rect.x
        tag = self._target()
        dragged, target = drop_index(self.drag, self.id)
        for i, label in enumerate(self.labels):
            active = i == self.active
            look = (self.style | DRAGGED).cell if i == dragged else on if active else off
            end = buf.put(x, rect.y, f" {label} ", look, rect)
            close = buf.put(end, rect.y, f"{CLOSE} ", (self.style | Style(fg="$muted")).cell, rect)
            if i == target and i != dragged:
                buf.put(drop_bar_x(x, close, dragged, i), rect.y, DROP_BAR, DROP.cell, rect)
            if rect.h > 1 and active:
                buf.put(x, rect.y + 1, "━" * (close - x), (self.style | Style(fg="$primary", bold=True)).cell, rect)
            if tag is not None:
                buf.regions.append(((tag, i), Rect(x, rect.y, end - x, min(2, rect.h))))
                buf.regions.append(((tag, "close", i), Rect(end, rect.y, close - end, 1)))
            x = close + 1
