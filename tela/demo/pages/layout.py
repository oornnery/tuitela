"""Layout: Row/Col com grow, porcentagem e alinhamento; Grid; bordas; Panel."""

from __future__ import annotations

from ... import Box, Grid, Panel, Rule, Text, col, row
from ...render.style import BORDERS
from ..page import Ctx, Page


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
        Rule("Grid com bordas"),
        Grid(*[Box(Text(name, align="center"), border=name, border_style="$border") for name in BORDERS],
             Panel("Panel com título", title="título", focused=True), columns=3, gap=1),
        gap=1,
    )


PAGE = Page("Layout", "Básico", "Row/Col, grow, %, align, Grid, Box e Panel", view, '''
Row(Box("a", grow=1), Box("b", grow=2), Box("c", width="20%"), gap=1)    # ou row(...)
Row(a, b, align="center")                 # posição no outro eixo
Grid(*cards, columns=3)     App(..., border="square")   # borda padrão do app
''')
