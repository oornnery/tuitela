"""Eventos: teclas, cliques e rolagem chegam como mensagens (o shell guarda os últimos)."""

from __future__ import annotations

from ... import Button, Panel, Text, row
from ..page import Ctx, Page


def view(_state, ctx: Ctx):
    last = len(ctx.events) - 1
    lines = [Text(e, style="$fg" if i == last else "$muted") for i, e in enumerate(ctx.events)]
    return row(
        Panel(*lines or [Text("aperte teclas ou clique em algo", style="$muted")], title="últimos eventos", grow=1),
        Panel(Text("Clique nos alvos:", style="$muted"), Text(""), Button("alvo A", id="A"), Text(""),
              Button("alvo B", variant="success", id="B"), title="mouse", width=24),
        gap=1,
        grow=1,
    )


PAGE = Page("Eventos", "App", "teclas, cliques e rolagem chegam como mensagens", view, '''
@update.key("q", help="sai")          @update.on(Click, target="salvar")
@update.on(Scroll)                     @update.on(Key, when=lambda m: m.digitando)
''')
