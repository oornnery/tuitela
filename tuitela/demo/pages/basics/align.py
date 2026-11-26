"""Alignment: where a Row or a Col puts its children, switched by key. `align` on the cross axis (a), `justify` on
the main one (j: the room the children leave free), and `min_height` and `max_height` as limits of a height, as
`min_width` and `max_width` are of a width."""

from __future__ import annotations

from typing import get_args

from .... import Col, Model, Panel, Row, Stack, Text, Update
from ....render.options import Cross, Justify
from ...page import Page

CROSS: tuple[Cross, ...] = get_args(Cross)  # where a Col puts children narrower than itself
JUSTIFIED: tuple[Justify, ...] = get_args(Justify)  # where a Row or a Col puts the room left over
COLUMN_ROWS = 6  # the height of the columns that show `justify` up and down
TALL_ROWS = 8  # what the growing panel would take without its max_height


class State(Model):
    align: Cross = "stretch"
    justify: Justify = "between"


update = Update()


@update.key("a", help="align")
def next_align(s: State) -> State:
    return s.set(align=CROSS[(CROSS.index(s.align) + 1) % len(CROSS)])


@update.key("j", help="justify")
def next_justify(s: State) -> State:
    return s.set(justify=JUSTIFIED[(JUSTIFIED.index(s.justify) + 1) % len(JUSTIFIED)])


def chips(*labels: str):
    return [Text(f" {label} ", style="$bg on $primary") for label in labels]


def aligned(s: State):
    with Row(gap=1):
        with Panel(title=f'Col(align="{s.align}")  (a: next)', grow=1), Col(align=s.align):
            yield Text(" a ", style="$bg on $primary")
            yield Text(" a longer one ", style="$bg on $secondary")
        with Panel(title=f'Row(justify="{s.justify}")  (j: next)', grow=1):
            yield Row(*chips("a", "b", "c"), gap=1, justify=s.justify)


def heights(s: State):
    with Row(gap=1, height=TALL_ROWS):
        with Panel(title=f'Col(justify="{s.justify}")', grow=1, max_height=COLUMN_ROWS):
            yield Col(*chips("a", "b"), justify=s.justify, grow=1)
        with Panel(title="grow=1", subtitle="max_height=6", grow=1, max_height=COLUMN_ROWS):
            yield Text("would take 8 rows", style="$muted")
        with Panel(title="Stack", grow=1, max_height=COLUMN_ROWS):
            yield Stack(Text("Row and Col:"), Text("each a Stack"), gap=0, align="center")
            yield Text("min_height=3", style="$muted", min_height=3)


def view(s: State):
    with Col(gap=1):
        yield from aligned(s)
        yield from heights(s)


PAGE = Page("Alignment", "Basics", "align on the cross axis, justify on the main one, min_height and max_height",
            view, '''
Col(a, b, align="center")          # "stretch" (the default), "start", "center", "end"
Row(a, b, c, justify="between")    # "start", "center", "end", "between", "around",
Col(a, b, justify="end")           # "evenly": where the room the children leave goes
Panel(rows, grow=1, max_height=6)  # min_height and max_height, as for the width
Stack(a, b, align="center")        # what Row and Col are: alone, a column
''', State(), update)
