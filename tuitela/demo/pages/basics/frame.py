"""Frame: Header, Footer and Help (the lines around an app), Rule in its variations, Dock (edges around a body),
Spacer and Clock."""

from __future__ import annotations

from .... import Clock, Col, Dock, Footer, Header, Help, Model, Panel, Row, Rule, Spacer, Switch, Text, Update
from ...page import Page

KEYS = (("↑/↓", "move"), ("enter", "open"), ("/", "search"), ("q", "quit"))


class State(Model):
    busy: bool = True


def set_busy(s: State, on: bool) -> State:
    return s.set(busy=on)


update = Update()


@update.key("b", help="busy")
def toggle_busy(s: State) -> State:
    return s.set(busy=not s.busy)


def view(s: State):
    with Col(gap=1):
        with Panel(title="Header(title, subtitle, right=, busy=, clock=)"):
            yield Header("app")
            yield Header("app", "3 tasks", right="v1.2")
            yield Header("app", "saving…" if s.busy else "saved", busy=s.busy)
            yield Header("app", "with a clock", right=Text("● online", style="$success"), clock="%H:%M")
        with Panel(title="Footer() · Footer(pairs, right) · Help(pairs)"):
            yield Footer()
            yield Footer(KEYS, "v1.2")
            yield Help(KEYS)
        with Row(gap=1):
            with Panel(title="Rule(title, char=, style=)", grow=1):
                yield Rule()
                yield Rule("section")
                yield Rule("double", char="═", style="$primary")
            with Panel(title="Dock(body, top=, bottom=, left=, right=)", grow=1):
                yield Dock(Text("body", align="center"), top=Text("top", style="$primary"),
                           bottom=Text("bottom", style="$primary"), left=Text("left", style="$secondary"),
                           right=Text("right", style="$secondary"), gap=(0, 1))
        with Panel(title="Spacer and Clock"), Row():
            yield Text("left")
            yield Spacer()
            yield Clock()
            yield Spacer()
            yield Text("right")
        yield Switch(s.busy, "busy: the spinner of the third header (b)", on_change=set_busy, key="busy")


PAGE = Page("Frame", "Basics", "Header, Footer, Help, Rule, Dock, Spacer and Clock", view, '''
Header("app", "3 tasks", right="v1.2", busy=m.saving, clock=True)   # clock="%H:%M"
Footer()                      # the app's shortcuts and the focused widget's keys
Footer([("ctrl+s", "save")], "v1.2")     Help(pairs)      # the same line, anywhere
Rule()     Rule("section")     Rule("double", char="═", style="$primary")
Dock(body, top=bar, bottom=Footer(), left=menu)   # the edges keep their size
Row(Text("left"), Spacer(), Clock())     # a Spacer takes the free columns
''', State(), update)
