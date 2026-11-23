"""Autocomplete: a text field with suggestions in a floating dropdown.

    field: Suggest = Suggest()                                   # in the model
    m.set(field=m.field.handle(key, ITEMS))                      # in update
    Autocomplete(m.field, ITEMS, placeholder="header…")          # in the view

`ITEMS` are strings or (text, description) pairs. ↑/↓ chooses, tab/enter accepts, esc closes.
With an `id` (`Suggest(id="city")`), a click on a row picks it and a click anywhere else closes the dropdown:

    update.bind("city", args=lambda m: (CITIES,))
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from typing import Any

from ..core.keys import Click
from ..core.state import Field, Model
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node, Text
from ..render.style import Style, StyleLike
from ..render.text import str_width
from .forms import Input
from .lists import Dropdown

Item = "str | tuple[str, str]"
MAX_ROWS = 6


def _pair(item) -> tuple[str, str]:
    return (item, "") if isinstance(item, str) else (item[0], item[1])


class Suggest(Model):
    """Autocomplete state: the text, the highlighted item and whether the dropdown is open.
    `id` names the dropdown rows' click targets `(id, row)` (the `Autocomplete` takes it as its own id)."""

    field: Field = Field()
    index: int = 0
    open: bool = True
    fuzzy: bool = False  # False: only what starts with the text; True: letters in order, at any position
    id: Hashable | None = None

    @property
    def value(self) -> str:
        return self.field.value

    def matches(self, items: Sequence) -> list[tuple[str, str]]:
        """Items matching the typed text (none if the field is empty or already an exact item)."""
        q = self.field.value.lower()
        if not q:
            return []
        pairs = [_pair(i) for i in items]
        if self.fuzzy:
            found = [p for p in pairs if _subsequence(q, p[0].lower())]
        else:
            found = [p for p in pairs if p[0].lower().startswith(q)]
        return [p for p in found if p[0].lower() != q]

    def showing(self, items: Sequence) -> list[tuple[str, str]]:
        return self.matches(items) if self.open else []

    def _row(self, target: Any) -> int | None:
        """The dropdown row of a click target `(id, row)` of this field, or None."""
        mine = self.id is not None and isinstance(target, tuple) and len(target) == 2 and target[0] == self.id
        return target[1] if mine and isinstance(target[1], int) else None

    def handles(self, key, items: Sequence) -> bool:
        if isinstance(key, Click):
            return bool(self.showing(items))  # a row picks, anything else closes the dropdown
        if self.showing(items) and getattr(key, "name", None) in ("up", "down", "tab", "enter", "esc"):
            return True
        return self.field.handles(key)

    def handle(self, key, items: Sequence) -> Suggest:
        if isinstance(key, Click):
            row = self._row(key.target)
            if row is None:
                return self.set(open=False)
            # the rows are numbered from the top of the visible window, which keeps the highlighted row in view
            # shortcut: assumes the default max_rows; pass the Autocomplete's max_rows here if one ever differs
            first = max(0, min(self.index, len(self.showing(items)) - 1) - MAX_ROWS + 1)
            return self.pick(items, first + row)
        found = self.showing(items)
        if found:
            match getattr(key, "name", None):
                case "up":
                    return self.set(index=(self.index - 1) % len(found))
                case "down":
                    return self.set(index=(self.index + 1) % len(found))
                case "tab" | "enter":
                    return self.set(field=Field(found[min(self.index, len(found) - 1)][0]), index=0, open=False)
                case "esc":
                    return self.set(open=False)
        field = self.field.handle(key)
        changed = field.value != self.field.value
        return self.set(field=field, index=0 if changed else self.index, open=True if changed else self.open)

    def pick(self, items: Sequence, index: int) -> Suggest:
        """Accepts dropdown item `index` (for clicks)."""
        found = self.matches(items)
        return self.set(field=Field(found[index][0]), index=0, open=False) if index < len(found) else self


def _subsequence(q: str, text: str) -> bool:
    pos = 0
    for ch in q:
        pos = text.find(ch, pos) + 1
        if not pos:
            return False
    return True


class _Suggestions(Node):
    """The dropdown rows: matched part highlighted, description on the right."""

    __slots__ = ("found", "index", "query", "target")

    def __init__(self, found, index: int, query: str, target) -> None:
        super().__init__()
        self.found, self.index, self.query, self.target = found, index, query, target

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, len(self.found)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        n = len(self.query)
        for row, (label, desc) in enumerate(self.found[: rect.h]):
            line = Rect(rect.x, rect.y + row, rect.w, 1)
            on = row == self.index
            base = Style(fg="$bg", bg="$primary", bold=True) if on else Style(bg="$surface")
            buf.fill(line, " ", base.cell)
            prefix = label[:n] if label.lower().startswith(self.query.lower()) else ""
            x = buf.put(line.x + 1, line.y, prefix, (base | Style(underline=True, bold=True)).cell, line)
            buf.put(x, line.y, label[len(prefix):], base.cell, line)
            if desc:
                dw = min(str_width(desc), max(0, rect.w - str_width(label) - 4))
                muted = base if on else base | Style(fg="$muted")
                buf.put(line.x + rect.w - dw - 1, line.y, desc[:dw], muted.cell,
                        line)
            if self.target is not None:
                buf.regions.append(((self.target, row), line))


class Autocomplete(Node):
    """Text field with suggestions. The dropdown floats over what is below (or above, if it does not fit).

        Autocomplete(m.city, CITIES)                       # a Suggest: matching and keys are handled for you

    To decide the suggestions yourself (commands, mentions, anything computed from the text), pass a
    `Field` and the rows to show: `suggestions` are strings or (text, description) pairs, `index` is the
    marked row and `query` the part of each row to highlight as typed.

        Autocomplete(m.draft, suggestions=[("/help", "show help")], index=m.menu, query="/he", id="menu")

    With `id` (by default the `Suggest`'s own), each row is a click target `(id, row)`, counted from the
    top of the visible rows.
    """

    __slots__ = ("dropdown_width", "focused", "index", "items", "max_rows", "placeholder", "query", "state",
                 "suggestions")

    def __init__(self, state: Suggest | Field, items: Sequence = (), *, suggestions: Sequence | None = None,
                 index: int = 0, query: str | None = None, placeholder: str = "", focused: bool = True,
                 max_rows: int = MAX_ROWS, dropdown_width: int | None = None, style: StyleLike = None,
                 **layout) -> None:
        if isinstance(state, Suggest):
            layout.setdefault("id", state.id)
        super().__init__(style, **layout)
        if isinstance(state, Field) and suggestions is None:
            raise ValueError("Autocomplete: with a Field, pass the rows in suggestions=")
        self.state = state
        self.items = items
        self.suggestions = suggestions
        self.index = index
        self.query = query
        self.placeholder = placeholder
        self.focused = focused
        self.max_rows = max_rows
        self.dropdown_width = dropdown_width

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _found(self) -> tuple[list[tuple[str, str]], int, str]:
        """(rows, marked row, typed text to highlight)."""
        field = self.state if isinstance(self.state, Field) else self.state.field
        query = field.value if self.query is None else self.query
        if self.suggestions is not None:
            return [_pair(i) for i in self.suggestions], self.index, query
        state = self.state
        return (state.showing(self.items), state.index, query) if isinstance(state, Suggest) else ([], 0, query)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        field = self.state if isinstance(self.state, Field) else self.state.field
        Input(field, placeholder=self.placeholder, focused=self.focused, style=self.style).render(buf, rect)
        found, index, query = self._found() if self.focused else ([], 0, "")
        if not found:
            return
        index = min(index, len(found) - 1)
        start = max(0, index - self.max_rows + 1)
        visible = found[start : start + self.max_rows]
        fit = max(str_width(a) + str_width(b) for a, b in visible) + 6
        width = min(buf.w, self.dropdown_width or max(rect.w, fit))
        menu = Dropdown(_Suggestions(visible, index - start, query, self.id), style=Text("").style)
        buf.float(menu, Rect(rect.x, rect.y + 1, width, len(visible)))
