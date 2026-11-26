"""Timers: a stopwatch and a countdown (TimerState) that count by themselves, on_done, Gauge, Heatmap, and
Progress of tasks (Task) with their count, rate and ETA on the same clock."""

from __future__ import annotations

from .... import (
    Button,
    Col,
    Gauge,
    Heatmap,
    Model,
    Panel,
    Progress,
    Row,
    Task,
    Text,
    Timer,
    TimerState,
    Update,
    Wrap,
    fx,
)
from ....render.options import ProgressColumn
from ...page import Page

COUNTDOWN = 10.0
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEKS = 16
HEAT_PERIOD = 9  # the map pattern repeats every 9 days
HEAT_STRIDE = 5  # shuffles the values so the map does not look like a staircase
TASKS = (Task("copy", total=120), Task("index", total=48), Task("upload", total=300))
SPEEDS = (6, 2, 9)  # units each task does per step
WORK_STEP = 0.25  # seconds between two steps of the fake work
TASK_COLUMNS: tuple[ProgressColumn, ...] = ("name", "bar", "count", "rate", "eta")
HEAT = tuple(tuple((week * len(WEEKDAYS) + day) * HEAT_STRIDE % HEAT_PERIOD for week in range(WEEKS))
             for day in range(len(WEEKDAYS)))


class State(Model):
    watch: TimerState = TimerState()  # length 0: a stopwatch
    timer: TimerState = TimerState(COUNTDOWN)
    rings: int = 0
    tasks: tuple[Task, ...] = TASKS

    @property
    def working(self) -> bool:
        return any(task.started is not None and not task.finished for task in self.tasks)


def toggle_watch(s: State) -> State:
    return s.set(watch=s.watch.toggle())


def toggle_timer(s: State) -> State:
    return s.set(timer=s.timer.reset().start() if s.timer.finished() else s.timer.toggle())


def reset(s: State) -> State:
    return s.set(watch=s.watch.reset(), timer=s.timer.reset())


def start_tasks(s: State) -> State:
    return s.set(tasks=tuple(task.start() for task in TASKS))


def ring(s: State):
    """on_done: the countdown reached zero (called once per run)."""
    return s.set(rings=s.rings + 1), fx.toast("time is up", "success", "Countdown")


def view(s: State):
    running = "running" if s.watch.running else "stopped"
    done = s.timer.finished()
    with Col(gap=1):
        with Row(gap=1):
            with Panel(title="Stopwatch: TimerState()", grow=1):
                yield Timer(s.watch, big=True, colors=("$primary", "$secondary"))
                yield Text(running, style="$muted")
                with Wrap():
                    yield Button("Start/Pause (space)", on_click=toggle_watch)
                    yield Button("Reset (r)", on_click=reset)
            with Panel(title=f"Countdown: TimerState({COUNTDOWN:.0f})", width="40%"):
                yield Timer(s.timer, on_done=ring, style="bold")
                yield Gauge(s.timer.ratio(), label="elapsed", style="$error" if done else "$warning")
                yield Text(f"on_done called {s.rings} time(s)", style="$muted")
                yield Button("Countdown (c)", on_click=toggle_timer)
        with Row(gap=1):
            with Panel(title="Heatmap (one column per week)"), Row():
                yield Text("\n".join(WEEKDAYS), style="$muted")
                yield Text(" ")
                yield Heatmap(HEAT)
            with Panel(title="Progress(tasks)", grow=1):
                yield Progress(s.tasks, columns=TASK_COLUMNS)
                yield Text("")
                yield Button("Start the tasks (t)", on_click=start_tasks)


update = Update()
update.key(" ", help="start/pause")(toggle_watch)
update.key("c", help="countdown")(toggle_timer)
update.key("r", help="reset")(reset)
update.key("t", help="tasks")(start_tasks)


@update.every(WORK_STEP, when="working")
def work(s: State) -> State:
    return s.set(tasks=tuple(task.advance(speed) for task, speed in zip(s.tasks, SPEEDS, strict=True)))


PAGE = Page("Timers", "Visual", "Stopwatch and countdown (TimerState), on_done, Gauge, Heatmap, Progress of tasks",
            view, '''
watch: TimerState = TimerState()     timer: TimerState = TimerState(10)  # model
m.set(watch=m.watch.toggle())         # start/pause; .reset(); no ticks in the model
Timer(m.watch, big=True)             Timer(m.timer, on_done=ring)   # ring(m) at 0
Gauge(m.timer.ratio(), label="elapsed")      Heatmap({date(2024, 1, 1): 3})
copy: Task = Task("copy", total=120)          m.set(copy=m.copy.advance(6))
Progress((m.copy, m.index), columns=("name", "bar", "count", "rate", "eta"))
''', State(), update)
