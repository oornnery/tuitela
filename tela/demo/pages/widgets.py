"""Widgets+: LineChart em braille, Calendar clicável e Diff."""

from __future__ import annotations

import math
from datetime import date

from ... import Calendar, Click, Diff, LineChart, Model, Panel, Text, Update, col, row
from ..page import Ctx, Page

OLD = "def soma(a, b):\n    return a + b\n\nprint(soma(1, 2))"
NEW = "def soma(a: int, b: int) -> int:\n    return a + b\n\nprint(soma(1, 2))\nprint(soma(3, 4))"
POINTS = 60


class State(Model):
    day: int = date.today().day


def view(s: State, ctx: Ctx):
    t = ctx.frame / 10
    series = ([math.sin(t + i / 4) for i in range(POINTS)], [math.cos(t / 2 + i / 6) * 0.6 for i in range(POINTS)])
    today = date.today()
    return col(
        Panel(LineChart(series, colors=("$primary", "$secondary"), minimum=-1, maximum=1, height=6),
              title="LineChart (braille)"),
        row(
            Panel(Calendar(today.year, today.month, selected=s.day, id="cal"), title="Calendar (clique num dia)",
                  width=34),
            Panel(Diff(OLD, NEW), Text(""), Text(f"dia escolhido: {s.day}", style="$muted"), title="Diff", grow=1),
            gap=1,
        ),
    )


update = Update()


@update.key("left", "h", help="dia anterior")
def prev_day(s: State) -> State:
    return s.set(day=max(1, s.day - 1))


@update.key("right", "l", help="próximo dia")
def next_day(s: State) -> State:
    return s.set(day=min(28, s.day + 1))


@update.on(Click, target=("cal", int))
def pick_day(s: State, msg: Click) -> State:
    return s.set(day=msg.target[1])


PAGE = Page("Widgets+", "Visual", "LineChart, Calendar e Diff (de Ratatui, Bubble Tea e OpenTUI)", view, '''
LineChart([cpu, mem], colors=("$primary", "$secondary"))
Calendar(2026, 11, selected=23, id="cal")     # Click(target=("cal", dia))
Diff(antes, depois)
''', State(), update)
