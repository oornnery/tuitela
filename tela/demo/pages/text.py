"""Texto: trechos com estilos, markup, cores do tema, quebra e alinhamento."""

from __future__ import annotations

from ... import Box, Text, col, markup, row
from ...render.style import TOKENS
from ..page import Ctx, Page

SAMPLE = "Texto longo quebra por palavras e respeita a largura disponível, inclusive com acentos e 日本語."
DARK_TOKENS = ("bg", "surface", "border", "muted")


def view(_state, ctx: Ctx):
    swatches = [Text(f" {t} ", style=f"{'$fg' if t in DARK_TOKENS else '$bg'} on ${t}", wrap=False) for t in TOKENS]
    return col(
        Text(("negrito", "bold"), "  ", ("itálico", "italic"), "  ", ("sublinhado", "underline"), "  ",
             ("riscado", "strike"), "  ", ("apagado", "dim"), "  ", ("invertido", "reverse")),
        markup("[bold $primary]markup[/] com [$success]cores[/] do [italic $secondary]tema[/] e [b u]tags[/]"),
        row(*swatches[:5], gap=1),
        row(*swatches[5:], gap=1),
        row(
            Box(Text(SAMPLE), border=True, border_style="$border", padding=(0, 1), title="wrap", grow=1),
            Box(Text("esquerda"), Text("centro", align="center"), Text("direita", align="right"),
                border=True, border_style="$border", padding=(0, 1), title="align", grow=1),
            gap=1,
        ),
        gap=1,
    )


PAGE = Page("Texto", "Básico", "trechos com estilos, markup e cores do tema", view, '''
Text(("negrito", "bold"), " normal ", ("riscado", "strike $muted"))
markup("[bold $primary]markup[/] com [$success]cores[/]")
Style(fg="$error", italic=True) | "underline"      # junta estilos
''')
