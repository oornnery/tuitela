"""JSON: árvore com chaves e valores coloridos, que abre e fecha; e cópia para a área de transferência."""

from __future__ import annotations

import json

from ... import (
    Click,
    JsonView,
    Key,
    Model,
    Panel,
    Shimmer,
    Text,
    Update,
    clamp,
    col,
    copy,
    flatten_tree,
    json_tree,
    toast,
)
from ..page import Ctx, Page

DATA = {
    "users": [
        {"id": 42, "name": "Ada Lovelace", "email": "ada@example.com", "role": "admin", "active": True},
        {"id": 43, "name": "Grace Hopper", "email": "grace@example.com", "role": "user", "active": False},
    ],
    "page": 1,
    "per_page": 20,
    "next": None,
}
TREE = json_tree(DATA)


class State(Model):
    sel: int = 0
    open: frozenset = frozenset({"$.users", "$.users[0]"})


def rows_of(s: State):
    return flatten_tree(TREE, s.open)


def view(s: State, ctx: Ctx):
    rows = rows_of(s)
    node = rows[min(s.sel, len(rows) - 1)].node
    return col(
        Panel(JsonView(DATA, s.sel, s.open, focused=ctx.focused, id="json"), title="JsonView", focused=ctx.focused,
              grow=1),
        Text(f"caminho: {node.key}", style="$muted"),
        Shimmer("c copia o JSON inteiro para a área de transferência", ctx.frame),
        grow=1,
    )


update = Update()


@update.key("up", "k", "down", "j", help="move")
def move(s: State, key: Key) -> State:
    step = -1 if key.name in ("up", "k") else 1
    return s.set(sel=clamp(s.sel + step, 0, len(rows_of(s)) - 1))


@update.key("enter", " ", "right", "left", help="abre/fecha")
def toggle(s: State) -> State:
    node = rows_of(s)[s.sel].node
    return s.set(open=s.open ^ {node.key}) if node.children else s


@update.key("c", help="copia")
def copy_json(s: State):
    return s, [copy(json.dumps(DATA, ensure_ascii=False, indent=2)), toast("JSON copiado", "success")]


@update.on(Click, target=("json", int))
def click(s: State, msg: Click) -> State:
    clicked = s.set(sel=msg.target[1])
    return toggle(clicked) if msg.target[1] == s.sel else clicked


PAGE = Page("JSON", "Dados", "JsonView, cópia para a área de transferência e Shimmer", view, '''
JsonView(dados, m.sel, m.abertos)             flatten_tree(json_tree(dados), m.abertos)
return m, copy(texto)                         # área de transferência (OSC 52)
Shimmer("carregando…", m.frame)
''', State(), update)
