"""Indicadores: Progress (com animação suave e gradiente), Sparkline, BarChart e spinners."""

from __future__ import annotations

import math

from ... import BarChart, Model, Panel, Progress, Sparkline, Spinner, Text, Update, approach, col, row
from ..page import Ctx, Page, Tick

WEEK = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
TARGETS = (0.7, 0.25, 1.0, 0.5)
SPINNERS = (("$primary", "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"), ("$secondary", "|/-\\"), ("$success", "◐◓◑◒"), ("$warning", ".oOo"))
LOOP_FRAMES = 120


class State(Model):
    progress: float = 0.0
    target: int = 0  # índice em TARGETS


def wave(frame: int, n: int = 80, phase: float = 0.0) -> list[float]:
    t = frame / 10 + phase
    return [(math.sin((t + i) / 3) + 1) / 2 for i in range(n)]


def label(text: str) -> Text:
    return Text(text, style="$muted", width=11)


def view(s: State, ctx: Ctx):
    bars = [(d, round(50 + 40 * math.sin(ctx.frame / 20 + i))) for i, d in enumerate(WEEK)]
    return col(
        row(label("Progress"), Progress((ctx.frame % LOOP_FRAMES) / LOOP_FRAMES, label=True, grow=1)),
        row(label("suave"), Progress(s.progress, style="$success", fill="█", empty="░", label=True, grow=1)),
        row(label("gradiente"), Progress(0.85, gradient=("$primary", "$secondary", "$success"), grow=1)),
        Text("            espaço muda o alvo da barra suave; approach() anda até ele a cada tick", style="$muted"),
        row(label("Sparkline"), Sparkline(wave(ctx.frame), maximum=1, style="$secondary", grow=1)),
        row(label("Spinner"), row(*(Spinner(ctx.frame, style=c, frames=f) for c, f in SPINNERS), gap=2)),
        Panel(BarChart(bars, maximum=100, style="$success"), title="BarChart"),
        gap=1,
    )


update = Update()


@update.on(Tick)
def animate(s: State) -> State:
    return s.set(progress=approach(s.progress, TARGETS[s.target], 0.08))


@update.key(" ", help="novo alvo")
def new_target(s: State) -> State:
    return s.set(target=(s.target + 1) % len(TARGETS))


PAGE = Page("Indicadores", "Visual", "Progress, Sparkline, BarChart e Spinner", view, '''
Progress(m.valor, label=True)          Progress(0.8, gradient=("$primary", "$success"))
m.set(valor=approach(m.valor, m.alvo))  # a cada Tick: anima até o alvo
Sparkline(valores, maximum=1)    BarChart([("seg", 40), ("ter", 72)])    Spinner(m.frame)
''', State(), update)
