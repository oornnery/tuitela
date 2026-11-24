"""Widgets+: braille LineChart, clickable Calendar and Diff."""

from __future__ import annotations

import math
from datetime import date

from .... import Calendar, DateState, Diff, LineChart, Model, Panel, Text, Update, col, row
from ...page import Ctx, Page
from .charts import STEP

OLD = "def add(a, b):\n    return a + b\n\nprint(add(1, 2))"
NEW = "def add(a: int, b: int) -> int:\n    return a + b\n\nprint(add(1, 2))\nprint(add(3, 4))"
POINTS = 60


class State(Model):
    t: int = 0  # samples so far: the chart is a function of it
    day: DateState = DateState()
    picked: str = "—"


def pick(s: State, day: date) -> State:
    return s.set(picked=f"{day:%Y-%m-%d}")


def view(s: State, ctx: Ctx):
    t = s.t / 10
    series = ([math.sin(t + i / 4) for i in range(POINTS)], [math.cos(t / 2 + i / 6) * 0.6 for i in range(POINTS)])
    return col(
        Panel(LineChart(series, colors=("$primary", "$secondary"), minimum=-1, maximum=1, height=6),
              title="LineChart (braille)"),
        row(
            Panel(Calendar(s.day, on_pick=pick), title="Calendar (arrows, pgup/pgdn, click)", width=40),
            Panel(Diff(OLD, NEW), Text(""),
                  Text(f"marked: {s.day.value:%Y-%m-%d} · picked (enter or a click): {s.picked}", style="$muted"),
                  title="Diff", grow=1),
            gap=1,
        ),
    )


update = Update()


@update.every(STEP)
def sample(s: State) -> State:
    return s.set(t=s.t + 1)


PAGE = Page("Widgets+", "Visual", "LineChart, Calendar and Diff (from Ratatui, Bubble Tea and OpenTUI)", view, '''
LineChart([cpu, mem], colors=("$primary", "$secondary"))
Calendar(m.day, on_pick=set_due)   # DateState: arrows, pgup/pgdn, { }, t
Diff(before, after)
''', State(), update)
