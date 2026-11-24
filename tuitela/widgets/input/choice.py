"""Choices: RadioGroup and MultiSelect.

    RadioGroup(SIZES, m.size, on_change=set_size)          # set_size(m, option): a plain value and a callback
    langs: MultiSelectState = MultiSelectState()           # in the model
    MultiSelect(m.langs, LANGS, on_change=langs_changed)   # langs_changed(m, chosen options)
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any

from ...core.keys import Click, Key, Scroll
from ...core.state import Model, clamp
from ...render.buffer import Buffer
from ...render.geometry import Rect, first_shown
from ...render.node import UNSET, Widget
from ...render.style import Style, StyleLike
from ...render.text import str_width

_MOVES = {"up": -1, "k": -1, "down": 1, "j": 1}
_ENDS = ("home", "end")


def _row(node: Widget, msg: Click, count: int) -> int | None:
    """The row of a click target `(tag, row)` of this widget among `count` rows, or None."""
    row = node._clicked_row(msg.target)
    return row if row is not None and 0 <= row < count else None


# ---------------------------------------------------------------- radio


class RadioGroup(Widget):
    """Exclusive options: (●) selected, ( ) the others.

        RadioGroup(["pix", "card", "invoice"], m.payment, on_change=set_payment)   # set_payment(m, option)

    `selected` is the chosen option or its index. ↑/↓ (k/j), home/end or a click choose another one and call
    `on_change(model, option)`.
    """

    __slots__ = ("options", "selected")

    def __init__(self, options: Sequence[str], selected: int | str = 0, *, on_change: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, focused: bool | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, focused=focused, key=key, value=value, on={"change": on_change}, **layout)
        self.options = options
        self.selected = options.index(selected) if isinstance(selected, str) else selected

    def handles(self, msg: Any) -> bool:
        if "change" not in self.on:
            return False
        if isinstance(msg, Click):
            return _row(self, msg, len(self.options)) is not None
        return getattr(msg, "name", None) in _MOVES or getattr(msg, "name", None) in _ENDS

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        last = max(0, len(self.options) - 1)
        row = _row(self, msg, len(self.options)) if isinstance(msg, Click) else None
        name = getattr(msg, "name", None) or ""
        steps = {"home": -len(self.options), "end": len(self.options), **_MOVES}
        new = row if row is not None else clamp(self.selected + steps.get(name, 0), 0, last)
        return None, ((("change", self.options[new]),) if new != self.selected and self.options else ())

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, max((str_width(o) + 4 for o in self.options), default=0)), len(self.options)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        tag = self._tag()
        for i, option in enumerate(self.options[: rect.h]):
            line = Rect(rect.x, rect.y + i, rect.w, 1)
            on = i == self.selected
            mark = (self.style | Style(fg="$primary", bold=True)) if on else (self.style | Style(fg="$muted"))
            x = buf.put(line.x, line.y, "(●) " if on else "( ) ", mark.cell, line)
            label = self.style | (Style(fg="$primary", bold=True) if on and self.focused else Style())
            buf.put(x, line.y, option, label.cell, line)
            buf.regions.append(((tag, i), line))


# ---------------------------------------------------------------- multiple selection


class MultiSelectState(Model):
    """Cursor and the set of chosen indices. ↑/↓ moves, space toggles, `a` all, `n` none.

        sel = MultiSelectState(count=3).handle(Key(" "))   # sel.chosen == frozenset({0})

    Drawn by `MultiSelect(state, options)`, `count` follows the options by itself.
    """

    cursor: int = 0
    chosen: frozenset = frozenset()
    count: int = 0
    hints = (("space", "toggle"), ("a", "all"), ("n", "none"))

    def __post_init__(self) -> None:
        if self.count < 0:
            raise ValueError(f"MultiSelectState: count cannot be negative (got {self.count})")

    def toggle(self, index: int) -> MultiSelectState:
        return self.set(chosen=self.chosen ^ {index}) if 0 <= index < self.count else self

    def handles(self, key: Key) -> bool:
        return getattr(key, "name", None) in _MOVES or getattr(key, "name", None) in (" ", "a", "n")

    def handle(self, key: Key) -> MultiSelectState:
        name = key.name
        if name in _MOVES:
            return self.set(cursor=clamp(self.cursor + _MOVES[name], 0, max(0, self.count - 1)))
        if name == " ":
            return self.toggle(self.cursor)
        if name == "a":
            return self.set(chosen=frozenset(range(self.count)))
        if name == "n":
            return self.set(chosen=frozenset())
        return self


class MultiSelect(Widget):
    """List with checkboxes and a `›` cursor.

        MultiSelect(m.langs, ["python", "rust", "go"], on_change=langs_changed)   # langs_changed(m, options)

    The App routes the keys of the focused MultiSelect (↑/↓ move, space toggles, a all, n none), the clicks
    (a click on a row moves there and toggles it) and the wheel; each change calls `on_change(model, chosen)`
    with the chosen options.
    """

    __slots__ = ("options",)
    default_focus = True  # drawn without an App, the cursor shows

    def __init__(self, state: MultiSelectState, options: Sequence[str], *, on_change: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, focused: bool | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, state=state, focused=focused, key=key, value=value, on={"change": on_change},
                         **layout)
        self.options = options

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return _row(self, msg, len(self.options)) is not None
        return isinstance(msg, Scroll) or self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state.set(count=len(self.options)) if self.state.count != len(self.options) else self.state
        if isinstance(msg, Click):
            i = _row(self, msg, len(self.options))
            new = state.set(cursor=i).toggle(i)
        elif isinstance(msg, Scroll):  # the wheel moves the cursor
            new = state.set(cursor=clamp(state.cursor + msg.delta, 0, max(0, state.count - 1)))
        else:
            new = state.handle(msg)
        chosen = tuple(o for i, o in enumerate(self.options) if i in new.chosen)
        return new, ((("change", chosen),) if new.chosen != self.state.chosen else ())

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, max((str_width(o) + 6 for o in self.options), default=0)), len(self.options)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        tag = self._tag()
        start = first_shown(self.state.cursor, rect.h)
        for row, i in enumerate(range(start, min(len(self.options), start + rect.h))):
            line = Rect(rect.x, rect.y + row, rect.w, 1)
            here = i == self.state.cursor and self.focused
            base = self.style | (Style(fg="$primary", bold=True) if here else Style())
            x = buf.put(line.x, line.y, "› " if here else "  ", base.cell, line)
            on = i in self.state.chosen
            x = buf.put(x, line.y, "[✓] " if on else "[ ] ", Style(fg="$success" if on else "$muted").cell, line)
            buf.put(x, line.y, self.options[i], base.cell, line)
            buf.regions.append(((tag, i), line))
