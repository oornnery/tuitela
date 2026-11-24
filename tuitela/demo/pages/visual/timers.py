"""Timers: a stopwatch and a countdown (TimerState) that count by themselves, on_done, Gauge and Heatmap."""

from __future__ import annotations

from .... import Button, Gauge, Heatmap, Model, Panel, Text, Timer, TimerState, Update, col, row, toast
from ...page import Ctx, Page

COUNTDOWN = 10.0
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEKS = 16
HEAT_PERIOD = 9  # the map pattern repeats every 9 days
HEAT_STRIDE = 5  # shuffles the values so the map does not look like a staircase
HEAT = tuple(tuple((week * len(WEEKDAYS) + day) * HEAT_STRIDE % HEAT_PERIOD for week in range(WEEKS))
             for day in range(len(WEEKDAYS)))


class State(Model):
    watch: TimerState = TimerState()  # length 0: a stopwatch
    timer: TimerState = TimerState(COUNTDOWN)
    rings: int = 0


def toggle_watch(s: State) -> State:
    return s.set(watch=s.watch.toggle())


def toggle_timer(s: State) -> State:
    return s.set(timer=s.timer.reset().start() if s.timer.finished() else s.timer.toggle())


def reset(s: State) -> State:
    return s.set(watch=s.watch.reset(), timer=s.timer.reset())


def ring(s: State):
    """on_done: the countdown reached zero (called once per run)."""
    return s.set(rings=s.rings + 1), toast("time is up", "success", "Countdown")


def view(s: State, ctx: Ctx):
    running = "running" if s.watch.running else "stopped"
    done = s.timer.finished()
    return col(
        row(
            Panel(Timer(s.watch, big=True, colors=("$primary", "$secondary")), Text(running, style="$muted"),
                  row(Button("Start/Pause (space)", on_click=toggle_watch), Text(" "),
                      Button("Reset (r)", on_click=reset)),
                  title="Stopwatch: TimerState()", grow=1),
            Panel(Timer(s.timer, on_done=ring, style="bold"),
                  Gauge(s.timer.ratio(), label="elapsed", style="$error" if done else "$warning"),
                  Text(f"on_done called {s.rings} time(s)", style="$muted"),
                  Button("Countdown (c)", on_click=toggle_timer),
                  title=f"Countdown: TimerState({COUNTDOWN:.0f})", width=34),
            gap=1,
        ),
        Panel(row(Text("\n".join(WEEKDAYS), style="$muted"), Text(" "), Heatmap(HEAT)),
              title="Heatmap (one column per week)"),
        gap=1,
    )


update = Update()
update.key(" ", help="start/pause")(toggle_watch)
update.key("c", help="countdown")(toggle_timer)
update.key("r", help="reset")(reset)


PAGE = Page("Timers", "Visual", "Stopwatch and countdown (TimerState), on_done, Gauge and Heatmap", view, '''
watch: TimerState = TimerState()     timer: TimerState = TimerState(10)  # model
m.set(watch=m.watch.toggle())         # start/pause; .reset(); no ticks in the model
Timer(m.watch, big=True)             Timer(m.timer, on_done=ring)   # ring(m) at 0
Gauge(m.timer.ratio(), label="elapsed")      Heatmap({date(2024, 1, 1): 3})
''', State(), update)
