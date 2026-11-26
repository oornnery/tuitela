"""JSON: a tree with colored keys and values that opens and closes, the same data drawn by Pretty (a Python value
as its repr, colored and folded to the room it gets); and copy to the clipboard."""

from __future__ import annotations

import json

from .... import Model, Panel, Row, Shimmer, Text, Tree, TreeState, Update, fx, json_tree
from ....widgets.data.pretty import Pretty
from ...page import Page

DATA = {
    "users": [
        {"id": 42, "name": "Ada Lovelace", "email": "ada@example.com", "role": "admin", "active": True},
        {"id": 43, "name": "Grace Hopper", "email": "grace@example.com", "role": "user", "active": False},
    ],
    "page": 1,
    "per_page": 20,
    "next": None,
}


class State(Model):
    json: TreeState = TreeState(json_tree(DATA), expanded=frozenset({"$.users", "$.users[0]"}))


def view(s: State):
    node = s.json.current
    with Row(gap=1, grow=1):
        with Panel(title="Tree(json_tree(data))", grow=1):
            yield Tree(s.json)
        with Panel(title="Pretty(data)", grow=1):
            yield Pretty(DATA)
    yield Text(f"path: {node.key if node is not None else '—'}", style="$muted")
    yield Shimmer("c copies the whole JSON to the clipboard")


update = Update()


@update.key("c", help="copy")
def copy_json(s: State):
    return s, [fx.copy(json.dumps(DATA, ensure_ascii=False, indent=2)), fx.toast("JSON copied", "success")]


PAGE = Page("JSON", "Data", "A JSON tree, Pretty, copy to the clipboard and Shimmer", view, '''
json: TreeState = TreeState(json_tree(data))   # or plain Tree(json_tree(data))
Tree(m.json, on_pick=show)         m.json.current.key    # "$.users[0].name"
return m, fx.copy(text)              # clipboard (OSC 52)
Shimmer("loading…")                  # a light that runs over the text
Pretty(data)                         # repr of a dict, dataclass or Model, colored
''', State(), update)
