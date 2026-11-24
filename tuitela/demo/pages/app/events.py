"""Events: keys, clicks and scrolling arrive as messages (the shell keeps the latest)."""

from __future__ import annotations

from .... import Button, Panel, Text, row
from ...page import Ctx, Page


def view(_state, ctx: Ctx):
    last = len(ctx.events) - 1
    lines = [Text(e, style="$fg" if i == last else "$muted") for i, e in enumerate(ctx.events)]
    return row(
        Panel(*lines or [Text("press keys or click something", style="$muted")], title="latest events", grow=1),
        Panel(Text("Click the targets:", style="$muted"), Text(""), Button("target A", id="A"), Text(""),
              Button("target B", variant="success", id="B"), title="mouse", width=24),
        gap=1,
        grow=1,
    )


PAGE = Page("Events", "App", "keys, clicks and scrolling arrive as messages", view, '''
@update.key("q", help="quit")         @update.on(Click, target="save")
@update.on(Scroll)                     @update.on(Key, when=lambda m: m.typing)
''')
