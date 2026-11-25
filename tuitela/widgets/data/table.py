"""Table and TableState: rows under a header, with a marked row, sorting, stripes, drag and cell editing.

    Table(rows, columns=("name", "age"), on_select=show)          # plain rows: the App keeps the mark and the sort
    rows: TableState = TableState(("name", "age"), ROWS)          # in the model, when the app needs the mark
    Table(m.rows, on_select=show, on_sort=sorted_by)              # ↑/↓, pgup/pgdn, home/end, wheel, header click
    Table(m.rows, editable=True, on_edit=save_cell)               # enter or a click on the marked cell edits it
    Table.from_records([{"name": "ana", "age": 31}])              # dicts or dataclasses; numbers on the right
    Table.from_csv(Path("data.csv"), zebra=True)                  # or the CSV text
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import asdict, field, is_dataclass
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path
from typing import Any

from ...core.drag import DRAGGED, DROP, DROP_MARKER
from ...core.keys import PICK_KEYS, SIDE_STEPS, Click, MouseMove, Paste, Release, row_step
from ...core.state import Field, Model, clamp
from ...render.buffer import Buffer, CellStyle
from ...render.geometry import first_shown
from ...render.node import UNSET, Node, Rect, Widget, split_events
from ...render.style import UNDERLINE, Style, StyleLike, as_style
from ...render.text import str_width, truncate
from ..common import SELECTED, empty_node
from ..input.field import Input

WIDTH_SAMPLE = 500  # rows measured to decide the column widths
MAX_CELL_WIDTH = 40
WIDTH_CACHE = 16
CELL_WIDTH_CACHE = 8192  # cell texts whose width is kept
ALIGNS = ("left", "right", "center")
DRAG_PAD = 2  # columns before a draggable Table's cells: the drop marker and a space
HEADER_ROWS = 2  # the header and the line under it
EDIT_KEY = "enter"
ROW_TARGET, CELL_TARGET = 2, 3  # click targets: (tag, position) for a row, (tag, position, column) for a cell
# (rows id, count, headers) -> ((first, last row), widths).
# shortcut: replacing a middle row of a list without changing its size does not remeasure;
# pass a new list (or tuple) when the data changes.
_WIDTHS: dict = {}

Events = tuple[tuple[str, Any], ...]


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _text(cell: Any) -> str:
    return cell if isinstance(cell, str) else "" if cell is None else str(cell)


def _sort_key(cell: Any) -> tuple[int, float, str]:
    """Numbers sort as numbers (and before text), text without case."""
    text = _text(cell)
    try:
        return 0, float(text), ""
    except ValueError:
        return 1, 0.0, text.lower()


def _order(rows: tuple, sort: tuple[int, bool] | None) -> tuple[int, ...]:
    """Positions of the rows in the order they show."""
    if sort is None:
        return tuple(range(len(rows)))
    column, descending = sort

    def key(i: int) -> tuple[int, float, str]:
        row = rows[i]
        return _sort_key(row[column] if column < len(row) else "")

    return tuple(sorted(range(len(rows)), key=key, reverse=descending))


def _records(records: Sequence[Any], columns: Sequence[str] | None) -> tuple[list[str], tuple, list[str]]:
    """(columns, rows of text, alignment) from dicts or dataclasses; number-only columns align right."""
    dicts = [asdict(r) if is_dataclass(r) and not isinstance(r, type) else r for r in records]
    if any(not isinstance(r, Mapping) for r in dicts):
        raise TypeError("Table.from_records: each record must be a dict or a dataclass")
    names = list(columns) if columns is not None else list(dicts[0]) if dicts else []
    align = ["right" if dicts and all(_is_number(r.get(c)) for r in dicts) else "left" for c in names]
    rows = tuple(tuple(_text(r.get(c)) for c in names) for r in dicts)
    return names, rows, align


class TableState(Model):
    """Columns, rows, the marked row, the sort, a drag and the cell being edited. Immutable.

        rows: TableState = TableState(("name", "age"), (("ana", "31"), ("bia", "7")))   # in the model
        m.rows.current                       # the marked row (None when empty)
        m.rows.sort_by(1) / .with_rows(new) / .to(i)

    `index` is the position of the marked row as shown (after sorting); `sort` is `(column, descending)`;
    the rows themselves keep their order (sorting only changes `order`). With `draggable=True`, a row dragged
    with the mouse moves to where it is dropped (and the sort is dropped: the rows take the order shown).
    """

    columns: tuple = ()
    rows: tuple = ()
    index: int = 0
    column: int = 0  # the marked column (where editing starts)
    sort: tuple[int, bool] | None = None
    draggable: bool = False
    editing: Field | None = None  # the text of the cell being edited
    dragging: int | None = None  # position of the row pressed for a drag
    over: int | None = None  # position under the pointer during the drag
    order: tuple[int, ...] = field(default=(), compare=False, repr=False)
    sorted_for: Any = field(default=None, compare=False, repr=False)  # (rows, sort) that `order` was made for

    def __post_init__(self) -> None:
        object.__setattr__(self, "columns", tuple(self.columns))
        object.__setattr__(self, "rows", tuple(self.rows))
        made = self.sorted_for
        if made is None or made[0] is not self.rows or made[1] != self.sort:
            object.__setattr__(self, "order", _order(self.rows, self.sort))
            object.__setattr__(self, "sorted_for", (self.rows, self.sort))
        object.__setattr__(self, "index", clamp(self.index, 0, max(0, len(self.rows) - 1)))
        object.__setattr__(self, "column", clamp(self.column, 0, max(0, len(self.columns) - 1)))

    def __len__(self) -> int:
        return len(self.rows)

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        if self.editing is not None:
            return ("enter", "save"), ("esc", "cancel")
        return ("↑/↓", "move"), ("enter", "select")

    @property
    def open(self) -> bool:
        """While a cell is edited the table gets every click (a click elsewhere cancels the edit)."""
        return self.editing is not None

    @property
    def row(self) -> int | None:
        """Position in `rows` of the marked row (None when empty)."""
        return self.order[self.index] if self.rows else None

    @property
    def current(self) -> Any:
        return self.rows[self.order[self.index]] if self.rows else None

    def shown(self, position: int) -> Any:
        """The row shown at `position` (after sorting)."""
        return self.rows[self.order[position]]

    def to(self, index: int) -> TableState:
        return self.set(index=index)

    def move(self, delta: int) -> TableState:
        return self.set(index=self.index + delta)

    def with_rows(self, rows: Sequence[Any], columns: Sequence[str] | None = None) -> TableState:
        """New rows (and columns); the sort stays and the mark follows the marked row if it is still there."""
        rows = tuple(rows)
        current = self.current
        new = self.set(rows=rows, columns=self.columns if columns is None else tuple(columns), editing=None,
                       dragging=None, over=None)
        for position, i in enumerate(new.order):
            if rows[i] is current:
                return new.set(index=position)
        return new

    def sort_by(self, column: int) -> TableState:
        """Sort by `column`; the same column again flips the direction. The mark stays on its row."""
        descending = self.sort is not None and self.sort[0] == column and not self.sort[1]
        row = self.row
        new = self.set(sort=(column, descending))
        return new.set(index=new.order.index(row)) if row is not None else new

    def edit(self) -> TableState:
        """Open the editor on the marked cell."""
        row = self.current
        if row is None or not self.columns:
            return self
        text = _text(row[self.column]) if self.column < len(row) else ""
        return self.set(editing=Field(text))

    def save(self) -> tuple[TableState, Events]:
        """Write the edited text in the cell and report ("edit", (row, column, text)); `row` is the position in
        `rows` (the order given, not the order shown)."""
        if self.editing is None or self.row is None:
            return self.set(editing=None), ()
        i, text = self.row, self.editing.value
        cells = list(self.rows[i])
        cells += [""] * (self.column + 1 - len(cells))
        cells[self.column] = text
        rows = self.rows[:i] + (tuple(cells),) + self.rows[i + 1 :]
        return self.set(rows=rows, editing=None), (("edit", (i, self.column, text)),)

    def drop(self, position: int | None) -> TableState:
        """End a drag: the dragged row moves to `position` (None: nowhere, nothing moves)."""
        source, idle = self.dragging, self.set(dragging=None, over=None)
        if source is None or position is None or position == source or not self.draggable:
            return idle
        shown = [self.rows[i] for i in self.order]
        shown.insert(position, shown.pop(source))
        return idle.set(rows=tuple(shown), sort=None, index=position)

    def handles(self, msg: Any) -> bool:
        if self.editing is not None:
            return isinstance(msg, Paste) or getattr(msg, "name", None) is not None
        return getattr(msg, "name", None) in PICK_KEYS or row_step(msg, 0, 0) is not None

    def handle(self, msg: Any) -> TableState | tuple[TableState, Events]:
        if self.editing is not None:
            return self._edit_key(msg)
        if getattr(msg, "name", None) in PICK_KEYS:
            return (self, (("select", self.current),)) if self.rows else self
        step = row_step(msg, self.index, len(self.rows))
        return self if step is None else self.to(step)

    def _edit_key(self, msg: Any) -> TableState | tuple[TableState, Events]:
        name = getattr(msg, "name", None)
        if name == "enter":
            return self.save()
        if name == "esc":
            return self.set(editing=None)
        editing = self.editing
        if editing is None or not editing.handles(msg):
            return self
        return self.set(editing=editing.handle(msg))


class Table(Widget):
    """Table with header, marked row, stripes and sort indicator.

        Table(rows, columns=("name", "age"), on_select=show)       # the App keeps the marked row and the sort
        Table(m.rows, on_select=show, on_sort=sorted_by)            # m.rows: a TableState
        Table(m.rows, editable=True, on_edit=save_cell)             # save_cell(m, (row, column, text))

    enter, space or a click on the marked row calls `on_select(model, row)`; a click on a header sorts by that
    column (again: the other direction) and calls `on_sort(model, (column, descending))`. With `editable=True`,
    ←/→ mark a column and enter (or a click on the marked cell: a double click) opens a field over the cell:
    enter saves and calls `on_edit(model, (row, column, text))` (`row`: the position in the rows given), esc
    cancels. `align` sets each column's alignment: "left", "right" or "center". A `TableState(...,
    draggable=True)` lets the rows be dragged to another place. With no rows, `empty` shows under the header.
    """

    __slots__ = ("align", "columns", "editable", "empty", "gap", "header_style", "rows", "selected", "selected_style",
                 "sorted_by", "zebra")
    own_targets = True

    def __init__(
        self,
        data: TableState | Sequence[Any],
        *,
        columns: Sequence[str] | None = None,
        on_select: Callable | None = None,
        on_sort: Callable | None = None,
        on_edit: Callable | None = None,
        editable: bool = False,
        value: Any = UNSET,
        key: Hashable | None = None,
        style: StyleLike = None,
        header_style: StyleLike = "bold $primary",
        selected_style: StyleLike = SELECTED,
        gap: int = 2,
        zebra: bool = False,
        empty: str | Node = "",
        align: Sequence[str] | None = None,
        **layout,
    ) -> None:
        state = data if isinstance(data, TableState) else TableState(tuple(columns or ()), tuple(data))
        super().__init__(style, state=state, key=key, value=value,
                         on={"select": on_select, "sort": on_sort, "edit": on_edit}, **layout)
        if align is not None and (len(align) != len(state.columns) or any(a not in ALIGNS for a in align)):
            raise ValueError(f"Table: align needs one value per column, among {ALIGNS} (got {align!r})")
        self.align = align
        self.header_style = as_style(header_style)
        self.selected_style = as_style(selected_style)
        self.gap = gap
        self.zebra = zebra
        self.empty = empty
        self.editable = editable
        self._sync()

    @classmethod
    def from_records(cls, records: Sequence[Any], columns: Sequence[str] | None = None, **kwargs) -> Table:
        """Table from dicts or dataclasses. Columns come from the first record (or from `columns`);
        number-only columns are right-aligned, unless `align` says otherwise."""
        names, rows, align = _records(records, columns)
        if rows:
            kwargs.setdefault("align", align)
        return cls(rows, columns=names, **kwargs)

    @classmethod
    def from_csv(cls, source: str | Path, *, delimiter: str = ",", **kwargs) -> Table:
        """Table from a CSV (a `Path` or the text). The first row is the header."""
        text = source.read_text(encoding="utf-8") if isinstance(source, Path) else source
        lines = [line for line in csv.reader(io.StringIO(text), delimiter=delimiter) if line]
        if not lines:
            raise ValueError("Table.from_csv: the CSV is empty")
        return cls(tuple(tuple(line) for line in lines[1:]), columns=lines[0], **kwargs)

    # ------------------------------------------------------------ state and routing

    def _sync(self) -> None:
        state = self.state
        self.columns, self.rows, self.sorted_by = state.columns, state.rows, state.sort
        self.selected = state.index if state.rows else None

    def wired(self) -> bool:
        return self.pinned is None  # always: navigated with the keys even without callbacks

    def adopt(self, state: Any) -> None:
        if not isinstance(state, TableState):
            return
        mine = self.state
        same = state.rows is mine.rows or state.rows == mine.rows
        self.state = state if same and state.columns == mine.columns else state.with_rows(mine.rows, mine.columns)
        self._sync()

    def _place(self, target: Any) -> tuple[Any, ...] | None:
        """("header", column) or (position, column or None) of a click target of this table, or None."""
        if not isinstance(target, tuple) or len(target) < ROW_TARGET or target[0] != self._tag():
            return None
        if target[1] == "header":
            return target[1:]
        if not isinstance(target[1], int):
            return None
        return target[1], target[2] if len(target) == CELL_TARGET else None

    def handles(self, msg: Any) -> bool:
        state = self.state
        if isinstance(msg, Click):
            return state.editing is not None or self._place(msg.target) is not None
        if isinstance(msg, (MouseMove, Release)):
            return state.dragging is not None
        name = getattr(msg, "name", None)
        if state.editing is None and self.editable and (name in SIDE_STEPS or name == EDIT_KEY):
            return True
        if state.editing is None and name in PICK_KEYS and "select" not in self.on:
            return False
        return state.handles(msg)

    def _dragging(self, state: TableState, msg: MouseMove | Release) -> TableState:
        """A row being dragged: the row under the pointer while it moves (never the header), the drop when
        the button goes up; a move with no button ends a drag whose release was lost."""
        if isinstance(msg, MouseMove) and msg.button is None:
            return state.set(dragging=None, over=None)
        place = self._place(msg.target)
        row = place[0] if place is not None and place[0] != "header" else None
        return state.drop(row) if isinstance(msg, Release) else state.set(over=row)

    def react(self, msg: Any) -> tuple[Any, Events]:
        state = self.state
        if isinstance(msg, Click):
            return self._click(state, self._place(msg.target))
        if isinstance(msg, (MouseMove, Release)):
            return self._dragging(state, msg), ()
        name = getattr(msg, "name", None)
        if state.editing is None and self.editable:
            if name in SIDE_STEPS:
                return state.set(column=state.column + SIDE_STEPS[name]), ()
            if name == EDIT_KEY:
                return state.edit(), ()
        return split_events(state.handle(msg))

    def _click(self, state: TableState, place: tuple[Any, ...] | None) -> tuple[TableState, Events]:
        if state.editing is not None:
            if place == (state.index, state.column):
                return state, ()  # a click on the field being edited
            state = state.set(editing=None)  # a click anywhere else cancels the edit
        if place is None:
            return state, ()
        if place[0] == "header":
            new = state.sort_by(place[1])
            return new, (("sort", new.sort),)
        position, column = place
        if self.editable and position == state.index and column in (None, state.column):
            return state.edit(), ()
        events: Events = (("select", state.current),) if position == state.index and not self.editable else ()
        moved = state.set(index=position, column=state.column if column is None else column,
                          dragging=position if state.draggable else None)
        return moved, events

    # ------------------------------------------------------------ drawing

    def _headers(self) -> list[str]:
        out = list(self.columns)
        if self.sorted_by is not None:
            c, desc = self.sorted_by
            out[c] = f"{out[c]} {'▼' if desc else '▲'}"
        return out

    def _widths(self) -> list[int]:
        """Width of each column, measured on a sample of rows and cached while the data does not change."""
        rows, headers = self.rows, tuple(self._headers())
        key = (id(rows), len(rows), headers)
        ends = (rows[0], rows[-1]) if rows else ()
        hit = _WIDTHS.get(key)
        if hit is not None and all(a is b for a, b in zip(hit[0], ends, strict=True)):
            return hit[1]
        columns = zip_longest(*rows[:WIDTH_SAMPLE], fillvalue="")  # a row with fewer cells is accepted
        widths = [max(str_width(name), _column_width(cells)) for name, cells in zip(headers, columns, strict=False)]
        widths += [str_width(name) for name in headers[len(widths):]]  # columns no row reaches
        if len(_WIDTHS) >= WIDTH_CACHE:
            _WIDTHS.clear()
        _WIDTHS[key] = (ends, widths)
        return widths

    def _pad(self) -> int:
        return DRAG_PAD if self.state.draggable else 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        ws = self._widths()
        body = len(self.rows) if self.rows or not self.empty else empty_node(self.empty).measure(max_w)[1]
        return self._pad() + sum(ws) + self.gap * (len(ws) - 1), body + HEADER_ROWS

    def _line(self, buf: Buffer, y: int, rect: Rect, cells: Sequence[Any], widths: list[int], cs) -> None:
        line = Rect(rect.x, y, rect.w, 1)
        x = rect.x
        for i, (cell, w) in enumerate(zip(cells, widths, strict=False)):  # a row with fewer cells is accepted
            text = truncate(_text(cell), w)
            free = w - str_width(text)
            how = self.align[i] if self.align else "left"
            buf.put(x + (free if how == "right" else free // 2 if how == "center" else 0), y, text, cs, line)
            x += w + self.gap

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if rect.h <= HEADER_ROWS:
            return
        widths = self._widths()
        pad = self._pad()
        cells = Rect(rect.x + pad, rect.y, max(0, rect.w - pad), rect.h)
        self._line(buf, rect.y, cells, self._headers(), widths, (self.style | self.header_style).cell)
        tag = self._tag()
        x = cells.x
        for i, w in enumerate(widths):
            buf.regions.append(((tag, "header", i), Rect(x, rect.y, w, 1)))
            x += w + self.gap
        buf.put(rect.x, rect.y + 1, "─" * rect.w, (self.style | Style(fg="$border")).cell, rect)
        if not self.rows and self.empty:
            empty_node(self.empty).render(buf, Rect(rect.x, rect.y + HEADER_ROWS, rect.w, rect.h - HEADER_ROWS))
            return
        self._body(buf, rect, cells, widths, tag)

    def _drops(self) -> tuple[int | None, int | None]:
        state = self.state
        return (state.dragging, state.over) if state.over is not None else (None, None)

    def _row_style(self, idx: int, dragged: int | None, target: int | None, base: CellStyle) -> CellStyle:
        if idx == dragged:
            return (self.style | DRAGGED).cell
        if idx == target:
            return (self.style | DROP).cell
        if idx == self.selected:
            return (self.style | self._marked_style()).cell
        if self.zebra and idx % 2:
            return (self.style | Style(bg="$surface")).cell
        return base

    def _marked_style(self) -> Style:
        if self.focused:
            return self.selected_style
        return Style(bg="$surface", bold=True)

    def _body(self, buf: Buffer, rect: Rect, cells: Rect, widths: list[int], tag: Hashable) -> None:
        body_h = rect.h - HEADER_ROWS
        offset = first_shown(self.selected or 0, body_h)
        state = self.state
        dragged, target = self._drops()
        base = self.style.cell
        for r, idx in enumerate(range(offset, min(len(self.rows), offset + body_h))):
            y = rect.y + HEADER_ROWS + r
            line = Rect(rect.x, y, rect.w, 1)
            cs = self._row_style(idx, dragged, target, base)
            if cs is not base:
                buf.fill(line, " ", cs)
            if idx == target and idx != dragged:
                buf.put(line.x, y, DROP_MARKER, cs, line)
            buf.regions.append(((tag, idx), line))
            self._line(buf, y, cells, state.shown(idx), widths, cs)
            if self.editable and idx == self.selected:
                self._cells(buf, y, cells, widths, tag, idx, state)

    def _cells(self, buf: Buffer, y: int, rect: Rect, widths: list[int], tag: Hashable, idx: int,
               state: TableState) -> None:
        """The marked row of an editable table: each cell a target, the marked one underlined, the editor."""
        x = rect.x
        for c, w in enumerate(widths):
            cell = Rect(x, y, min(w, max(0, rect.x + rect.w - x)), 1)
            buf.regions.append(((tag, idx, c), cell))
            if c == state.column and state.editing is not None:
                room = Rect(x, y, min(w + self.gap, max(0, rect.x + rect.w - x)), 1)  # the gap holds the cursor
                Input(state.editing).pin(True).render(buf, room)
            elif c == state.column and self.focused:
                buf.recolor(cell, _underlined)
            x += w + self.gap


def _column_width(cells: tuple) -> int:
    """Columns of the widest cell, at most MAX_CELL_WIDTH."""
    texts = list(map(_text, cells))
    widths = map(len, texts) if all(map(str.isascii, texts)) else map(_wide_width, texts)
    return min(MAX_CELL_WIDTH, max(widths))


@lru_cache(maxsize=CELL_WIDTH_CACHE)
def _wide_width(text: str) -> int:
    """Kept: text with wide or box-drawing characters (a tree of processes) is slow to measure, and new rows (a
    refresh) mostly repeat the cells of the rows before."""
    return str_width(text)


@lru_cache(maxsize=256)
def _underlined(cs: CellStyle) -> CellStyle:
    return cs[0], cs[1], cs[2] | UNDERLINE, cs[3]
