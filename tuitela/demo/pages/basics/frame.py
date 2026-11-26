"""Frame: Header, Footer and Help (the lines around an app), a Rule whose border and title switch by key (the line
of a border or any character), Dock (edges around a body), Spacer and Clock."""

from __future__ import annotations

from typing import get_args

from .... import Clock, Col, Dock, Footer, Header, Help, Model, Panel, Row, Rule, Spacer, Switch, Text, Update
from ....render.options import Border, Side
from ...page import Page

KEYS = (("↑/↓", "move"), ("enter", "open"), ("/", "search"), ("q", "quit"))
RIGHT_GAP = 4  # columns between the items at the right of a Footer
CLOCKS: tuple[bool | str, ...] = (False, True, "%H:%M")  # no clock, the time with seconds, a format of your own
RULES: tuple[Border, ...] = get_args(Border)
SIDES: tuple[Side, ...] = get_args(Side)


class State(Model):
    busy: bool = True
    clock: bool | str = False
    rule: Border = "square"  # the default of a Rule
    align: Side = "left"


def set_busy(s: State, on: bool) -> State:
    return s.set(busy=on)


update = Update()


@update.key("b", help="busy")
def toggle_busy(s: State) -> State:
    return s.set(busy=not s.busy)


@update.key("c", help="header clock")
def next_clock(s: State) -> State:
    return s.set(clock=CLOCKS[(CLOCKS.index(s.clock) + 1) % len(CLOCKS)])


@update.key("r", help="rule border")
def next_rule(s: State) -> State:
    return s.set(rule=RULES[(RULES.index(s.rule) + 1) % len(RULES)])


@update.key("a", help="rule title side")
def next_align(s: State) -> State:
    return s.set(align=SIDES[(SIDES.index(s.align) + 1) % len(SIDES)])


def shown(value: object) -> str:
    """An option as the code writes it: a string quoted; True and False bare."""
    return f'"{value}"' if isinstance(value, str) else str(value)


def lines(s: State):
    with Panel(title=f"Header(title, subtitle, right=, busy={s.busy}, clock={shown(s.clock)})  (b, c: next)"):
        yield Header("app", "saving…" if s.busy else "3 tasks", right="v1.2", busy=s.busy, clock=s.clock)
    # three lines of keys on purpose: each takes its keys from somewhere else
    with Panel(title="Footer() · Footer(pairs, *right, gap=4) · Help(pairs, wrap=False)"):
        yield Footer()
        yield Footer(KEYS, "main", "v1.2", gap=RIGHT_GAP)
        yield Help(KEYS, wrap=False)


def view(s: State):
    with Col(gap=1):
        yield from lines(s)
        with Row(gap=1):
            with Panel(title="Rule(title, align=, border=)  (r, a: next)", grow=1):
                yield Text("")
                yield Rule(f"border={shown(s.rule)}, align={shown(s.align)}", align=s.align, border=s.rule,
                           style="$primary")
                yield Text("")
            with Panel(title="Dock(body, top=, bottom=, left=, right=)", grow=1):
                yield Dock(Text("body", align="center"), top=Text("top", style="$primary"),
                           bottom=Text("bottom", style="$primary"), left=Text("left", style="$secondary"),
                           right=Text("right", style="$secondary"), gap=(0, 1))
        with Row():
            yield Text("Spacer:", style="$muted")
            yield Spacer()
            yield Clock()
            yield Spacer()
            yield Text("a Clock between two", style="$muted")
        yield Switch(s.busy, "busy: the spinner of the header (b)", on_change=set_busy, key="busy")


PAGE = Page("Frame", "Basics", "Header, Footer, Help, Rule, Dock, Spacer and Clock", view, '''
Header("app", "3 tasks", right="v1.2", busy=m.saving, clock=True)   # clock="%H:%M"
Footer()                      # the app's shortcuts and the focused widget's keys
Footer([("ctrl+s", "save")], "main", "v1.2", gap=4)    # what goes at the right
Help(pairs, wrap=False)       # the same line of keys, anywhere; cut, not wrapped
Rule()   Rule("part", align="center")   Rule(border="heavy")   Rule(char="═")
Dock(body, top=bar, bottom=Footer(), left=menu)   # the edges keep their size
Row(Text("left"), Spacer(), Clock())     # a Spacer takes the free columns
''', State(), update)
