"""Boxes: one Box and one Panel of each kind, their options switched by a key: the style of the title and the
subtitle of a Box (t), the border of a Panel (b), its highlight pinned on or off (f), a callout (a Panel by kind, k)
and a badge (a Text by variant, v); and a panel as wide as its text beside one that fills the row with a color."""

from __future__ import annotations

from typing import get_args

from .... import Box, Button, Col, Model, Panel, Row, Text, Update
from ....render.options import Border, ToastKind, Variant
from ...page import Page

TITLE_STYLES = ("bold", "bold $primary", "italic $warning")
BORDERS: tuple[Border | bool, ...] = (*get_args(Border), False)
HIGHLIGHTS: tuple[bool | None, ...] = (None, True, False)
LIT = {None: "the focus decides", True: "always lit", False: "never lit"}
FITS = "as wide as its text"
KINDS: tuple[ToastKind, ...] = get_args(ToastKind)
BADGES: tuple[Variant, ...] = get_args(Variant)


class State(Model):
    title_style: str = TITLE_STYLES[0]
    border: Border | bool = "square"  # the default of a Panel
    focused: bool | None = None
    kind: ToastKind = "info"
    badge: Variant = "default"
    presses: int = 0


def pressed(s: State) -> State:
    return s.set(presses=s.presses + 1)


update = Update()


@update.key("t", help="title style")
def next_title_style(s: State) -> State:
    return s.set(title_style=TITLE_STYLES[(TITLE_STYLES.index(s.title_style) + 1) % len(TITLE_STYLES)])


@update.key("b", help="border")
def next_border(s: State) -> State:
    return s.set(border=BORDERS[(BORDERS.index(s.border) + 1) % len(BORDERS)])


@update.key("f", help="highlight")
def next_highlight(s: State) -> State:
    return s.set(focused=HIGHLIGHTS[(HIGHLIGHTS.index(s.focused) + 1) % len(HIGHLIGHTS)])


@update.key("k", help="callout kind")
def next_kind(s: State) -> State:
    return s.set(kind=KINDS[(KINDS.index(s.kind) + 1) % len(KINDS)])


@update.key("v", help="badge variant")
def next_badge(s: State) -> State:
    return s.set(badge=BADGES[(BADGES.index(s.badge) + 1) % len(BADGES)])


def shown(value: object) -> str:
    """An option as the code writes it: a string quoted; True, False and None bare."""
    return f'"{value}"' if isinstance(value, str) else str(value)


def boxes(s: State):
    with Row(gap=1):
        with Box(border=True, border_style="$border", title="title", title_style=s.title_style, subtitle="subtitle",
                 subtitle_style=s.title_style, grow=1):
            yield Text(f"title_style={shown(s.title_style)}", align="center")
            yield Text("t: next", style="$muted", align="center")
        with Panel(title="border", border=s.border, grow=1):
            yield Text(f"border={shown(s.border)}")
            yield Text("b: next", style="$muted")
        with Panel(title=f"focused={s.focused}", subtitle=f"pressed {s.presses}", focused=s.focused, grow=1):
            yield Text(f"{LIT[s.focused]} · f: next", style="$muted")
            yield Row(Button("press", on_click=pressed, key="press"))


def widths():
    # side by side on purpose: what each one shows is its width next to the other
    with Row(gap=1):
        yield Panel(Text(FITS), title="fits")
        yield Panel(Text('grow=1 takes the rest of the row; style="on $surface" fills it'), title="fills",
                    style="on $surface", grow=1)


def callouts(s: State):
    with Row(gap=1):
        yield Panel(Text(f"kind={shown(s.kind)}  (k: next)"), title=s.kind.capitalize(), kind=s.kind, grow=1)
        with Panel(title="badge", grow=1), Row(gap=1):
            yield Text(s.badge, badge=s.badge)
            yield Text(f"Text(label, badge={shown(s.badge)})  (v: next)", style="$muted")


def view(s: State):
    with Col(gap=1):
        yield from boxes(s)
        yield from widths()
        yield from callouts(s)


PAGE = Page("Boxes", "Basics", "title and subtitle styles, borders, highlight, fit and fill, callouts, badges",
            view, '''
Box(child, border=True, title="title", title_style="italic $warning")
Panel(child, title="Files", subtitle="9 of 459", subtitle_style="$primary")
Panel(child, border="double")      Panel(child, border=False)   # rounded, heavy, …
Panel(child, focused=True)         # pinned; left out, the App's focus decides
Row(Panel(a), Panel(b, style="on $surface", grow=1))    # fits its text; fills the row
Panel(child, title="Warning", kind="warning")   # a callout: info, success, error
Text("new", badge="success")     # a chip: default, primary, warning, error
''', State(), update)
