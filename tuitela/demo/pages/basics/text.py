"""Text: styled spans, markup, theme colors, wrapping and alignment."""

from __future__ import annotations

from .... import Box, Col, Row, Text, markup
from ....render.style import TOKENS
from ...page import Page

SAMPLE = "Long text wraps at word boundaries and respects the available width, even with wide characters like 日本語."
DARK_TOKENS = ("bg", "surface", "border", "muted")


def view(_state):
    swatches = [Text(f" {t} ", style=f"{'$fg' if t in DARK_TOKENS else '$bg'} on ${t}", wrap=False) for t in TOKENS]
    with Col(gap=1):
        yield Text(("bold", "bold"), "  ", ("italic", "italic"), "  ", ("underline", "underline"), "  ",
                   ("strike", "strike"), "  ", ("dim", "dim"), "  ", ("reverse", "reverse"))
        yield markup("[bold $primary]markup[/] with [$success]theme[/] [italic $secondary]colors[/] and [b u]tags[/]")
        yield Row(*swatches[:5], gap=1)
        yield Row(*swatches[5:], gap=1)
        with Row(gap=1):
            with Box(border=True, border_style="$border", padding=(0, 1), title="wrap, then wrap=False", grow=1):
                yield Text(SAMPLE)
                yield Text(SAMPLE, wrap=False, style="$muted")
            with Box(border=True, border_style="$border", padding=(0, 1), title="align", grow=1):
                yield Text("left")
                yield Text("center", align="center")
                yield Text("right", align="right")


PAGE = Page("Text", "Basics", "styled spans, markup and theme colors", view, '''
Text(("bold", "bold"), " normal ", ("struck", "strike $muted"))
markup("[bold $primary]markup[/] with [$success]colors[/]")
Style(fg="$error", italic=True) | "underline"      # combines styles
Text(long, wrap=False)     Text("total", align="right")     # one line, cut; align
''')
