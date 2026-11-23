"""Widgets+: braille LineChart, clickable Calendar and Diff."""

from __future__ import annotations

import math

from ... import Calendar, Click, DateState, Diff, LineChart, Model, Panel, Text, Update, col, row
from ..page import Ctx, Page

OLD = "def add(a, b):\n    return a + b\n\nprint(add(1, 2))"
NEW = "def add(a: int, b: int) -> int:\n    return a + b\n\nprint(add(1, 2))\nprint(add(3, 4))"
POINTS = 60


class State(Model):
    day: DateState = DateState()


def view(s: State, ctx: Ctx):
    t = ctx.frame / 10
    series = ([math.sin(t + i / 4) for i in range(POINTS)], [math.cos(t / 2 + i / 6) * 0.6 for i in range(POINTS)])
    return col(
        Panel(LineChart(series, colors=("$primary", "$secondary"), minimum=-1, maximum=1, height=6),
              title="LineChart (braille)"),
        row(
            Panel(Calendar(s.day, id="cal"), title="Calendar (click a day or the arrows)", width=40),
            Panel(Diff(OLD, NEW), Text(""), Text(f"picked date: {s.day.value:%Y-%m-%d}", style="$muted"),
                  title="Diff", grow=1),
            gap=1,
        ),
    )


update = Update()


update.bind("day")  # arrows: day and week · pgup/pgdn or [ ]: month · { }: year · t: today


@update.on(Click, target=("cal", lambda t: isinstance(t, (int, str))))
def pick(s: State, msg: Click) -> State:
    return s.set(day=s.day.click(msg.target[1]))


PAGE = Page("Widgets+", "Visual", "LineChart, Calendar and Diff (from Ratatui, Bubble Tea and OpenTUI)", view, '''
LineChart([cpu, mem], colors=("$primary", "$secondary"))
Calendar(m.day, id="cal")     m.set(day=m.day.handle(key))     # DateState: day, month, year
Diff(before, after)
''', State(), update)
