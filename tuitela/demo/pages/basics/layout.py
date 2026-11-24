"""Layout: Row/Col with grow, percentage and alignment; Grid; borders; Panel."""

from __future__ import annotations

from .... import Box, Grid, Panel, Rule, Text, col, row
from ....render.style import BORDERS
from ...page import Ctx, Page


def tag(label: str, color: str, **layout) -> Box:
    return Box(Text(label, align="center"), border=True, border_style=color, **layout)


def view(_state, ctx: Ctx):
    dot = Text("·", style="$muted")
    return col(
        row(tag("grow=1", "$primary", grow=1), tag("grow=2", "$secondary", grow=2),
            tag('width="20%"', "$success", width="20%"), gap=1),
        row(Text("align:", style="$muted", width=8),
            row(tag("start", "$border"), dot, align="start", height=3, grow=1),
            row(tag("center", "$border"), dot, align="center", height=3, grow=1),
            row(tag("end", "$border"), dot, align="end", height=3, grow=1), gap=1),
        Rule("Grid with borders"),
        Grid(*[Box(Text(name, align="center"), border=name, border_style="$border") for name in BORDERS],
             Panel("Panel with a title", title="title", focused=True), columns=3, gap=1),
        gap=1,
    )


PAGE = Page("Layout", "Basics", "Row/Col, grow, %, align, Grid, Box and Panel", view, '''
Row(Box("a", grow=1), Box("b", grow=2), Box("c", width="20%"), gap=1)    # or row(...)
Row(a, b, align="center")                 # position on the cross axis
Grid(*cards, columns=3)     App(..., border="square")   # app default border
''')
