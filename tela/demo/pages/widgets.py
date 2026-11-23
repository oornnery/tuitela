"""Widgets+: LineChart em braille, Calendar clicável e Diff."""

from __future__ import annotations

import math

from ... import Calendar, Click, DateState, Diff, LineChart, Model, Panel, Text, Update, col, row
from ..page import Ctx, Page

OLD = "def soma(a, b):\n    return a + b\n\nprint(soma(1, 2))"
NEW = "def soma(a: int, b: int) -> int:\n    return a + b\n\nprint(soma(1, 2))\nprint(soma(3, 4))"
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
            Panel(Calendar(s.day, id="cal"), title="Calendar (clique num dia ou nas setas)", width=40),
            Panel(Diff(OLD, NEW), Text(""), Text(f"data escolhida: {s.day.value:%d/%m/%Y}", style="$muted"),
                  title="Diff", grow=1),
            gap=1,
        ),
    )


update = Update()


update.bind("day")  # setas: dia e semana · pgup/pgdn ou [ ]: mês · { }: ano · t: hoje


@update.on(Click, target=("cal", lambda t: isinstance(t, (int, str))))
def pick(s: State, msg: Click) -> State:
    return s.set(day=s.day.click(msg.target[1]))


PAGE = Page("Widgets+", "Visual", "LineChart, Calendar e Diff (de Ratatui, Bubble Tea e OpenTUI)", view, '''
LineChart([cpu, mem], colors=("$primary", "$secondary"))
Calendar(m.dia, id="cal")     m.set(dia=m.dia.handle(key))     # DateState: dia, mês, ano
Diff(antes, depois)
''', State(), update)
