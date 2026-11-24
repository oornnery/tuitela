"""Key-value: KeyValueEditor for headers, with rows switched on and off and the pairs it gives."""

from __future__ import annotations

from .... import Field, KeyValueEditor, KeyValueRow, KeyValueState, Model, Panel, Text, col, row
from ...page import Ctx, Page

HEADERS = KeyValueState((
    KeyValueRow(True, Field("Accept"), Field("application/json")),
    KeyValueRow(False, Field("Authorization"), Field("Bearer token")),
    KeyValueRow(True, Field("User-Agent"), Field("tuitela/1.0")),
))


class State(Model):
    headers: KeyValueState = HEADERS
    changes: int = 0


def changed(s: State, pairs: tuple[tuple[str, str], ...]) -> State:
    return s.set(changes=s.changes + 1)


def view(s: State, ctx: Ctx):
    sent = [Text((f"{k}: ", "$primary"), v) for k, v in s.headers.pairs()] or [Text("nothing", style="$muted")]
    return col(
        Panel(KeyValueEditor(s.headers, on_change=changed), title="KeyValueEditor"),
        row(
            Panel(col(*sent), title=f"pairs() · {s.changes} change(s)", grow=1),
            Panel(Text("tab/shift+tab walk the cells (and leave at the ends) · ↑/↓ change row · enter adds a "
                       "row · ctrl+d deletes · space on [✓] turns a row off · a click moves to a cell",
                       style="$muted"), title="keys", grow=1),
            gap=1,
        ),
        gap=1,
    )


PAGE = Page("Key-value", "Input", "KeyValueEditor: editable pairs with rows on and off", view, '''
headers = KeyValueState((KeyValueRow(True, Field("Accept"), Field("*/*")),))
KeyValueEditor(m.headers, on_change=changed)   # changed(m, pairs) on each change
m.headers.pairs()     # (("Accept", "*/*"),): the enabled rows with a key
''', State())
