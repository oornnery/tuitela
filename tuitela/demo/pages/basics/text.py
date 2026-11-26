"""Text: styled spans, markup, theme colors, wrapping (w switches it) and alignment (a)."""

from __future__ import annotations

from typing import get_args

from .... import Box, Col, Model, Row, Text, Update, markup
from ....render.options import Side
from ....render.style import TOKENS
from ...page import Page

SAMPLE = "Long text wraps at word boundaries and respects the available width, even with wide characters like 日本語."
DARK_TOKENS = ("bg", "surface", "border", "muted")
SIDES: tuple[Side, ...] = get_args(Side)


class State(Model):
    wrap: bool = True
    align: Side = "left"


update = Update()


@update.key("w", help="wrap")
def toggle_wrap(s: State) -> State:
    return s.set(wrap=not s.wrap)


@update.key("a", help="align")
def next_align(s: State) -> State:
    return s.set(align=SIDES[(SIDES.index(s.align) + 1) % len(SIDES)])


def view(s: State):
    swatches = [Text(f" {t} ", style=f"{'$fg' if t in DARK_TOKENS else '$bg'} on ${t}", wrap=False) for t in TOKENS]
    with Col(gap=1):
        yield Text(("bold", "bold"), "  ", ("italic", "italic"), "  ", ("underline", "underline"), "  ",
                   ("strike", "strike"), "  ", ("dim", "dim"), "  ", ("reverse", "reverse"))
        yield markup("[bold $primary]markup[/] with [$success]theme[/] [italic $secondary]colors[/] and [b u]tags[/]")
        yield Row(*swatches[:5], gap=1)
        yield Row(*swatches[5:], gap=1)
        with Row(gap=1):
            with Box(border=True, border_style="$border", padding=(0, 1), title=f"wrap={s.wrap}  (w: next)",
                     grow=1):
                yield Text(SAMPLE, wrap=s.wrap)
            with Box(border=True, border_style="$border", padding=(0, 1), title=f'align="{s.align}"  (a: next)',
                     grow=1):
                yield Text(s.align, align=s.align)


PAGE = Page("Text", "Basics", "styled spans, markup and theme colors", view, '''
Text(("bold", "bold"), " normal ", ("struck", "strike $muted"))
markup("[bold $primary]markup[/] with [$success]colors[/]")
Style(fg="$error", italic=True) | "underline"      # combines styles
Text(long, wrap=False)     Text("total", align="right")     # one line, cut; align
''', State(), update)
