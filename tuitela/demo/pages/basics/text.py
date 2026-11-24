"""Text: styled spans, markup, theme colors, wrapping and alignment."""

from __future__ import annotations

from .... import Box, Text, col, markup, row
from ....render.style import TOKENS
from ...page import Ctx, Page

SAMPLE = "Long text wraps at word boundaries and respects the available width, even with wide characters like 日本語."
DARK_TOKENS = ("bg", "surface", "border", "muted")


def view(_state, ctx: Ctx):
    swatches = [Text(f" {t} ", style=f"{'$fg' if t in DARK_TOKENS else '$bg'} on ${t}", wrap=False) for t in TOKENS]
    return col(
        Text(("bold", "bold"), "  ", ("italic", "italic"), "  ", ("underline", "underline"), "  ",
             ("strike", "strike"), "  ", ("dim", "dim"), "  ", ("reverse", "reverse")),
        markup("[bold $primary]markup[/] with [$success]theme[/] [italic $secondary]colors[/] and [b u]tags[/]"),
        row(*swatches[:5], gap=1),
        row(*swatches[5:], gap=1),
        row(
            Box(Text(SAMPLE), border=True, border_style="$border", padding=(0, 1), title="wrap", grow=1),
            Box(Text("left"), Text("center", align="center"), Text("right", align="right"),
                border=True, border_style="$border", padding=(0, 1), title="align", grow=1),
            gap=1,
        ),
        gap=1,
    )


PAGE = Page("Text", "Basics", "styled spans, markup and theme colors", view, '''
Text(("bold", "bold"), " normal ", ("struck", "strike $muted"))
markup("[bold $primary]markup[/] with [$success]colors[/]")
Style(fg="$error", italic=True) | "underline"      # combines styles
''')
