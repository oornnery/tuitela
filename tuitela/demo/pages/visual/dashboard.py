"""Dashboard: a Grid of cards with live data and sections that open and close."""

from __future__ import annotations

import math

from .... import BarChart, Col, Collapsible, CollapsibleState, Grid, Model, Panel, Sparkline, Table, Text, Update
from ...page import Page
from .charts import STEP, WEEK, wave

SERVICES = (("api", "ok"), ("queue", "ok"), ("search", "slow"), ("e-mail", "ok"))
SLOW_MS = (120, 80)  # base and spread of the slow service's response time


class State(Model):
    t: int = 0  # samples so far: the fake data is a function of it
    summary: CollapsibleState = CollapsibleState(open=True)
    services: CollapsibleState = CollapsibleState()
    load: CollapsibleState = CollapsibleState()


def stat(title: str, value: str, values: list[float], color: str) -> Panel:
    return Panel(Text(value, style=f"bold {color}"), Sparkline(values, maximum=1, style=color), title=title, grow=1)


def view(s: State):
    cpu, mem, req = wave(s.t, 40), wave(s.t, 40, 2.1), wave(s.t, 40, 4.2)
    services = [[n, st if st == "ok" else f"{st} ({SLOW_MS[0] + s.t % SLOW_MS[1]} ms)"] for n, st in SERVICES]
    with Col(gap=1):
        with Grid(columns=4, gap=1):
            yield stat("CPU", f"{cpu[-1]:.0%}", cpu, "$primary")
            yield stat("Memory", f"{2 + mem[-1] * 6:.1f} GB", mem, "$secondary")
            yield stat("Requests/s", f"{int(300 + req[-1] * 900)}", req, "$success")
            yield stat("Errors", f"{int(req[-1] * 4)}", [v * 0.2 for v in req], "$error")
        yield Collapsible("Summary", Text("Search is slower than usual; the other services respond well.",
                                          style="$muted"), open=s.summary, summary="4 services, 1 slow")
        yield Collapsible("Services", Table(services, columns=("service", "status"), zebra=True), open=s.services,
                          summary=f"{len(SERVICES)} items")
        yield Collapsible("Load per day", BarChart([(d, round(40 + 30 * math.sin(i))) for i, d in enumerate(WEEK)],
                                                   maximum=100), open=s.load, summary="7 days")
        yield Text("tab marks a section · enter or a click opens it · a opens/closes all", style="$muted")


update = Update()


@update.every(STEP)
def sample(s: State) -> State:
    return s.set(t=s.t + 1)


@update.key("a", help="open/close all")
def toggle_all(s: State) -> State:
    is_open = not (s.summary.open or s.services.open or s.load.open)
    return s.set(summary=CollapsibleState(is_open), services=CollapsibleState(is_open), load=CollapsibleState(is_open))


PAGE = Page("Dashboard", "Visual", "Grid of cards, live data and sections that open and close", view, '''
Grid(*cards, columns=4, gap=1)
Collapsible("Services", table, open=m.services, summary="4 items")  # CollapsibleState
@update.every(0.08)       # new samples for the sparklines
''', State(), update)
