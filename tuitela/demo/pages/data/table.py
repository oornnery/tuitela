"""Table: stripes, selected row, sorting by column and search."""

from __future__ import annotations

from .... import Click, Key, Model, Panel, Selection, Table, Update
from ...page import Ctx, Page, Searched

COLUMNS = ("language", "year", "paradigm", "typing")
LANGS = (
    ("Python", "1991", "multi", "dynamic"), ("Rust", "2015", "multi", "static"),
    ("Go", "2009", "imperative", "static"), ("Haskell", "1990", "functional", "static"),
    ("Elixir", "2012", "functional", "dynamic"), ("TypeScript", "2012", "multi", "static"),
    ("Lua", "1993", "multi", "dynamic"), ("Zig", "2016", "imperative", "static"),
    ("OCaml", "1996", "functional", "static"), ("Ruby", "1995", "object-oriented", "dynamic"),
)


class State(Model):
    row: Selection = Selection(count=len(LANGS))
    sort: tuple[int, bool] = (0, False)  # (column, descending)


def view(s: State, ctx: Ctx):
    column, desc = s.sort
    rows = sorted((r for r in LANGS if ctx.matches(*r)), key=lambda r: r[column], reverse=desc)
    return Panel(Table(COLUMNS, rows, min(s.row.index, max(0, len(rows) - 1)), zebra=True, sorted_by=s.sort,
                       id="table"), title=f"{len(rows)} of {len(LANGS)} languages", grow=1)


update = Update()


@update.on(Searched)
def searched(s: State, msg: Searched) -> State:
    return s.set(row=s.row.resize(sum(msg.matches(*r) for r in LANGS)))


@update.key("s", help="sort by next column")
def sort_next(s: State) -> State:
    return s.set(sort=((s.sort[0] + 1) % len(COLUMNS), False))


@update.key("r", help="reverse")
def sort_reverse(s: State) -> State:
    return s.set(sort=(s.sort[0], not s.sort[1]))


@update.on(Key)
def move(s: State, key: Key):
    return s.set(row=s.row.handle(key)) if s.row.handles(key) else None


@update.on(Click, target=("table", "header", int))
def click_header(s: State, msg: Click) -> State:
    column = msg.target[2]
    return s.set(sort=(column, not s.sort[1] if s.sort[0] == column else False))


@update.on(Click, target=("table", int))
def click_row(s: State, msg: Click) -> State:
    return s.set(row=s.row.to(msg.target[1]))


PAGE = Page("Table", "Data", "Table with stripes, sorting and search", view, '''
Table(columns, rows, m.sel.index, zebra=True, sorted_by=(column, descending))
@update.on(Click, target=("table", "header", int))    # click on the header
''', State(), update, searchable=True)
