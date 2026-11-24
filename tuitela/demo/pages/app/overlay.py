"""Loading: `loading=` on a Box or Panel fades its content under a spinner that turns by itself."""

from __future__ import annotations

from .... import Box, Checkbox, Field, Input, Model, Panel, Text, col, row
from ...page import Ctx, Page

ROWS = ("orders: 128", "customers: 42", "revenue: $9,310", "refunds: 3")


class State(Model):
    panel: bool = True
    box: bool = False
    label: Field = Field("fetching…")


def set_panel(s: State, on: bool) -> State:
    return s.set(panel=on)


def set_box(s: State, on: bool) -> State:
    return s.set(box=on)


def overlay(on: bool, label: str) -> bool | str:
    """`loading=True` shows only the spinner; a string shows it with that label."""
    return (label or True) if on else False


def view(s: State, ctx: Ctx):
    stats = [Text(line) for line in ROWS]
    return col(
        row(Checkbox(s.panel, "Panel loading", on_change=set_panel, key="panel"),
            Checkbox(s.box, "Box loading", on_change=set_box, key="box"), gap=3),
        row(Text("label ", style="$muted"), Input(s.label, placeholder="empty: spinner only", grow=1)),
        row(Panel(*stats, title="Panel(..., loading=…)", loading=overlay(s.panel, s.label.value), grow=1),
            Box(*stats, border=True, padding=(0, 1), loading=overlay(s.box, s.label.value), grow=1), gap=2),
        gap=1,
    )


PAGE = Page("Loading", "App", "loading= on a Box or Panel: faded content under a spinner", view, '''
Panel(rows, title="Orders", loading=m.busy)            # True: spinner only
Panel(rows, title="Orders", loading="fetching…")       # with a label
Box(rows, border=True, loading=True)                   # any Box
''', State())
