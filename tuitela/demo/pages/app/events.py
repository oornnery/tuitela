"""Events: keys, clicks and scrolling arrive as messages; the page keeps the latest in its state."""

from __future__ import annotations

from .... import Button, Click, FocusIn, FocusOut, Key, Model, Panel, Row, Scroll, Text, Update
from ...page import Page

MAX_EVENTS = 14
PASSED = ("esc", "left", "h")  # the gallery's keys back to the menu: returning None passes them on


class State(Model):
    events: tuple[str, ...] = ()


def describe(msg) -> str:
    match msg:
        case Key(name=name):
            return f"Key({name!r})"
        case Click(x=x, y=y, target=t):
            return f"Click({x}, {y}, target={t!r})"
        case Scroll(delta=d, target=t):
            return f"Scroll(delta={d}, target={t!r})"
    return f"{type(msg).__name__}()  (the terminal window gained or lost focus)"


update = Update()


@update.on((Key, Click, Scroll, FocusIn, FocusOut))
def record(s: State, msg):
    if isinstance(msg, Key) and msg.name in PASSED:
        return None
    return s.set(events=(*s.events, describe(msg))[-MAX_EVENTS:])


def view(s: State):
    last = len(s.events) - 1
    lines = [Text(e, style="$fg" if i == last else "$muted") for i, e in enumerate(s.events)]
    return Row(
        Panel(*lines or [Text("press keys or click something", style="$muted")], title="latest events", grow=1),
        Panel(Text("Click the targets:", style="$muted"), Text(""), Button("target A", id="A"), Text(""),
              Button("target B", variant="success", id="B"), title="mouse", width=24),
        gap=1,
        grow=1,
    )


PAGE = Page("Events", "App", "keys, clicks and scrolling arrive as messages", view, '''
@update.on((Key, Click, Scroll))       # any of them: record it in the state
def record(s, msg):
    if isinstance(msg, Key) and msg.name == "esc":
        return None        # None: the message moves on (here: back to the menu)
    return s.set(events=(*s.events, describe(msg))[-14:])
''', State(), update)
