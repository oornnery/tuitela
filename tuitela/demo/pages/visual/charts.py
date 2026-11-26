"""Charts: Progress (with smooth animation, gradient, a stack and its looks), Sparkline, BarChart and the
named spinners."""

from __future__ import annotations

import math

from .... import BarChart, Col, Model, Panel, Progress, Row, Sparkline, Spinner, Text, Update, approach
from ....render.options import SpinnerKind
from ...page import Page

WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
TARGETS = (0.7, 0.25, 1.0, 0.5)
SPINNERS: tuple[tuple[str, SpinnerKind], ...] = (
    ("$primary", "dots"), ("$secondary", "line"), ("$success", "arc"), ("$warning", "circle"),
    ("$primary", "bounce"), ("$secondary", "grow"), ("$success", "pulse"), ("$warning", "clock"),
)
LOOK_RATIO = 0.6  # how full the bars that show the looks are
LOOP_FRAMES = 120
STACK = ((0.25, "$warning"), (0.1, "$secondary"))  # the parts after the filled one: used, cache, free


STEP = 0.08  # seconds between two samples of the fake data
SMOOTH = 0.08  # share of the way to the target the smooth bar moves each step


class State(Model):
    t: int = 0  # samples so far: the fake data is a function of it
    progress: float = 0.0
    target: int = 0  # index into TARGETS


def wave(t: int, n: int = 80, phase: float = 0.0) -> list[float]:
    x = t / 10 + phase
    return [(math.sin((x + i) / 3) + 1) / 2 for i in range(n)]


def label(text: str) -> Text:
    return Text(text, style="$muted", width=11)


def view(s: State):
    bars = [(d, round(50 + 40 * math.sin(s.t / 20 + i))) for i, d in enumerate(WEEK)]
    with Col(gap=1):
        yield Row(label("Progress"), Progress((s.t % LOOP_FRAMES) / LOOP_FRAMES, label=True, grow=1))
        yield Row(label("smooth"), Progress(s.progress, style="$success", fill="█", empty="░", label=True, grow=1))
        yield Row(label("gradient"), Progress(0.85, gradient=("$primary", "$secondary", "$success"), grow=1))
        yield Row(label("stack"), Progress(0.45, stack=STACK, grow=1))
        with Row():
            yield label("look=")
            with Row(gap=2, grow=1):
                yield Progress(LOOK_RATIO, look="line", label=True, grow=1)
                yield Progress(LOOK_RATIO, look="segments", label=True, grow=1)
        yield Row(label("Sparkline"), Sparkline(wave(s.t), maximum=1, style="$secondary", grow=1))
        with Row():
            yield label("Spinner")
            with Row(gap=2):
                for color, kind in SPINNERS:
                    yield Spinner(style=color, kind=kind)
        with Panel(title="BarChart"):
            yield BarChart(bars, maximum=100, style="$success")


update = Update()


@update.every(STEP)
def sample(s: State) -> State:
    return s.set(t=s.t + 1, progress=approach(s.progress, TARGETS[s.target], SMOOTH))


@update.key(" ", help="new target")
def new_target(s: State) -> State:
    return s.set(target=(s.target + 1) % len(TARGETS))


PAGE = Page("Charts", "Visual", "Progress, Sparkline, BarChart and Spinner", view, '''
Progress(m.value, label=True)      Progress(0.8, gradient=("$primary", "$success"))
Progress(0.45, stack=((0.25, "$warning"), (0.1, "$secondary")))   # used, cache, free
Progress(0.6, look="line")    Progress(0.6, look="segments")   # look="bar" by default
@update.every(0.08)        # new data; approach(m.value, target) eases toward it
Sparkline(values, maximum=1)   BarChart([("mon", 40), ("tue", 72)])   Spinner()
Spinner(kind="arc")   # also "line", "circle", "bounce", "grow", "pulse", "clock"
''', State(), update)
