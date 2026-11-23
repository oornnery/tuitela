"""Dashboard: a Grid of cards with animated data and sections that open and close."""

from __future__ import annotations

import math

from ... import BarChart, Click, Collapsible, Grid, Model, Panel, Sparkline, Table, Text, Update, col
from ..page import Ctx, Page
from .charts import WEEK, wave

SERVICES = (("api", "ok"), ("queue", "ok"), ("search", "slow"), ("e-mail", "ok"))
SECTIONS = ("Summary", "Services", "Load per day")


class State(Model):
    open: frozenset = frozenset({"Summary"})


def stat(title: str, value: str, values: list[float], color: str) -> Panel:
    return Panel(Text(value, style=f"bold {color}"), Sparkline(values, maximum=1, style=color), title=title, grow=1)


def view(s: State, ctx: Ctx):
    cpu, mem, req = wave(ctx.frame, 40), wave(ctx.frame, 40, 2.1), wave(ctx.frame, 40, 4.2)
    services = [[n, st if st == "ok" else f"{st} ({120 + ctx.frame % 80} ms)"] for n, st in SERVICES]

    def section(name: str, summary: str, *body):
        return Collapsible(name, *body, open=name in s.open, summary=summary, id=("section", name))

    return col(
        Grid(stat("CPU", f"{cpu[-1]:.0%}", cpu, "$primary"),
             stat("Memory", f"{2 + mem[-1] * 6:.1f} GB", mem, "$secondary"),
             stat("Requests/s", f"{int(300 + req[-1] * 900)}", req, "$success"),
             stat("Errors", f"{int(req[-1] * 4)}", [v * 0.2 for v in req], "$error"), columns=4, gap=1),
        section("Summary", "4 services, 1 slow",
                Text("Search is slower than usual; the other services respond well.", style="$muted")),
        section("Services", f"{len(SERVICES)} items", Table(["service", "status"], services, zebra=True)),
        section("Load per day", "7 days",
                BarChart([(d, round(40 + 30 * math.sin(i))) for i, d in enumerate(WEEK)], maximum=100)),
        Text("enter opens/closes all; a click opens one (Collapsible)", style="$muted"),
        gap=1,
    )


update = Update()


@update.key("enter", " ", help="open/close all")
def toggle_all(s: State) -> State:
    return s.set(open=frozenset() if s.open else frozenset(SECTIONS))


@update.on(Click, target=("section", str))
def toggle(s: State, msg: Click) -> State:
    return s.set(open=s.open ^ {msg.target[1]})


PAGE = Page("Dashboard", "Visual", "Grid of cards, animated data and sections that open and close", view, '''
Grid(*cards, columns=4, gap=1)
Collapsible("Services", table, open=is_open, summary="4 items", id="services")
''', State(), update)
