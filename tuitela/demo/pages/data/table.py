"""Table: a TableState with stripes, the marked row, sorting by column, cell editing and search."""

from __future__ import annotations

from .... import Model, Panel, Table, TableState, Text, Update, col, set_at
from ...page import Ctx, Page, Searched

COLUMNS = ("language", "year", "paradigm", "typing")
LANGS = (
    ("Python", "1991", "multi", "dynamic"), ("Rust", "2015", "multi", "static"),
    ("Go", "2009", "imperative", "static"), ("Haskell", "1990", "functional", "static"),
    ("Elixir", "2012", "functional", "dynamic"), ("TypeScript", "2012", "multi", "static"),
    ("Lua", "1993", "multi", "dynamic"), ("Zig", "2016", "imperative", "static"),
    ("OCaml", "1996", "functional", "static"), ("Ruby", "1995", "object-oriented", "dynamic"),
)


ALIGN = ("left", "right", "left", "left")


class State(Model):
    langs: tuple[tuple[str, ...], ...] = LANGS  # every row; the table shows the ones the search finds
    shown: tuple[int, ...] = tuple(range(len(LANGS)))  # position in `langs` of each row of the table
    table: TableState = TableState(COLUMNS, LANGS, sort=(0, False))
    note: str = "space selects · ←/→ pick a column, enter edits the cell · a click on a header sorts"


def selected(s: State, row: tuple[str, ...]) -> State:
    return s.set(note=f"on_select: {row[0]} ({row[1]})")


def sorted_by(s: State, sort: tuple[int, bool]) -> State:
    column, descending = sort
    return s.set(note=f"on_sort: {COLUMNS[column]} {'descending' if descending else 'ascending'}")


def edited(s: State, cell: tuple[int, int, str]) -> State:
    """The table already holds the new text; the full list (the search may hide rows) follows it."""
    row, column, text = cell
    langs = set_at(s.langs, s.shown[row], s.table.rows[row])
    return s.set(langs=langs, note=f"on_edit: {COLUMNS[column]} of row {row} = {text!r}")


def view(s: State, ctx: Ctx):
    return col(
        Panel(Table(s.table, editable=True, zebra=True, align=ALIGN, on_select=selected, on_sort=sorted_by,
                    on_edit=edited), title=f"{len(s.table)} of {len(s.langs)} languages", grow=1),
        Text(s.note, style="$muted"),
        gap=1,
        grow=1,
    )


update = Update()


@update.on(Searched)
def searched(s: State, msg: Searched) -> State:
    shown = tuple(i for i, r in enumerate(s.langs) if msg.matches(*r))
    return s.set(shown=shown, table=s.table.with_rows(tuple(s.langs[i] for i in shown)))


@update.key("s", help="sort by next column")
def sort_next(s: State) -> State:
    column = 0 if s.table.sort is None else (s.table.sort[0] + 1) % len(COLUMNS)
    return s.set(table=s.table.sort_by(column))


PAGE = Page("Table", "Data", "TableState: stripes, sorting, selection, cell editing and search", view, '''
rows: TableState = TableState(("name", "year"), ROWS)      # in the model
Table(m.rows, editable=True, zebra=True, on_select=show, on_sort=sorted_by,
      on_edit=save_cell)        # save_cell(m, (row, column, text))
m.rows.current    m.rows.sort_by(1)    m.rows.with_rows(new_rows)
''', State(), update, searchable=True)
