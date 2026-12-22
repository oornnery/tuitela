"""Table: a TableState with stripes, the marked row, sorting by column, cell editing and search; the cursor marks a
row, a cell or a column, the grid draws lines or boxes, the first column stays while the others scroll sideways
and a footer sums the rows."""

from __future__ import annotations

from .... import Col, Model, Panel, Table, TableState, Text, Update, set_at
from ....render.options import TableCursor, TableGrid
from ...page import Page, Searched

COLUMNS = ("language", "year", "paradigm", "typing")
LANGS = (
    ("Python", "1991", "multi", "dynamic"), ("Rust", "2015", "multi", "static"),
    ("Go", "2009", "imperative", "static"), ("Haskell", "1990", "functional", "static"),
    ("Elixir", "2012", "functional", "dynamic"), ("TypeScript", "2012", "multi", "static"),
    ("Lua", "1993", "multi", "dynamic"), ("Zig", "2016", "imperative", "static"),
    ("OCaml", "1996", "functional", "static"), ("Ruby", "1995", "object-oriented", "dynamic"),
)


ALIGN = ("left", "right", "left", "left")
CURSORS: tuple[TableCursor, ...] = ("row", "cell", "column")
GRIDS: tuple[TableGrid, ...] = ("header", "lines", "full", "rounded", "none")


class State(Model):
    langs: tuple[tuple[str, ...], ...] = LANGS  # every row; the table shows the ones the search finds
    shown: tuple[int, ...] = tuple(range(len(LANGS)))  # position in `langs` of each row of the table
    table: TableState = TableState(COLUMNS, LANGS, sort=(0, False))
    cursor: TableCursor = "row"
    grid: TableGrid = "header"
    note: str = "space selects · ←/→ pick a column, enter edits the cell · c: cursor · g: grid"

    @property
    def footer(self) -> tuple[str, ...]:
        static = sum(row[3] == "static" for row in self.table.rows)
        return f"{len(self.table)} shown", "", "", f"{static} static"


def selected(s: State, picked) -> State:
    """`picked`: the row, `(row, column)` with the cell cursor, the column index with the column cursor."""
    if s.cursor == "column":
        return s.set(note=f"on_pick: the {COLUMNS[picked]} column")
    if s.cursor == "cell":
        row, column = picked
        return s.set(note=f"on_pick: {row[column]} ({COLUMNS[column]} of {row[0]})")
    return s.set(note=f"on_pick: {picked[0]} ({picked[1]})")


def sorted_by(s: State, sort: tuple[int, bool]) -> State:
    column, descending = sort
    return s.set(note=f"on_sort: {COLUMNS[column]} {'descending' if descending else 'ascending'}")


def edited(s: State, cell: tuple[int, int, str]) -> State:
    """The table already holds the new text; the full list (the search may hide rows) follows it."""
    row, column, text = cell
    langs = set_at(s.langs, s.shown[row], s.table.rows[row])
    return s.set(langs=langs, note=f"on_edit: {COLUMNS[column]} of row {row} = {text!r}")


def view(s: State):
    with Col(gap=1, grow=1):
        with Panel(title=f"{len(s.table)} of {len(s.langs)} languages · {s.cursor} · {s.grid}", grow=1):
            yield Table(s.table, editable=s.cursor != "column", zebra=True, align=ALIGN, cursor=s.cursor,
                        grid=s.grid, fixed_columns=1, footer=s.footer, on_pick=selected, on_sort=sorted_by,
                        on_edit=edited)
        yield Text(s.note, style="$muted")


update = Update()


@update.on(Searched)
def searched(s: State, msg: Searched) -> State:
    shown = tuple(i for i, r in enumerate(s.langs) if msg.matches(*r))
    return s.set(shown=shown, table=s.table.with_rows(tuple(s.langs[i] for i in shown)))


@update.key("s", help="sort by next column")
def sort_next(s: State) -> State:
    column = 0 if s.table.sort is None else (s.table.sort[0] + 1) % len(COLUMNS)
    return s.set(table=s.table.sort_by(column))


@update.key("c", help="next cursor: row, cell, column")
def next_cursor(s: State) -> State:
    return s.set(cursor=CURSORS[(CURSORS.index(s.cursor) + 1) % len(CURSORS)])


@update.key("g", help="next grid")
def next_grid(s: State) -> State:
    return s.set(grid=GRIDS[(GRIDS.index(s.grid) + 1) % len(GRIDS)])


PAGE = Page("Table", "Data", "TableState: stripes, sorting, selection, cell editing and search", view, '''
rows: TableState = TableState(("name", "year"), ROWS)      # in the model
Table(m.rows, editable=True, zebra=True, on_pick=show, on_sort=sorted_by,
      on_edit=save_cell)        # save_cell(m, (row, column, text))
Table(m.rows, cursor="cell", grid="full", fixed_columns=1, footer=TOTALS,
      widths=(12, None), min_col=6)   # show(m, (row, column)); "column": the index
row = ("api", Text("up", badge="success"), Sparkline(LOAD))   # node cells
m.rows.current    m.rows.sort_by(1)    m.rows.with_rows(new_rows)
''', State(), update, searchable=True)
