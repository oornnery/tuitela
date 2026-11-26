"""Boxes: the title and the subtitle of a Box in their own style, the borders of a Panel, its highlight pinned on or
off, a panel as wide as its text beside one that fills the row with a color, callouts (a Panel by kind) and
badges (a Text by variant)."""

from __future__ import annotations

from .... import Box, Button, Col, Field, Input, Model, Panel, Row, Text
from ....render.options import Border, ToastKind, Variant
from ...page import Page

TITLE_STYLES = ("bold", "bold $primary", "italic $warning")
BORDER_NAMES: tuple[Border, ...] = ("rounded", "double", "heavy", "ascii")
FITS = "as wide as its text"
KINDS: tuple[ToastKind, ...] = ("info", "success", "warning", "error")
BADGES: tuple[Variant, ...] = ("default", "primary", "success", "warning", "error")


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


def callouts():
    with Row(gap=1):
        for kind in KINDS:
            yield Panel(Text(f'kind="{kind}"'), title=kind.capitalize(), kind=kind, grow=1)
    with Row(gap=1):
        yield Text("Text(label, badge=variant):", style="$muted")
        for variant in BADGES:
            yield Text(variant, badge=variant)


def view(s: State):
    with Col(gap=1):
        yield from titles()
        yield from borders()
        yield from highlight(s)
        yield from widths()
        yield from callouts()


PAGE = Page("Boxes", "Basics", "title and subtitle styles, borders, highlight, fit and fill, callouts, badges",
            view, '''
Box(child, border=True, title="title", title_style="italic $warning")
Panel(child, title="Files", subtitle="9 of 459", subtitle_style="$primary")
Panel(child, border="double")      Panel(child, border=False)   # rounded, heavy, asci
Panel(child, focused=True)         # pinned; left out, the App's focus decides
Row(Panel(a), Panel(b, style="on $surface", grow=1))    # fits its text; fills the row
Panel(child, title="Warning", kind="warning")   # a callout: info, success, error
Text("new", badge="success")     # a chip: default, primary, warning, error
''', State())
