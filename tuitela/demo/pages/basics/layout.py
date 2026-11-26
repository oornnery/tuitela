"""Layout: Row/Col with grow, percentage and alignment (a switches it); Grid with sizes and spans; Fit; Box and
Panel."""

from __future__ import annotations

from typing import get_args

from .... import Box, Col, Fit, Grid, Model, Panel, Row, Rule, Span, Text, Update
from ....render.options import Cross
from ...page import Page

WIDE = 100  # columns from which Fit shows the wide layout
ALIGNS: tuple[Cross, ...] = get_args(Cross)
GRID_COLUMNS = ("1fr", "1fr", "16")


class State(Model):
    align: Cross = "center"


update = Update()


@update.key("a", help="align")
def next_align(s: State) -> State:
    return s.set(align=ALIGNS[(ALIGNS.index(s.align) + 1) % len(ALIGNS)])


def tag(label: str, color: str, **layout) -> Box:
    return Box(Text(label, align="center"), border=True, border_style=color, **layout)


def view(s: State):
    with Col(gap=1):
        with Row(gap=1):
            yield tag("grow=1", "$primary", grow=1)
            yield tag("grow=2", "$secondary", grow=2)
            yield tag('width="20%"', "$success", width="20%")
        yield Row(tag(f'Row(box, dot, align="{s.align}")  (a: next)', "$border"), Text("·", style="$muted"),
                  align=s.align, height=3)
        yield Fit({0: tag("Fit: a narrow layout", "$warning"),
                   WIDE: tag("Fit: the wide layout (100+ columns)", "$success")})
        yield Rule("Grid: column sizes and spans")
        with Grid(columns=" ".join(GRID_COLUMNS), gap=1):
            yield Span(Panel("Panel with a title, over two columns", title="Span(cols=2)"), cols=2)
            yield tag(GRID_COLUMNS[-1], "$border")
            for size in GRID_COLUMNS:
                yield tag(size, "$border")


PAGE = Page("Layout", "Basics", "Row/Col, grow, %, align, Grid, Fit, Box and Panel", view, '''
Row(Box("a", grow=1), Box("b", grow=2), Box("c", width="20%"), gap=1)
Row(a, b, align="center")   Col(a, b, gap=1)   Fit({0: narrow, 100: wide})  # by width
Grid(Span(a, cols=2), b, c, columns="1fr 1fr 16")    Grid(*cards, min_cell=24)
''', State(), update)
