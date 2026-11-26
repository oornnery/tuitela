"""Alignment: where a Row or a Col puts its children. `align` on the cross axis, `justify` on the main one (the room
the children leave free), and `min_height` and `max_height` as limits of a height, as `min_width` and `max_width`
are of a width."""

from __future__ import annotations

from .... import Col, Panel, Row, Stack, Text
from ....render.options import Cross, Justify
from ...page import Page

CROSS: tuple[Cross, ...] = ("stretch", "start", "center", "end")  # where a Col puts children narrower than itself
# where a Row puts the room left over
JUSTIFIED: tuple[Justify, ...] = ("start", "center", "end", "between", "around", "evenly")
LABEL_WIDTH = 9
COLUMN_ROWS = 6  # the height of the columns that show `justify` up and down
TALL_ROWS = 8  # what the growing panel would take without its max_height


def chips(*labels: str):
    return [Text(f" {label} ", style="$bg on $primary") for label in labels]


def aligned():
    with Row(gap=1):
        for side in CROSS:
            with Panel(title=f"align: {side}", grow=1), Col(align=side):
                yield Text(" a ", style="$bg on $primary")
                yield Text(" a longer one ", style="$bg on $secondary")


def justified_rows():
    with Panel(title="Row(justify=)"):
        for mode in JUSTIFIED:
            yield Row(Text(mode, style="$muted", width=LABEL_WIDTH), Row(*chips("a", "b", "c"), gap=1, justify=mode,
                                                                          grow=1))


def heights():
    with Row(gap=1, height=TALL_ROWS):
        for mode in ("between", "center", "end"):
            with Panel(title=f"Col: {mode}", grow=1, max_height=COLUMN_ROWS):
                yield Col(*chips("a", "b"), justify=mode, grow=1)
        with Panel(title="grow=1", subtitle="max_height=6", grow=1, max_height=COLUMN_ROWS):
            yield Text("would take 8 rows", style="$muted")
        with Panel(title="Stack", grow=1, max_height=COLUMN_ROWS):
            yield Stack(Text("Row and Col:"), Text("each a Stack"), gap=0, align="center")
            yield Text("min_height=3", style="$muted", min_height=3)


def view(_state):
    with Col(gap=1):
        yield from aligned()
        yield from justified_rows()
        yield from heights()


PAGE = Page("Alignment", "Basics", "align on the cross axis, justify on the main one, min_height and max_height",
            view, '''
Col(a, b, align="center")          # "stretch" (the default), "start", "center", "end"
Row(a, b, c, justify="between")    # "start", "center", "end", "between", "around",
Col(a, b, justify="end")           # "evenly": where the room the children leave goes
Panel(rows, grow=1, max_height=6)  # min_height and max_height, as for the width
Stack(a, b, align="center")        # what Row and Col are: alone, a column
''')
