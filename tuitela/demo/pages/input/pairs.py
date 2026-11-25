"""Key-value: KeyValueEditor for headers, with rows switched on and off and the pairs it gives."""

from __future__ import annotations

from .... import Col, Field, KeyValueEditor, KeyValueRow, KeyValueState, Model, Panel, Row, Text
from ...page import Page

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


def view(s: State):
    pairs = s.headers.pairs()
    with Col(gap=1):
        with Panel(title="KeyValueEditor"):
            yield KeyValueEditor(s.headers, on_change=changed)
        with Row(gap=1):
            with Panel(title=f"pairs() · {s.changes} change(s)", grow=1):
                for k, v in pairs:
                    yield Text((f"{k}: ", "$primary"), v)
                if not pairs:
                    yield Text("nothing", style="$muted")
            with Panel(title="keys", grow=1):
                yield Text("tab/shift+tab walk the cells (and leave at the ends) · ↑/↓ change row · enter adds a "
                           "row · ctrl+d deletes · space on [✓] turns a row off · a click moves to a cell",
                           style="$muted")


PAGE = Page("Key-value", "Input", "KeyValueEditor: editable pairs with rows on and off", view, '''
headers = KeyValueState((KeyValueRow(True, Field("Accept"), Field("*/*")),))
KeyValueEditor(m.headers, on_change=changed)   # changed(m, pairs) on each change
m.headers.pairs()     # (("Accept", "*/*"),): the enabled rows with a key
''', State())
