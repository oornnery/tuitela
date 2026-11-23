"""Tabela: listras, linha selecionada, ordenação por coluna e busca."""

from __future__ import annotations

from ... import Click, Key, Model, Panel, Selection, Table, Update
from ..page import Ctx, Page

COLUMNS = ("linguagem", "ano", "paradigma", "tipagem")
LANGS = (
    ("Python", "1991", "multi", "dinâmica"), ("Rust", "2015", "multi", "estática"),
    ("Go", "2009", "imperativa", "estática"), ("Haskell", "1990", "funcional", "estática"),
    ("Elixir", "2012", "funcional", "dinâmica"), ("TypeScript", "2012", "multi", "estática"),
    ("Lua", "1993", "multi", "dinâmica"), ("Zig", "2016", "imperativa", "estática"),
    ("OCaml", "1996", "funcional", "estática"), ("Ruby", "1995", "orientada a objetos", "dinâmica"),
)


class State(Model):
    row: Selection = Selection(count=len(LANGS))
    sort: tuple[int, bool] = (0, False)  # (coluna, decrescente)


def view(s: State, ctx: Ctx):
    column, desc = s.sort
    rows = sorted((r for r in LANGS if ctx.matches(*r)), key=lambda r: r[column], reverse=desc)
    return Panel(Table(COLUMNS, rows, min(s.row.index, max(0, len(rows) - 1)), zebra=True, sorted_by=s.sort,
                       id="table"), title=f"{len(rows)} de {len(LANGS)} linguagens", grow=1)


update = Update()


@update.key("s", help="ordena por outra coluna")
def sort_next(s: State) -> State:
    return s.set(sort=((s.sort[0] + 1) % len(COLUMNS), False))


@update.key("r", help="inverte")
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


PAGE = Page("Tabela", "Dados", "Table com listras, ordenação e busca", view, '''
Table(colunas, linhas, m.sel.index, zebra=True, sorted_by=(coluna, decrescente))
@update.on(Click, target=("tabela", "header", int))   # clique no cabeçalho
''', State(), update, searchable=True)
