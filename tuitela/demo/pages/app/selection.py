"""Text selection: drag inside a panel to select its text; it is copied when you release (App(select=True))."""

from __future__ import annotations

from .... import Code, Col, Key, Model, Panel, Row, Scroll, Text, Update, Viewport, clamp, each
from ...page import Page

SNIPPET = '''def fib(n: int) -> int:
    """The n-th Fibonacci number."""
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a
'''
NOTES = ("Drag inside a panel to select its text; it is copied to the clipboard when you release. "
         "A selection never leaves the panel where it started. Esc or any click clears it. "
         "Wide characters stay whole: 日本語のテキスト.")
LOG_LINES = 40
MAX_SCROLL = LOG_LINES


class State(Model):
    scroll: int = 0


def log_line(i: int) -> Text:
    return Text(f"{i:02d}:00  request {i} served in {i * 7 % 90 + 3} ms", wrap=False)


def view(s: State):
    log = Col(*each(range(LOG_LINES), log_line))  # each line is built once, not on every frame
    with Col(gap=1, grow=1):  # the rows the page gets: the log scrolls inside its panel
        yield Text("drag to select inside a panel; it is copied when you release", style="$muted")
        with Row(gap=1):
            with Panel(title="notes", selectable=True, grow=1):
                yield Text(NOTES)
            with Panel(title="code", selectable=True, grow=1):
                yield Code(SNIPPET.strip("\n"), "python")
        with Panel(title="log (scrolls: ↑/↓ or the wheel)", grow=1):
            yield Viewport(log, s.scroll, selectable=True)


update = Update()


@update.key("up", "k", "down", "j", help="scroll")
def scroll(s: State, key: Key) -> State:
    step = -1 if key.name in ("up", "k") else 1
    return s.set(scroll=clamp(s.scroll + step, 0, MAX_SCROLL))


@update.on(Scroll)
def wheel(s: State, msg: Scroll) -> State:
    return s.set(scroll=clamp(s.scroll + msg.delta * 3, 0, MAX_SCROLL))


PAGE = Page("Selection", "App", "drag to select text inside a panel; copied on release", view, '''
App(model, update, view, select=True)               # turns mouse selection on
Panel(text, title="notes", selectable=True)      # the selection stays in this panel
Viewport(lines, m.scroll, selectable=True)          # selectable text that scrolls
area_text(app._last, rect)                          # plain text of a whole area
''', State(), update)
