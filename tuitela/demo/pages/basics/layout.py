"""Layout: Row/Col with grow, percentage and alignment; Grid with sizes and spans; Fit; borders; Panel."""

from __future__ import annotations

from .... import Box, Col, Fit, Grid, Panel, Row, Rule, Span, Text
from ....render.style import BORDERS
from ...page import Page

WIDE = 100  # columns from which Fit shows the wide layout


def tag(label: str, color: str, **layout) -> Box:
    return Box(Text(label, align="center"), border=True, border_style=color, **layout)


def view(_state):
    dot = Text("·", style="$muted")
    with Col(gap=1):
        with Row(gap=1):
            yield tag("grow=1", "$primary", grow=1)
            yield tag("grow=2", "$secondary", grow=2)
            yield tag('width="20%"', "$success", width="20%")
        with Row(gap=1):
            yield Text("align:", style="$muted", width=8)
            for side in ("start", "center", "end"):
                yield Row(tag(side, "$border"), dot, align=side, height=3, grow=1)
        yield Fit({0: tag("Fit: a narrow layout", "$warning"),
                   WIDE: tag("Fit: the wide layout (100+ columns)", "$success")})
        yield Rule("Grid: column sizes and spans")
        with Grid(columns="1fr 1fr 16", gap=1):
            yield Span(Panel("Panel with a title, over two columns", title="Span(cols=2)"), cols=2)
            for name in BORDERS:
                yield Box(Text(name, align="center"), border=name, border_style="$border")


PAGE = Page("Layout", "Basics", "Row/Col, grow, %, align, Grid, Fit, Box and Panel", view, '''
Row(Box("a", grow=1), Box("b", grow=2), Box("c", width="20%"), gap=1)
Row(a, b, align="center")   Col(a, b, gap=1)   Fit({0: narrow, 100: wide})  # by width
Grid(Span(a, cols=2), b, c, columns="1fr 1fr 16")    Grid(*cards, min_cell=24)
''')
