"""Countdown: several named timers at once, big digits, a gradient bar and fireworks when one ends.

    uv run python examples/countdown.py

Shows: TimerState on the App's clock, an `@update.every` that only runs while a timer moves, two clock faces
(BigText digits with a Progress in a gradient, or the arc Gauge; v switches), a prompt for a custom duration,
which can carry a name ("tea 3:00"), toasts and the Fireworks effect behind the clock. Quitting while a timer runs
asks first.
Keyboard and mouse: every button and every key in the footer can be clicked; ctrl+t switches the theme.
"""

from __future__ import annotations

import math

from tuitela import (
    App,
    Button,
    Center,
    Col,
    Fireworks,
    Footer,
    Gauge,
    Header,
    Key,
    List,
    ListState,
    Model,
    Panel,
    Progress,
    Row,
    Text,
    Timer,
    TimerState,
    Update,
    format_duration,
    fx,
)

TICK = 0.1  # seconds between two checks for a timer that ended
CELEBRATE = 5  # seconds of fireworks after a timer ends
DENSITY = 0.8
PRESETS = (("1 min", 60), ("5 min", 300), ("10 min", 600), ("25 min", 1500))
COLORS = ("$primary", "$secondary")
HALF, WARN = 0.5, 0.85  # share of the time gone at which the arc turns yellow, then red
GAUGE_WIDTH = 30
NAME_WIDTH = 14  # columns of a timer's name in the list


class Alarm(Model):
    name: str
    clock: TimerState


class Timers(Model):
    timers: ListState = ListState((Alarm("5 min", TimerState(300)),))
    party: TimerState = TimerState(CELEBRATE)  # the fireworks play while it counts
    worked: TimerState = TimerState()  # a stopwatch: time spent with at least one timer running
    arc: bool = False  # the clock face: big digits with a bar, or the arc gauge

    @property
    def running(self) -> bool:
        return any(t.clock.running for t in self.timers.items)

    @property
    def celebrating(self) -> bool:
        return self.party.running and not self.party.finished()


def parse(text: str) -> int | None:
    """"m:ss" or "m" to seconds; None if it is not a duration."""
    minutes, _, seconds = text.strip().partition(":")
    if not minutes.isdigit() or (seconds and not seconds.isdigit()):
        return None
    total = int(minutes) * 60 + int(seconds or 0)
    return total or None


def parse_alarm(text: str) -> Alarm | None:
    """"tea 3:00" or "3:00": a timer, named after its duration when it has no name of its own."""
    name, _, duration = text.strip().rpartition(" ")
    seconds = parse(duration)
    return None if seconds is None else Alarm(name.strip() or format_duration(seconds), TimerState(seconds))


def synced(m: Timers) -> Timers:
    """The stopwatch runs while some timer runs."""
    return m.set(worked=m.worked.start() if m.running else m.worked.pause())


def add(m: Timers, alarm: Alarm):
    return m.set(timers=m.timers.add(alarm)), fx.focus("timers")


def finish(t: Alarm) -> Alarm:
    return t.set(clock=t.clock.pause()) if t.clock.running and t.clock.finished() else t


update = Update()


@update.every(TICK, when="running")
def step(m: Timers):
    items = tuple(finish(t) for t in m.timers.items)
    ended = [new.name for old, new in zip(m.timers.items, items, strict=True) if new is not old]
    if not ended:
        return m
    moved = synced(m.set(timers=m.timers.with_items(items), party=TimerState(CELEBRATE).start()))
    return moved, [fx.toast(f"{name} is done", "success", "Time!") for name in ended]


def change(m: Timers, clock: TimerState) -> Timers:
    return synced(m.set(timers=m.timers.replace(m.timers.current.set(clock=clock))))


@update.key(" ", help="start/pause", when="timers")
def toggle(m: Timers) -> Timers:
    """Start or pause; a timer that ended starts again from the top."""
    clock = m.timers.current.clock
    return change(m, clock.reset().start() if clock.finished() else clock.toggle())


@update.key("r", help="reset", when="timers")
def reset(m: Timers) -> Timers:
    return change(m, m.timers.current.clock.reset())


@update.key("x", help="delete", when="timers")
def delete(m: Timers) -> Timers:
    i, items = m.timers.index, m.timers.items
    return synced(m.set(timers=ListState(items[:i] + items[i + 1 :], max(0, i - 1))))


def add_preset(m: Timers, i: int):
    name, seconds = PRESETS[i]
    return add(m, Alarm(name, TimerState(seconds)))


@update.key("1", "2", "3", "4", help="presets")
def preset(m: Timers, key: Key):
    return add_preset(m, int(key.name) - 1)


@update.key("v", help="digits/arc")
def switch_face(m: Timers) -> Timers:
    return m.set(arc=not m.arc)


def typed(m: Timers, text: str):
    alarm = parse_alarm(text)
    if alarm is None:
        return m, fx.toast(f"{text!r} is not a duration: use mm:ss, with a name before it if you like", "error")
    return add(m, alarm)


@update.key("n", help="custom")
def custom(m: Timers):
    return m, fx.prompt("Name (optional) and minutes:seconds", placeholder="tea 3:00", on_submit=typed)


def quit_question(m: Timers) -> str | None:
    """q and ctrl+c ask first while a timer runs."""
    return "A timer is running. Quit anyway?" if m.running else None


def label(t: Alarm) -> Text:
    icon = "▶" if t.clock.running else "✓" if t.clock.finished() else "‖"
    return Text((f"{icon} ", "$primary"), t.name[:NAME_WIDTH].ljust(NAME_WIDTH + 1),
                (format_duration(math.ceil(t.clock.left())), "$muted"))


def card(m: Timers, t: Alarm):
    """The selected timer: its face (big digits or an arc) and its buttons."""
    ratio = t.clock.ratio()
    start = "Pause" if t.clock.running else "Again" if t.clock.finished() else "Start"
    with Center(grow=1), Panel(title=t.name, style="on $surface", padding=(1, 3), width=56), Col(gap=1):
        if m.arc:
            color = "$error" if ratio > WARN else "$warning" if ratio > HALF else "$success"
            yield Center(Gauge(ratio, label="elapsed", style=color, width=GAUGE_WIDTH))
            yield Center(Timer(t.clock, style="bold $primary"))
        else:
            yield Center(Timer(t.clock, big=True, colors=COLORS))
            yield Progress(ratio, gradient=("$success", "$warning", "$error"), fill="█", empty="░")
        with Row(gap=2):
            yield Button(start, variant="primary", on_click=toggle, key="toggle")
            yield Button("Reset", on_click=reset, key="reset")
            yield Button("Delete", variant="error", on_click=delete, key="delete")
            yield Button("Digits" if m.arc else "Arc", on_click=switch_face, key="face")


def view(m: Timers):
    t = m.timers.current
    with Col(gap=1, grow=1):
        yield Header("countdown", f"{len(m.timers)} timers", right=f"focus {format_duration(m.worked.elapsed())}")
        with Row(gap=1, grow=1):
            with Panel(title="timers", width=30):
                yield List(m.timers, render=label, id="timers")
            if t is None:
                yield Center(Text("no timers: press 1-4 or n", style="$muted"), grow=1)
            else:
                yield Fireworks(content=card(m, t), density=DENSITY if m.celebrating else 0, grow=1)
        with Row(gap=1):
            for i, (name, _) in enumerate(PRESETS):
                yield Button(name, on_click=add_preset, value=i, key=("preset", i))
            yield Button("Custom…", on_click=custom, key="custom")
        yield Footer()


if __name__ == "__main__":
    App(Timers(), update, view, border="square", confirm_quit=quit_question).run()
