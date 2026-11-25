"""JSON: a tree with colored keys and values that opens and closes; and copy to the clipboard."""

from __future__ import annotations

import json

from .... import Model, Panel, Shimmer, Text, Tree, TreeState, Update, copy, json_tree, toast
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
    with Panel(title="Tree(json_tree(data))", grow=1):
        yield Tree(s.json)
    yield Text(f"path: {node.key if node is not None else '—'}", style="$muted")
    yield Shimmer("c copies the whole JSON to the clipboard")


update = Update()


@update.key("c", help="copy")
def copy_json(s: State):
    return s, [copy(json.dumps(DATA, ensure_ascii=False, indent=2)), toast("JSON copied", "success")]


PAGE = Page("JSON", "Data", "A JSON tree, copy to the clipboard and Shimmer", view, '''
json: TreeState = TreeState(json_tree(data))   # or plain Tree(json_tree(data))
Tree(m.json, on_select=show)         m.json.current.key    # "$.users[0].name"
return m, copy(text)                 # clipboard (OSC 52)
Shimmer("loading…")                  # a light that runs over the text
''', State(), update)
