"""Boxes: the title and the subtitle of a Box in their own style, the borders of a Panel, its highlight pinned on or
off, a panel as wide as its text beside one that fills the row with a color, the cross alignment of a Col and a
plain Stack."""

from __future__ import annotations

from .... import Box, Button, Col, Field, Input, Model, Panel, Row, Stack, Text
from ...page import Page

TITLE_STYLES = ("bold", "bold $primary", "italic $warning")
BORDER_NAMES = ("rounded", "double", "heavy", "ascii")
CROSS = ("stretch", "start", "center", "end")  # where a Col puts children narrower than itself
FITS = "as wide as its text"


class State(Model):
    note: Field = Field()
    presses: int = 0


def pressed(s: State) -> State:
    return s.set(presses=s.presses + 1)


def titles():
    with Row(gap=1):
        for style in TITLE_STYLES:
            yield Box(Text(f'"{style}"', align="center"), border=True, border_style="$border", title="title",
                      title_style=style, subtitle="subtitle", subtitle_style=style, grow=1)


def borders():
    with Row(gap=1):
        for name in BORDER_NAMES:
            yield Panel(Text(f'"{name}"'), title="border", border=name, grow=1)
        yield Panel(Text("border=False"), border=False, grow=1)


def highlight(s: State):
    with Row(gap=1):
        with Panel(title="focused=None", subtitle="the focus decides", grow=1):
            yield Input(s.note, placeholder="tab moves the focus")
        yield Panel(Text("always lit"), title="focused=True", focused=True, grow=1)
        with Panel(title="focused=False", subtitle=f"pressed {s.presses}", focused=False, grow=1), Row():
            yield Button("never lit", on_click=pressed, key="press")


def widths():
    with Row(gap=1):
        yield Panel(Text(FITS), title="fits")
        yield Panel(Text('grow=1 takes the rest of the row; style="on $surface" fills it'), title="fills",
                    style="on $surface", grow=1)


def aligned():
    with Row(gap=1):
        for side in CROSS:
            with Panel(title=f"Col: {side}", grow=1), Col(align=side):
                yield Text(" a ", style="$bg on $primary")
                yield Text(" a longer one ", style="$bg on $secondary")
        with Panel(title="Stack", grow=1):
            yield Stack(Text("Row and Col:"), Text("each a Stack"), gap=0, align="center")


def view(s: State):
    with Col(gap=1):
        yield from titles()
        yield from borders()
        yield from highlight(s)
        yield from widths()
        yield from aligned()


PAGE = Page("Boxes", "Basics", "title and subtitle styles, borders, the pinned highlight, fit and fill, Col align",
            view, '''
Box(child, border=True, title="title", title_style="italic $warning")
Panel(child, title="Files", subtitle="9 of 459", subtitle_style="$primary")
Panel(child, border="double")      Panel(child, border=False)   # rounded, heavy, asci
Panel(child, focused=True)         # pinned; left out, the App's focus decides
Row(Panel(a), Panel(b, style="on $surface", grow=1))    # fits its text; fills the row
Col(a, b, align="center")          # "stretch" (the default), "start", "center", "end"
Stack(a, b, gap=0, align="center")                 # what Row and Col are: a column
''', State())
