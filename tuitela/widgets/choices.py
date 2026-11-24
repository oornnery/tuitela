"""Choices: RadioGroup, MultiSelect, Stepper (wizard), KeyValueEditor and ClosableTabs.

    chosen: MultiSelectState = MultiSelectState(count=len(OPTIONS))      # in the model
    m.set(chosen=m.chosen.handle(key))                                    # in update
    MultiSelect(OPTIONS, m.chosen, id="options")                          # in the view
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from typing import Any

from ..core.drag import DRAGGED, DROP, DROP_BAR, Drag, drop_bar_x, drop_index
from ..core.keys import Click, Key
from ..core.state import Field, Model, clamp, insert_at, remove_at, set_at
from ..layout.stack import Col, Row
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Component, Node, Text
from ..render.style import Style, StyleLike
from ..render.text import str_width
from .forms import Input
from .lists import SELECTED

# ---------------------------------------------------------------- radio


class RadioGroup(Node):
    """Exclusive options: (●) selected, ( ) the others. With `id`, each option is a target `(id, index)`.

        RadioGroup(["pix", "card", "invoice"], m.payment.index, focused=True, id="payment")
    """

    __slots__ = ("focused", "options", "selected")

    def __init__(self, options: Sequence[str], selected: int = 0, *, focused: bool = False, style: StyleLike = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        self.options, self.selected, self.focused = options, selected, focused

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, max((str_width(o) + 4 for o in self.options), default=0)), len(self.options)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        for i, option in enumerate(self.options[: rect.h]):
            line = Rect(rect.x, rect.y + i, rect.w, 1)
            on = i == self.selected
            mark = (self.style | Style(fg="$primary", bold=True)) if on else (self.style | Style(fg="$muted"))
            x = buf.put(line.x, line.y, "(●) " if on else "( ) ", mark.cell, line)
            label = self.style | (Style(fg="$primary", bold=True) if on and self.focused else Style())
            buf.put(x, line.y, option, label.cell, line)
            if self.id is not None:
                buf.regions.append(((self.id, i), line))


# ---------------------------------------------------------------- multiple selection

_MOVES = {"up": -1, "k": -1, "down": 1, "j": 1}


class MultiSelectState(Model):
    """Cursor and the set of chosen indices. ↑/↓ moves, space toggles, `a` all, `n` none.

        sel = MultiSelectState(count=3).handle(Key(" "))   # sel.chosen == frozenset({0})
    """

    cursor: int = 0
    chosen: frozenset = frozenset()
    count: int = 0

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


class MultiSelect(Node):
    """List with checkboxes and a `›` cursor. With `id`, each row is a target `(id, index)`.

        MultiSelect(["python", "rust", "go"], m.languages, id="languages")
    """

    __slots__ = ("focused", "options", "state")

    def __init__(self, options: Sequence[str], state: MultiSelectState, *, focused: bool = True,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.options, self.state, self.focused = options, state, focused

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, max((str_width(o) + 6 for o in self.options), default=0)), len(self.options)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        start = max(0, self.state.cursor - rect.h + 1)
        for row, i in enumerate(range(start, min(len(self.options), start + rect.h))):
            line = Rect(rect.x, rect.y + row, rect.w, 1)
            here = i == self.state.cursor and self.focused
            base = self.style | (Style(fg="$primary", bold=True) if here else Style())
            x = buf.put(line.x, line.y, "› " if here else "  ", base.cell, line)
            on = i in self.state.chosen
            x = buf.put(x, line.y, "[✓] " if on else "[ ] ", Style(fg="$success" if on else "$muted").cell, line)
            buf.put(x, line.y, self.options[i], base.cell, line)
            if self.id is not None:
                buf.regions.append(((self.id, i), line))


# ---------------------------------------------------------------- wizard


class Stepper(Node):
    """Step wizard header: ✓ done, ● current, ○ pending. `current == len(steps)`: all done.

        Stepper(["Account", "Address", "Payment"], m.step)
    """

    __slots__ = ("current", "steps")

    def __init__(self, steps: Sequence[str], current: int = 0, *, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        if not 0 <= current <= len(steps):
            raise ValueError(f"Stepper: current must be between 0 and {len(steps)} (got {current})")
        self.steps, self.current = steps, current

    def _text(self) -> Text:
        parts: list[tuple[str, str]] = []
        for i, step in enumerate(self.steps):
            if i:
                parts.append((" ── ", "$border"))
            if i < self.current:
                parts.append((f"✓ {step}", "$success"))
            elif i == self.current:
                parts.append((f"● {step}", "bold $primary"))
            else:
                parts.append((f"○ {step}", "$muted"))
        return Text(*parts, style=self.style, wrap=False)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._text().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._text().render(buf, rect)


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
    space on the checkbox toggles it. With `id`, each cell is a click target `(id, row, col)`: a click
    moves there (and toggles a checkbox).

        headers = KeyValueState(); m.set(headers=m.headers.handle(key)); headers.pairs()
    """

    rows: tuple = (KeyValueRow(),)
    row: int = 0
    col: int = KEY
    id: Hashable | None = None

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
            return self.set(rows=set_at(self.rows, self.row, r.set(enabled=not r.enabled))) if key.name == " " else self
        changed = r.set(key=r.key.handle(key)) if self.col == KEY else r.set(value=r.value.handle(key))
        return self.set(rows=set_at(self.rows, self.row, changed))

    def _cell(self, target: Any) -> tuple[int, int] | None:
        """(row, col) of a click target `(id, row, col)` of this editor, or None."""
        if self.id is None or not isinstance(target, tuple) or len(target) != 3 or target[0] != self.id:
            return None
        row, col = target[1], target[2]
        ok = isinstance(row, int) and isinstance(col, int) and 0 <= row < len(self.rows) and CHECK <= col <= VALUE
        return (row, col) if ok else None

    def handles(self, key: Any) -> bool:
        if isinstance(key, Click):
            return self._cell(key.target) is not None
        if getattr(key, "name", None) in ("tab", "shift+tab", "up", "down", "enter", "ctrl+d"):
            return True
        if self.col == CHECK:
            return getattr(key, "name", None) == " "
        return (self.current.key if self.col == KEY else self.current.value).handles(key)

    def handle(self, key: Any) -> KeyValueState:
        if isinstance(key, Click):
            cell = self._cell(key.target)
            if cell is None:
                return self
            moved = self.set(row=cell[0], col=cell[1])
            return moved._edit(Key(" ")) if cell[1] == CHECK else moved
        match key.name:
            case "tab":
                return self._step(1)
            case "shift+tab":
                return self._step(-1)
            case "up" | "down":
                return self.set(row=clamp(self.row + (1 if key.name == "down" else -1), 0, len(self.rows) - 1))
            case "enter":
                return self.set(rows=insert_at(self.rows, self.row + 1, KeyValueRow()), row=self.row + 1, col=KEY)
            case "ctrl+d":
                return self.set(rows=remove_at(self.rows, self.row))  # __post_init__ fixes the row
        return self._edit(key)


class KeyValueEditor(Component):
    """Editable key-value table (headers, variables, parameters). With a `KeyValueState(id=...)`, the cells
    are click targets `(id, row, col)`.

        KeyValueEditor(m.headers, focused=m.focus == "headers")
    """

    __slots__ = ("focused", "state")

    def __init__(self, state: KeyValueState, *, focused: bool = True, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.state, self.focused = state, focused

    def _line(self, i: int, r: KeyValueRow) -> Row:
        def here(col: int) -> bool:
            return self.focused and self.state.row == i and self.state.col == col

        def cell(col: int) -> Hashable | None:
            return None if self.state.id is None else (self.state.id, i, col)

        check = Text("[✓]" if r.enabled else "[ ]",
                     style=SELECTED if here(CHECK) else ("$success" if r.enabled else "$muted"), width=CHECK_WIDTH,
                     id=cell(CHECK))
        dim = Style() if r.enabled else Style(fg="$muted")
        return Row(check, Input(r.key, placeholder="key", focused=here(KEY), style=dim, grow=1, id=cell(KEY)),
                   Text(" │ ", style="$border"),
                   Input(r.value, placeholder="value", focused=here(VALUE), style=dim, grow=1, id=cell(VALUE)))

    def build(self) -> Node:
        header = Row(Text("", width=CHECK_WIDTH), Text("key", style="bold $muted", grow=1),
                     Text(" │ ", style="$border"), Text("value", style="bold $muted", grow=1))
        return Col(header, *(self._line(i, r) for i, r in enumerate(self.state.rows)), style=self.style)


# ---------------------------------------------------------------- closable tabs

CLOSE = "×"


class ClosableTabs(Node):
    """Tabs with a × to close. With `id`, the label is a target `(id, index)` and the × is `(id, "close", index)`.
    With `drag=` (a `tuitela.drag.Drag`), tabs reorder by dragging the label, as in `Tabs`.

        ClosableTabs(["main.py", "README.md"], m.tab, id="tabs")
    """

    __slots__ = ("active", "drag", "labels")

    def __init__(self, labels: Sequence[str], active: int = 0, *, style: StyleLike = None,
                 drag: Drag | None = None, **layout) -> None:
        super().__init__(style, **layout)
        self.labels, self.active, self.drag = labels, active, drag

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, sum(str_width(lbl) + 5 for lbl in self.labels)), 2

    def _render(self, buf: Buffer, rect: Rect) -> None:
        on = (self.style | Style(fg="$primary", bold=True)).cell
        off = (self.style | Style(fg="$muted")).cell
        if rect.h > 1:
            buf.put(rect.x, rect.y + 1, "─" * rect.w, (self.style | Style(fg="$border")).cell, rect)
        x = rect.x
        dragged, target = drop_index(self.drag, self.id)
        for i, label in enumerate(self.labels):
            active = i == self.active
            look = (self.style | DRAGGED).cell if i == dragged else on if active else off
            end = buf.put(x, rect.y, f" {label} ", look, rect)
            close = buf.put(end, rect.y, f"{CLOSE} ", (self.style | Style(fg="$muted")).cell, rect)
            if i == target and i != dragged:
                buf.put(drop_bar_x(x, close, dragged, i), rect.y, DROP_BAR, DROP.cell, rect)
            if rect.h > 1 and active:
                buf.put(x, rect.y + 1, "━" * (close - x), on, rect)
            if self.id is not None:
                buf.regions.append(((self.id, i), Rect(x, rect.y, end - x, min(2, rect.h))))
                buf.regions.append(((self.id, "close", i), Rect(end, rect.y, close - end, 1)))
            x = close + 1
