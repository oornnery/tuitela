"""Settings: the `settings` dialog, switches and choices applied live while it is open."""

from __future__ import annotations

from .... import Button, Change, Col, Model, Panel, Row, Setting, Text, Update, fx, markup
from ...page import Page

DENSITIES = ("compact", "normal", "roomy")
SAMPLE = ("The settings dialog calls on_change for every change, with the dialog still open, so the page behind "
          "it shows the result right away.")
PADDING = {"compact": 0, "normal": 1, "roomy": 2}
MAX_INDENT = 8


class State(Model):
    wrap: bool = True
    numbers: bool = False
    density: str = "normal"
    indent: int = 2
    changes: int = 0
    last: str = "none yet"
    closed: int = 0


def changed(s: State, change: Change) -> State:
    return s.set(**{change.key: change.value}, changes=s.changes + 1, last=f"{change.key} = {change.value!r}")


def closed(s: State) -> State:
    return s.set(closed=s.closed + 1)


update = Update()


@update.key("s", "enter", help="settings")
def open_settings(s: State):
    items = [Setting("wrap", "Wrap long lines", s.wrap, help="a switch: space toggles it"),
             Setting("numbers", "Line numbers", s.numbers, help="another switch"),
             Setting("density", "Density", s.density, options=DENSITIES, help="a choice: ←/→ change it"),
             Setting("indent", "Indent", s.indent, minimum=0, maximum=MAX_INDENT, increment=2,
                     help="a number: ←/→ step it, it stops at 0 and 8")]
    return s, fx.settings(items, title="Settings", on_change=changed, on_close=closed)


def sample(s: State):
    lines = SAMPLE.split(". ") if s.numbers else [SAMPLE]
    with Panel(title="preview", padding=(PADDING[s.density], 1)):
        for i, line in enumerate(lines):
            yield Text(" " * s.indent, f"{i + 1:>2} " if s.numbers else "", line, wrap=s.wrap)


def view(s: State):
    with Col(gap=1):
        with Row():
            yield Button("Open settings (s)", variant="primary", on_click=open_settings)
            yield Text(f"  changes: {s.changes} · closed {s.closed} time(s)", style="$muted")
        yield markup(f"[$muted]last change:[/] [bold]{s.last}")
        yield from sample(s)


PAGE = Page("Settings", "App", "the settings dialog: switches and choices applied live", view, '''
items = [Setting("wrap", "Wrap long lines", m.wrap),
         Setting("density", "Density", m.density, options=("compact", "roomy")),
         Setting("indent", "Indent", m.indent, minimum=0, maximum=8, increment=2)]
return m, fx.settings(items, on_change=changed, on_close=closed)
def changed(m, change): return m.set(**{change.key: change.value})
''', State(), update)
