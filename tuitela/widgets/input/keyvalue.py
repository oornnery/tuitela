"""KeyValueEditor, KeyValueRow and KeyValueState: an editable table of key/value pairs.

    headers: KeyValueState = KeyValueState()                     # in the model
    KeyValueEditor(m.headers, on_change=headers_changed)         # headers_changed(m, pairs)
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from ...core.keys import TAB_KEYS, Click, Key
from ...core.state import Field, Model, clamp, insert_at, remove_at, set_at
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import UNSET, Col, Node, Row, Text, Widget
from ...render.style import Style, StyleLike
from ..common import SELECTED
from .field import Input

# ---------------------------------------------------------------- key-value

CHECK, KEY, VALUE = 0, 1, 2  # editor columns
CHECK_WIDTH = 4


class KeyValueRow(Model):
    """An editor row: enabled or not, key and value."""

    enabled: bool = True
    key: Field = Field()
    value: Field = Field()


class KeyValueState(Model):
    """Rows of (enabled, key, value), like Posting's headers table.
    tab/shift+tab move through the cells, ↑/↓ change row, enter adds a row, ctrl+d deletes,
    space on the checkbox toggles it. A click on a cell of the `KeyValueEditor` moves there (and toggles a
    checkbox).

        headers = KeyValueState(); headers.pairs()
    """

    rows: tuple = (KeyValueRow(),)
    row: int = 0
    col: int = KEY
    keeps = ("tab",)  # tab walks the cells; at the last cell (shift+tab at the first) it leaves the editor
    hints = (("tab", "next cell"), ("enter", "add row"), ("ctrl+d", "delete row"))

    def __post_init__(self) -> None:
        if not self.rows:
            object.__setattr__(self, "rows", (KeyValueRow(),))
        if not 0 <= self.col <= VALUE:
            raise ValueError(f"KeyValueState: col must be 0, 1 or 2 (got {self.col})")
        object.__setattr__(self, "row", clamp(self.row, 0, len(self.rows) - 1))

    @property
    def current(self) -> KeyValueRow:
        return self.rows[self.row]

    def pairs(self) -> tuple[tuple[str, str], ...]:
        """(key, value) of the enabled rows with a non-empty key."""
        return tuple((r.key.value, r.value.value) for r in self.rows if r.enabled and r.key.value)

    def _step(self, delta: int) -> KeyValueState:
        cell = clamp(self.row * (VALUE + 1) + self.col + delta, 0, len(self.rows) * (VALUE + 1) - 1)
        return self.set(row=cell // (VALUE + 1), col=cell % (VALUE + 1))

    def _edit(self, key: Key) -> KeyValueState:
        r = self.current
        if self.col == CHECK:
            toggled = r.set(enabled=not r.enabled)
            return self.set(rows=set_at(self.rows, self.row, toggled)) if getattr(key, "name", None) == " " else self
        changed = r.set(key=r.key.handle(key)) if self.col == KEY else r.set(value=r.value.handle(key))
        return self.set(rows=set_at(self.rows, self.row, changed))

    def at(self, row: int, col: int) -> KeyValueState:
        """Move to a cell, as a click does (a click on a checkbox also toggles it)."""
        moved = self.set(row=row, col=col)
        return moved._edit(Key(" ")) if col == CHECK else moved

    def at_edge(self, name: str) -> bool:
        """True when tab is on the last cell or shift+tab on the first: the key leaves the editor."""
        last = (self.row, self.col) == (len(self.rows) - 1, VALUE)
        return (name == "tab" and last) or (name == "shift+tab" and (self.row, self.col) == (0, CHECK))

    def cell(self, target: Any, tag: Hashable) -> tuple[int, int] | None:
        """(row, col) of a click target `(tag, row, col)` of this editor, or None."""
        if tag is None or not isinstance(target, tuple) or len(target) != 3 or target[0] != tag:
            return None
        row, col = target[1], target[2]
        ok = isinstance(row, int) and isinstance(col, int) and 0 <= row < len(self.rows) and CHECK <= col <= VALUE
        return (row, col) if ok else None

    def handles(self, key: Any) -> bool:
        if getattr(key, "name", None) in ("tab", "shift+tab", "up", "down", "enter", "ctrl+d"):
            return True
        if self.col == CHECK:
            return getattr(key, "name", None) == " "
        return (self.current.key if self.col == KEY else self.current.value).handles(key)

    def handle(self, key: Any) -> KeyValueState:
        match getattr(key, "name", None):  # a Paste has no name: it goes to the cell
            case "tab" | "shift+tab":
                return self._step(TAB_KEYS[key.name])
            case "up" | "down":
                return self.set(row=clamp(self.row + (1 if key.name == "down" else -1), 0, len(self.rows) - 1))
            case "enter":
                return self.set(rows=insert_at(self.rows, self.row + 1, KeyValueRow()), row=self.row + 1, col=KEY)
            case "ctrl+d":
                return self.set(rows=remove_at(self.rows, self.row))  # __post_init__ fixes the row
        return self._edit(key)


class KeyValueEditor(Widget):
    """Editable key-value table (headers, variables, parameters).

        KeyValueEditor(m.headers, on_change=headers_changed)     # headers_changed(m, pairs)

    The App routes the keys of the focused editor: tab/shift+tab walk the cells (and leave the editor at the
    ends), ↑/↓ change row, enter adds a row, ctrl+d deletes, space toggles a checkbox; a click moves to a cell.
    Each change of `state.pairs()` calls `on_change(model, pairs)`. The cells are click targets
    `(tag, row, col)`, the tag being the `id` if given, else the widget.
    """

    __slots__ = ()
    default_focus = True  # drawn without an App, the current cell shows its cursor

    def __init__(self, state: KeyValueState, *, on_change: Callable | None = None, value: Any = UNSET,
                 key: Hashable | None = None, style: StyleLike = None,
                 **layout) -> None:
        super().__init__(style, state=state, key=key, value=value, on={"change": on_change},
                         **layout)

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self.state.cell(msg.target, self._tag()) is not None
        name = getattr(msg, "name", None)
        return not (name in TAB_KEYS and self.state.at_edge(name)) and self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        new = state.at(*state.cell(msg.target, self._tag())) if isinstance(msg, Click) else state.handle(msg)
        return new, ((("change", new.pairs()),) if new.pairs() != state.pairs() else ())

    def _line(self, i: int, r: KeyValueRow) -> Row:
        def here(col: int) -> bool:
            return self.focused and self.state.row == i and self.state.col == col

        tag = self._tag()
        mark = "[✓]" if r.enabled else "[ ]"
        check = Text(mark, style=SELECTED if here(CHECK) else ("$success" if r.enabled else "$muted"),
                     width=len(mark), id=(tag, i, CHECK))
        gap = Text(" " * (CHECK_WIDTH - len(mark)))  # outside the mark, so its highlight does not touch the key
        dim = Style() if r.enabled else Style(fg="$muted")
        return Row(check, gap, Input(r.key, placeholder="key", style=dim, grow=1, id=(tag, i, KEY)).pin(here(KEY)),
                   Text(" │ ", style="$border"),
                   Input(r.value, placeholder="value", style=dim, grow=1, id=(tag, i, VALUE)).pin(here(VALUE)))

    def _tree(self) -> Node:
        header = Row(Text("", width=CHECK_WIDTH), Text("key", style="bold $muted", grow=1),
                     Text(" │ ", style="$border"), Text("value", style="bold $muted", grow=1))
        return Col(header, *(self._line(i, r) for i, r in enumerate(self.state.rows)), style=self.style)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._tree().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._tree().render(buf, rect)
