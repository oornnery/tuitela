"""Autocomplete: a text field with suggestions in a floating dropdown.

    city: Suggest = Suggest()                                    # in the model
    Autocomplete(m.city, CITIES, on_pick=go_to)                  # in the view: go_to(m, text)

`CITIES` are strings or (text, description) pairs. ↑/↓ chooses, tab/enter accepts, esc closes; a click on a row
picks it and a click anywhere else closes the dropdown. The App routes all of it to the focused Autocomplete.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any

from ...core.keys import Click
from ...core.state import Field, Model
from ...render.buffer import Buffer
from ...render.geometry import Rect, first_shown
from ...render.node import UNSET, Node, Text, Widget
from ...render.style import Style, StyleLike
from ...render.text import str_width
from .field import Input
from .select import Dropdown

MAX_ROWS = 6
ACCEPT_KEYS = ("tab", "enter")


def _pair(item) -> tuple[str, str]:
    return (item, "") if isinstance(item, str) else (item[0], item[1])


class Suggest(Model):
    """Autocomplete state: the text, the highlighted item and whether the dropdown may show (it shows while
    `open` and something matches). Clicks on the rows are handled by the `Autocomplete` that draws it."""

    field: Field = Field()
    index: int = 0
    open: bool = True
    fuzzy: bool = False  # False: only what starts with the text; True: letters in order, at any position

    @property
    def value(self) -> str:
        return self.field.value

    @property
    def keeps(self) -> tuple[str, ...]:
        return ("tab",) if self.open else ()  # tab accepts a shown suggestion (else it still moves the focus)

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        return (("↑/↓", "choose"), ("tab", "accept"), ("esc", "close")) if self.open and self.value else ()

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

    def handles(self, key, items: Sequence) -> bool:
        if self.showing(items) and getattr(key, "name", None) in ("up", "down", "tab", "enter", "esc"):
            return True
        return self.field.handles(key)

    def handle(self, key, items: Sequence) -> Suggest:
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
    """The dropdown rows: matched part highlighted, description on the right. `first` is the index of the
    first row shown among all the rows: click targets carry the index in all the rows."""

    __slots__ = ("first", "found", "index", "query", "target")

    def __init__(self, found, index: int, query: str, target, first: int = 0) -> None:
        super().__init__()
        self.found, self.index, self.query, self.target, self.first = found, index, query, target, first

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
                buf.regions.append(((self.target, self.first + row), line))


class Autocomplete(Widget):
    """Text field with suggestions. The dropdown floats over what is below (or above, if it does not fit).

        Autocomplete(m.city, CITIES, on_pick=go_to)        # a Suggest: matching, keys and clicks are handled

    Accepting a suggestion (tab, enter or a click on a row) calls `on_pick(model, text)`; each edit calls
    `on_change(model, text)`; enter with no suggestion shown calls `on_submit(model, text)`.

    To decide the suggestions yourself (commands, mentions, anything computed from the text), pass a
    `Field` and the rows to show: `suggestions` are strings or (text, description) pairs, `index` is the
    marked row and `query` the part of each row to highlight as typed.

        Autocomplete(m.draft, suggestions=[("/help", "show help")], index=m.menu, query="/he", id="menu")

    `keeps=("tab",)` keeps tab and shift+tab from moving the focus: they go to your update (to complete a
    suggestion you decide, say).

    Each row is a click target `(tag, i)`, the tag being the `id` if given (else the widget) and `i` the row's
    index in all the rows (the same however many rows show and however far the dropdown scrolled).
    """

    __slots__ = ("dropdown_width", "index", "items", "keeps", "max_rows", "placeholder", "query", "suggestions")
    default_focus = True  # drawn without an App, the field shows its cursor and the dropdown

    def __init__(self, state: Suggest | Field, items: Sequence = (), *, suggestions: Sequence | None = None,
                 index: int = 0, query: str | None = None, placeholder: str = "", on_pick: Callable | None = None,
                 on_change: Callable | None = None, on_submit: Callable | None = None, value: Any = UNSET,
                 key: Hashable | None = None, focused: bool | None = None, max_rows: int = MAX_ROWS,
                 dropdown_width: int | None = None, keeps: tuple[str, ...] = (), style: StyleLike = None,
                 **layout) -> None:
        on = {"pick": on_pick, "change": on_change, "submit": on_submit}
        super().__init__(style, state=state, focused=focused, key=key, value=value, on=on, **layout)
        if isinstance(state, Field) and suggestions is None:
            raise ValueError("Autocomplete: with a Field, pass the rows in suggestions=")
        self.items = items
        self.suggestions = suggestions
        self.index = index
        self.query = query
        self.placeholder = placeholder
        self.max_rows = max_rows
        self.dropdown_width = dropdown_width
        self.keeps = keeps

    def _submits(self, msg: Any) -> bool:
        state = self.state
        shown = isinstance(state, Suggest) and bool(state.showing(self.items))
        return getattr(msg, "name", None) == "enter" and "submit" in self.on and not shown

    def handles(self, msg: Any) -> bool:
        state = self.state
        if self._submits(msg):
            return True
        if isinstance(msg, Click):  # with a Suggest, a row picks and a click anywhere else closes the dropdown
            return isinstance(state, Suggest) and bool(state.showing(self.items))
        return state.handles(msg, self.items) if isinstance(state, Suggest) else state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        if self._submits(msg):
            return state, (("submit", state.value),)
        if not isinstance(state, Suggest):
            new = state.handle(msg)
            return new, ((("change", new.value),) if new.value != state.value else ())
        shown = bool(state.showing(self.items))
        if isinstance(msg, Click):
            row = self._clicked_row(msg.target)
            new = state.set(open=False) if row is None else state.pick(self.items, row)
        else:
            new = state.handle(msg, self.items)
        picked = shown and ((isinstance(msg, Click) and self._clicked_row(msg.target) is not None)
                            or getattr(msg, "name", None) in ACCEPT_KEYS)
        events = (("change", new.value),) if new.value != state.value else ()
        return new, events + ((("pick", new.value),) if picked else ())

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
        start = first_shown(index, self.max_rows)
        visible = found[start : start + self.max_rows]
        fit = max(str_width(a) + str_width(b) for a, b in visible) + 6
        width = min(buf.w, self.dropdown_width or max(rect.w, fit))
        menu = Dropdown(_Suggestions(visible, index - start, query, self._tag(), start), style=Text("").style)
        buf.float(menu, Rect(rect.x, rect.y + 1, width, len(visible)))
