"""Table and TableState: rows under a header, with a marked row, sorting, stripes, drag and cell editing.

    Table(rows, columns=("name", "age"), on_pick=show)          # plain rows: the App keeps the mark and the sort
    rows: TableState = TableState(("name", "age"), ROWS)          # in the model, when the app needs the mark
    Table(m.rows, on_pick=show, on_sort=sorted_by)              # ↑/↓, pgup/pgdn, home/end, wheel, header click
    Table(m.rows, editable=True, on_edit=save_cell)               # enter or a click on the marked cell edits it
    Table.from_records([{"name": "ana", "age": 31}])              # dicts or dataclasses; numbers on the right
    Table.from_csv(Path("data.csv"), zebra=True)                  # or the CSV text
    Table(m.rows, cursor="cell", on_pick=show)                    # show(m, (row, column)); "column": the index
    Table(m.rows, grid="full", fixed_columns=1, footer=TOTALS)    # boxed cells, a column that stays, a last row
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import asdict, field, is_dataclass
from functools import lru_cache
from itertools import chain, zip_longest
from pathlib import Path
from typing import Any, NamedTuple, get_args

from ...core.drag import DRAGGED, DROP, DROP_MARKER
from ...core.keys import PICK_KEYS, SIDE_STEPS, Click, MouseMove, Paste, Release, row_step, side_name
from ...core.state import Field, Model, clamp
from ...render.buffer import Buffer, CellStyle
from ...render.look import defaults
from ...render.node import UNSET, Node, Rect, Text, Widget, split_events
from ...render.options import Border, TableCursor, TableGrid
from ...render.style import BORDERS, UNDERLINE, Style, StyleLike, as_style, default_border
from ...render.text import str_width, truncate
from ..common import SELECTED, empty_node
from ..input.field import Input
from .cells import (
    BOTTOM,
    EDGE_LEAD,
    EDGE_SEP,
    EDGE_TRAIL,
    GRIDS,
    LINES,
    MIDDLE,
    RULE,
    TOP,
    leftmost,
    place_columns,
    row_window,
    rule,
)

WIDTH_SAMPLE = 500  # rows measured to decide the column widths
MAX_CELL_WIDTH = 40
WIDTH_CACHE = 16
CELL_WIDTH_CACHE = 8192  # cell texts whose width is kept
ALIGNS = ("left", "right", "center")
DRAG_PAD = 2  # columns before a draggable Table's cells: the drop marker and a space
EDIT_KEY = "enter"
CURSORS = get_args(TableCursor)
CURSOR_HINTS = {"cell": (("↑/↓/←/→", "move"), ("enter", "select")), "column": (("←/→", "move"), ("enter", "select"))}
BORDER_STYLE = Style(fg="$border")
BAR = 5  # the vertical line in a border's characters
ROW_TARGET, CELL_TARGET = 2, 3  # click targets: (tag, position) for a row, (tag, position, column) for a cell
# (rows id, count, headers) -> ((first, last row), widths).
# shortcut: replacing a middle row of a list without changing its size does not remeasure;
# pass a new list (or tuple) when the data changes.
_WIDTHS: dict = {}

Events = tuple[tuple[str, Any], ...]


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _text(cell: Any) -> str:
    """A cell as text: a `Text` node is its plain text, any other node is empty (it sorts and edits as nothing)."""
    if cell.__class__ is str:
        return cell
    if isinstance(cell, Text):
        return cell.plain
    return "" if cell is None or isinstance(cell, Node) else str(cell)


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
    rows = tuple(tuple(v if isinstance(v, Node) else _text(v) for v in (r.get(c) for c in names)) for r in dicts)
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
            return (self, (("pick", self.current),)) if self.rows else self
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


class Placed(NamedTuple):
    """Where one frame draws the columns of a Table."""

    slots: tuple[tuple[int, int, int], ...]  # (column, x, width) of each column shown
    stops: tuple[int, ...]  # x of each line between columns of a full grid (the edges first and last), else ()
    x: int  # where the table starts, after the drag pad
    border: Border  # the characters of a full grid


class Table(Widget):
    """Table with header, marked row, stripes and sort indicator.

        Table(rows, columns=("name", "age"), on_pick=show)       # the App keeps the marked row and the sort
        Table(m.rows, on_pick=show, on_sort=sorted_by)            # m.rows: a TableState
        Table(m.rows, editable=True, on_edit=save_cell)             # save_cell(m, (row, column, text))
        Table(m.rows, cursor="cell", grid="full", fixed_columns=1, footer=("total", "38"))

    enter, space or a click on the marked row calls `on_pick(model, row)`; a click on a header sorts by that
    column (again: the other direction) and calls `on_sort(model, (column, descending))`. With `editable=True`,
    ←/→ mark a column and enter (or a click on the marked cell: a double click) opens a field over the cell:
    enter saves and calls `on_edit(model, (row, column, text))` (`row`: the position in the rows given), esc
    cancels. `align` sets each column's alignment: "left", "right" or "center". A `TableState(...,
    draggable=True)` lets the rows be dragged to another place. With no rows, `empty` shows under the header.

    `cursor` says what is marked: "row" (one row), "cell" (the four arrows move one cell; `on_pick` gets
    `(row, column)`) or "column" (←/→ move the column, ↑/↓ scroll the rows; `on_pick` gets the column index).
    The column is `TableState.column`. Columns wider than the room scroll sideways: they follow the marked cell or
    column, and in a row table ←/→ scroll them (only when they do not all fit, so the keys reach the app
    otherwise). `fixed_columns` and `fixed_rows` keep the first columns and rows in place while the rest scroll.
    `footer` is a row of cells under the rows, drawn like the header. `widths` gives each column its width, or
    None to measure it; `min_col` is the least width of a measured column, so a value that gains a digit does
    not move its neighbours. `grid`: "header" (a line under the header), "none", "lines" (also between the rows),
    "full" (every cell boxed, with the characters of `look.border`) or "rounded"; left out, the library's
    (`look.grid`, "header" unless set).

    A cell may be a node: `Text("up", badge="success")`, `Progress(0.5)`, `Sparkline(values)`. It is drawn on one
    line, cut to its column and placed by `align`, over the row's style (the marked row's background shows through).
    The column is as wide as its widest node (at most 40, measured with the other cells on the first 500 rows). It
    sorts and edits as text: a `Text` as its plain text (a badge counts its spaces), any other node as an empty
    cell; editing starts from that text and saving puts a plain string in the cell.
    """

    __slots__ = ("_limits", "align", "columns", "cursor", "editable", "empty", "fixed_columns", "fixed_rows",
                 "footer", "gap", "grid", "header_style", "min_col", "rows", "selected", "selected_style", "sizes",
                 "sorted_by", "zebra")
    own_targets = True

    def __init__(
        self,
        data: TableState | Sequence[Any],
        *,
        columns: Sequence[str] | None = None,
        on_pick: Callable | None = None,
        on_sort: Callable | None = None,
        on_edit: Callable | None = None,
        editable: bool = False,
        cursor: TableCursor = "row",
        grid: TableGrid | None = None,
        fixed_columns: int = 0,
        fixed_rows: int = 0,
        footer: Sequence[Any] | None = None,
        widths: Sequence[int | None] | None = None,
        min_col: int = 0,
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
                         on={"pick": on_pick, "sort": on_sort, "edit": on_edit}, **layout)
        _check_columns(len(state.columns), align, widths, footer)
        if min_col < 0:
            raise ValueError(f"Table: min_col must be 0 or more (got {min_col!r})")
        grid = defaults().grid if grid is None else grid
        _check_looks(cursor, grid, editable)
        self.align = align
        self.header_style = as_style(header_style)
        self.selected_style = as_style(selected_style)
        self.gap = gap
        self.zebra = zebra
        self.empty = empty
        self.editable = editable
        self.cursor = cursor
        self.grid = grid
        self.fixed_columns = max(0, fixed_columns)
        self.fixed_rows = max(0, fixed_rows)
        self.footer = None if footer is None else tuple(footer)
        self.min_col = min_col
        self.sizes = None if widths is None else tuple(widths)
        # how far the last frame could scroll (columns, rows): the keys stop there, so none is lost past the end
        self._limits = (0, 0)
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

    @property
    def hints(self) -> tuple[tuple[str, str], ...]:
        if self.state.editing is None and self.cursor in CURSOR_HINTS:
            return CURSOR_HINTS[self.cursor]
        return super().hints

    def _sync(self) -> None:
        state = self.state
        self.columns, self.rows, self.sorted_by = state.columns, state.rows, state.sort
        self.selected = state.index if state.rows and self.cursor == "row" else None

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
        name = side_name(msg)  # the sideways wheel scrolls the columns like ←/→
        if state.editing is None:
            if name in SIDE_STEPS:
                return self._follows() or self._limits[0] > 0
            if self.editable and name == EDIT_KEY:
                return True
            if name in PICK_KEYS and "pick" not in self.on:
                return False
        return state.handles(msg)

    def _follows(self) -> bool:
        """True when ←/→ move a marked column the view follows; False when they only scroll a row table."""
        return self.cursor != "row" or self.editable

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
        if state.editing is None:
            done = self._key(state, side_name(msg), msg)
            if done is not None:
                return done
        return split_events(state.handle(msg))

    def _key(self, state: TableState, name: str | None, msg: Any) -> tuple[TableState, Events] | None:
        """A key the cursor or the editing changes; None: the state takes it as in a row table."""
        if name in SIDE_STEPS:
            column = state.column + SIDE_STEPS[name]
            return state.set(column=column if self._follows() else min(column, self._limits[0])), ()
        if self.editable and name == EDIT_KEY:
            return state.edit(), ()
        if self.cursor == "row":
            return None
        if name in PICK_KEYS:
            return state, ((("pick", self._picked(state)),) if state.rows else ())
        step = row_step(msg, state.index, len(state.rows))
        if self.cursor == "column" and step is not None:  # ↑/↓ scroll the rows, up to where the last one shows
            return state.to(min(step, self._limits[1])), ()
        return None

    def _picked(self, state: TableState) -> Any:
        """What `on_pick` gets: the row, `(row, column)` or the column index."""
        if self.cursor == "cell":
            return state.current, state.column
        return state.column if self.cursor == "column" else state.current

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
        if self.cursor == "column":
            return (state, (("pick", column),)) if column == state.column else (state.set(column=column), ())
        return self._click_row(state, position, column)

    def _click_row(self, state: TableState, position: int, column: int | None) -> tuple[TableState, Events]:
        """A click on a row (or one of its cells): it marks it; on the marked one it picks or edits."""
        hit = position == state.index and column in (None, state.column)
        if self.editable and hit:
            return state.edit(), ()
        events: Events = (("pick", self._picked(state)),) if hit else ()
        moved = state.set(index=position, column=state.column if column is None else column,
                          dragging=position if state.draggable else None)
        return moved, events

    # ------------------------------------------------------------ measuring

    def _headers(self) -> list[str]:
        out = list(self.columns)
        if self.sorted_by is not None:
            c, desc = self.sorted_by
            if c >= len(out):  # a sort kept from a wider table: `_order` ignores it too
                return out
            out[c] =f"{out[c]} {'▼' if desc else '▲'}"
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

    def _sizes(self) -> list[int]:
        """The width of each column: the one given in `widths`, else the measured one (the footer counts)."""
        measured = [max(w, self.min_col) for w in self._widths()]
        if self.footer is not None:
            measured = [max(w or 0, _cell_width(cell)) for w, cell in zip_longest(measured, self.footer)]
        if self.sizes is None:
            return measured
        return [w if w is not None else m for w, m in zip(self.sizes, measured, strict=False)]

    def _spacing(self) -> tuple[int, int, int]:
        """Columns before the first cell, between two cells and after the last one."""
        return (EDGE_LEAD, EDGE_SEP, EDGE_TRAIL) if LINES[self.grid].edges else (0, self.gap, 0)

    def _pad(self) -> int:
        return DRAG_PAD if self.state.draggable else 0

    def _head(self) -> int:
        """Lines over the rows: the top edge, the header, the line under it."""
        lines = LINES[self.grid]
        return lines.edges + 1 + lines.rules

    def _foot(self) -> int:
        """Lines under the rows: the line over the footer, the footer, the bottom edge."""
        lines = LINES[self.grid]
        return (lines.rules + 1 if self.footer is not None else 0) + lines.edges

    def _measure(self, max_w: int) -> tuple[int, int]:
        ws = self._sizes()
        lead, sep, trail = self._spacing()
        w = self._pad() + lead + sum(ws) + sep * max(0, len(ws) - 1) + trail
        if not self.rows and self.empty:
            return w, self._head() + empty_node(self.empty).measure(max_w)[1]
        count = len(self.rows)
        return w, self._head() + count + LINES[self.grid].between * max(0, count - 1) + self._foot()

    # ------------------------------------------------------------ drawing

    def _placed(self, rect: Rect) -> Placed:
        """The columns this frame shows: the fixed ones, then the scrolled ones from where the scroll is."""
        widths = self._sizes()
        lead, sep, trail = self._spacing()
        x = rect.x + self._pad()
        fixed = min(self.fixed_columns, len(widths))
        room = rect.x + rect.w - x - lead - trail - sum(widths[:fixed]) - sep * fixed
        last = len(widths) - 1
        limit = leftmost(widths, fixed, room, sep, last) - fixed if widths else 0
        if not widths:
            first = fixed
        elif self._follows():
            first = leftmost(widths, fixed, room, sep, min(self.state.column, last))
        else:
            first = fixed + min(self.state.column, limit)
        self._limits = (limit, self._limits[1])
        slots = place_columns(widths, fixed, first, x + lead, rect.x + rect.w, sep)
        stops = (slots[0][1] - lead, *(cx + w + 1 for _, cx, w in slots)) if lead and slots else ()
        return Placed(slots, stops, x, "rounded" if self.grid == "rounded" else default_border())

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lines = LINES[self.grid]
        if rect.h <= self._head():
            return
        placed = self._placed(rect)
        y = rect.y
        if lines.edges:
            self._rule(buf, y, rect, placed, TOP)
            y += 1
        self._line(buf, y, rect, placed, self._headers(), (self.style | self.header_style).cell)
        tag = self._tag()
        for c, x, w in placed.slots:
            buf.regions.append(((tag, "header", c), Rect(x, y, w, 1)))
        y += 1
        if lines.rules:
            self._rule(buf, y, rect, placed, MIDDLE)
            y += 1
        if not self.rows and self.empty:
            empty_node(self.empty).render(buf, Rect(rect.x, y, rect.w, rect.y + rect.h - y))
            return
        y = self._body(buf, rect, placed, y, rect.y + rect.h - self._foot())
        self._bottom(buf, rect, placed, y)

    def _rule(self, buf: Buffer, y: int, rect: Rect, placed: Placed, kind: int) -> None:
        """A line across the table: plain, or with the joints of a full grid."""
        cs = (self.style | BORDER_STYLE).cell
        if not placed.stops:
            buf.put(rect.x, y, RULE * rect.w, cs, rect)
            return
        x = placed.x
        buf.put(x, y, rule(kind, [s - x for s in placed.stops], placed.stops[-1] + 1 - x, placed.border), cs, rect)

    def _bottom(self, buf: Buffer, rect: Rect, placed: Placed, y: int) -> None:
        """Under the rows: the footer (with the line over it) and the bottom edge."""
        lines = LINES[self.grid]
        if self.footer is not None:
            if lines.rules:
                self._rule(buf, y, rect, placed, MIDDLE)
                y += 1
            self._line(buf, y, rect, placed, self.footer, (self.style | self.header_style).cell)
            y += 1
        if lines.edges:
            self._rule(buf, y, rect, placed, BOTTOM)

    def _line(self, buf: Buffer, y: int, rect: Rect, placed: Placed, cells: Sequence[Any], cs: CellStyle,
              marked: tuple[int, CellStyle] | None = None) -> None:
        """One line of cells (the header, a row, the footer) with the lines between them of a full grid.
        `marked`: (column, style) of the cell drawn in its own style."""
        line = Rect(rect.x, y, rect.w, 1)
        for column, x, w in placed.slots:
            style = cs
            if marked is not None and column == marked[0]:
                style = marked[1]
                buf.fill(Rect(x, y, min(w, max(0, line.x + line.w - x)), 1), " ", style)
            cell = cells[column] if column < len(cells) else None  # fewer cells are accepted
            if isinstance(cell, Node):
                self._node(buf, cell, x, y, w, column, line)
                continue
            text = truncate(_text(cell), w)
            buf.put(x + self._indent(column, w - str_width(text)), y, text, style, line)
        if placed.stops:
            bar = _bar(cs, (self.style | BORDER_STYLE).cell[0])
            for stop in placed.stops:
                buf.put(stop, y, BORDERS[placed.border][BAR], bar, line)

    def _node(self, buf: Buffer, node: Node, x: int, y: int, w: int, column: int, line: Rect) -> None:
        """A node cell: one line, cut to its column, placed by the column's alignment. It draws over the row's
        style, so the marked row's background stays under it."""
        room = max(0, min(w, line.x + line.w - x))
        used = min(room, node.measure(room)[0]) if room else 0
        if used:
            node.render(buf, Rect(x + self._indent(column, w - used), y, used, 1))

    def _indent(self, column: int, free: int) -> int:
        """Where the text of a cell starts, by the alignment of its column, given the `free` room of the cell."""
        how = self.align[column] if self.align else "left"
        return free if how == "right" else free // 2 if how == "center" else 0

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

    def _body(self, buf: Buffer, rect: Rect, placed: Placed, y: int, end: int) -> int:
        """The rows that fit from line `y` to `end` (the fixed ones first); the line under the last one."""
        between = int(LINES[self.grid].between)
        fit = max(0, (end - y + between) // (1 + between))
        count = len(self.rows)
        pinned, start, limit = row_window(self.state.index, count, self.fixed_rows, fit, self.cursor != "column")
        self._limits = (self._limits[0], limit)
        for n, idx in enumerate(chain(range(pinned), range(start, min(count, start + fit - pinned)))):
            if n and between:
                self._rule(buf, y, rect, placed, MIDDLE)
                y += 1
            self._row(buf, rect, placed, y, idx)
            y += 1
        return y

    def _row(self, buf: Buffer, rect: Rect, placed: Placed, y: int, idx: int) -> None:
        """One row: its style (marked, dragged, striped), its click targets, its cells."""
        dragged, target = self._drops()
        base = self.style.cell
        line = Rect(rect.x, y, rect.w, 1)
        cs = self._row_style(idx, dragged, target, base)
        if cs is not base:  # inside a full grid the stripe stops at its right edge, not at the widget's
            buf.fill(line if not placed.stops else Rect(rect.x, y, placed.stops[-1] + 1 - rect.x, 1), " ", cs)
        if idx == target and idx != dragged:
            buf.put(line.x, y, DROP_MARKER, cs, line)
        tag = self._tag()
        if self.cursor == "row":
            buf.regions.append(((tag, idx), line))
        self._line(buf, y, rect, placed, self.state.shown(idx), cs, self._marked(idx))
        if self.cursor != "row" or (self.editable and idx == self.selected):
            self._cells(buf, y, rect, placed, tag, idx)

    def _marked(self, idx: int) -> tuple[int, CellStyle] | None:
        """(column, style) of the marked cell of row `idx` in a cell or column table."""
        state = self.state
        if self.cursor == "column" or (self.cursor == "cell" and idx == state.index):
            return state.column, (self.style | self._marked_style()).cell
        return None

    def _cells(self, buf: Buffer, y: int, rect: Rect, placed: Placed, tag: Hashable, idx: int) -> None:
        """Each cell of a row a click target; on the marked cell, the editor or (a row table) an underline."""
        state = self.state
        end = rect.x + rect.w
        room = self._spacing()[1] - (EDGE_SEP - 1 if placed.stops else 0)  # after the cell: the editor's cursor
        for c, x, w in placed.slots:
            cell = Rect(x, y, min(w, max(0, end - x)), 1)
            buf.regions.append(((tag, idx, c), cell))
            if idx != state.index or c != state.column:
                continue
            if state.editing is not None:
                Input(state.editing).pin(True).render(buf, Rect(x, y, min(w + room, max(0, end - x)), 1))
            elif self.focused and self.cursor == "row":
                buf.recolor(cell, _underlined)


def _check_columns(count: int, align: Sequence[str] | None, widths: Sequence[int | None] | None,
                   footer: Sequence[Any] | None) -> None:
    """The options given per column have one value per column."""
    if align is not None and (len(align) != count or any(a not in ALIGNS for a in align)):
        raise ValueError(f"Table: align needs one value per column, among {ALIGNS} (got {align!r})")
    if widths is not None and (len(widths) != count or any(w is not None and w < 1 for w in widths)):
        raise ValueError(f"Table: widths needs one value per column, a width of 1 or more or None (got {widths!r})")
    if footer is not None and len(footer) > count:
        raise ValueError(f"Table: the footer has more cells than the {count} columns (got {footer!r})")


def _check_looks(cursor: str, grid: str, editable: bool) -> None:
    if cursor not in CURSORS:
        raise ValueError(f"Table: cursor must be one of {CURSORS} (got {cursor!r})")
    if editable and cursor == "column":
        raise ValueError("Table: editable needs the cursor 'row' or 'cell'")
    if grid not in GRIDS:
        raise ValueError(f"Table: grid must be one of {GRIDS} (got {grid!r})")


@lru_cache(maxsize=256)
def _bar(cs: CellStyle, fg: Any) -> CellStyle:
    """The line between two cells: the border color over the background of its row."""
    return fg, cs[1], 0, None


def _cell_width(cell: Any) -> int:
    """Columns of one cell: a node measures itself (at most MAX_CELL_WIDTH), the rest is text."""
    if isinstance(cell, Node):
        return min(MAX_CELL_WIDTH, cell.measure(MAX_CELL_WIDTH)[0])
    return str_width(_text(cell))


def _column_width(cells: tuple) -> int:
    """Columns of the widest cell, at most MAX_CELL_WIDTH."""
    if any(issubclass(k, Node) for k in set(map(type, cells))):
        return min(MAX_CELL_WIDTH, max(map(_cell_width, cells)))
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
