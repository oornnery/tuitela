"""Timers: Stopwatch and Countdown driven by a page subscription, Gauge and Heatmap."""

from __future__ import annotations

from dataclasses import dataclass

from .... import (
    BigText,
    Button,
    Click,
    Countdown,
    Gauge,
    Heatmap,
    Model,
    Panel,
    Stopwatch,
    Text,
    Update,
    col,
    every,
    format_duration,
    row,
)
from ...page import Ctx, Page

STEP = 0.1  # seconds between two Pulses
COUNTDOWN = 10.0
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEKS = 16
HEAT_PERIOD = 9  # the map pattern repeats every 9 days
HEAT_STRIDE = 5  # shuffles the values so the map does not look like a staircase
HEAT = tuple(tuple((week * len(WEEKDAYS) + day) * HEAT_STRIDE % HEAT_PERIOD for week in range(WEEKS))
             for day in range(len(WEEKDAYS)))


@dataclass(frozen=True)
class Pulse:
    """One step of this page's clock (comes from `every`, only while something is running)."""


class State(Model):
    watch: Stopwatch = Stopwatch()
    timer: Countdown = Countdown(COUNTDOWN)


def view(s: State, ctx: Ctx):
    state = "running" if s.watch.running else "stopped"
    left = "done!" if s.timer.done else f"{format_duration(s.timer.remaining)} left"
    return col(
        row(
            Panel(BigText(format_duration(s.watch.elapsed)), Text(state, style="$muted"),
                  row(Button("Start/Pause (space)", id="stopwatch"), Text(" "), Button("Reset (r)", id="reset")),
                  title="Stopwatch", grow=1),
            Panel(Gauge(s.timer.ratio, label="elapsed", style="$error" if s.timer.done else "$warning"),
                  Text(left, style="bold"), Button("Countdown (c)", id="countdown"),
                  title=f"Countdown of {COUNTDOWN:.0f}s", width=26),
            gap=1,
        ),
        Panel(row(Text("\n".join(WEEKDAYS), style="$muted"), Text(" "), Heatmap(HEAT)),
              title="Heatmap (one column per week)"),
        gap=1,
    )


def subscriptions(s: State) -> list:
    return [every(STEP, Pulse())] if s.watch.running or s.timer.running else []


update = Update()


@update.on(Pulse)
def pulse(s: State) -> State:
    return s.set(watch=s.watch.tick(STEP), timer=s.timer.tick(STEP))


@update.key(" ", help="start/pause")
def toggle_watch(s: State) -> State:
    return s.set(watch=s.watch.toggle())


@update.key("c", help="countdown")
def toggle_timer(s: State) -> State:
    return s.set(timer=s.timer.reset().start() if s.timer.done else s.timer.toggle())


@update.key("r", help="reset")
def reset(s: State) -> State:
    return s.set(watch=s.watch.reset(), timer=s.timer.reset())


@update.on(Click, target="stopwatch")
def click_watch(s: State) -> State:
    return toggle_watch(s)


@update.on(Click, target="reset")
def click_reset(s: State) -> State:
    return reset(s)


@update.on(Click, target="countdown")
def click_timer(s: State) -> State:
    return toggle_timer(s)


PAGE = Page("Timers", "Visual", "Stopwatch, Countdown, Gauge and Heatmap", view, '''
subscriptions=lambda m: [every(0.1, Pulse())] if m.watch.running else []
m.set(watch=m.watch.tick(0.1))        Text(format_duration(m.watch.elapsed))
Gauge(m.timer.ratio, label="elapsed")      Heatmap({date(2024, 1, 1): 3})
''', State(), update, subscriptions=subscriptions)
