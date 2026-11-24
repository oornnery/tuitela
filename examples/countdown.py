"""Countdown: several named timers at once, big digits, a gradient bar and fireworks when one ends.

    uv run python examples/countdown.py

Shows: Countdown and Stopwatch, an every() subscription that only runs while something moves, two clock
faces (BigText with a Progress in a gradient, or the arc Gauge; v switches), a prompt for a custom duration,
toasts and the Fireworks effect behind the clock.
Keyboard and mouse: every button and every key in the footer can be clicked.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from tuitela import (
    App,
    BigText,
    Button,
    Click,
    Countdown,
    Footer,
    Gauge,
    Header,
    Key,
    ListView,
    Model,
    Panel,
    Progress,
    Prompted,
    Stopwatch,
    Text,
    Update,
    center,
    col,
    every,
    format_duration,
    prompt,
    quit,
    row,
    toast,
)
from tuitela.widgets.fx import Fireworks

TICK = 0.1  # seconds per step
CELEBRATE = 50  # steps of fireworks after a timer ends
PRESETS = (("1 min", 60), ("5 min", 300), ("10 min", 600), ("25 min", 1500))
COLORS = ("$primary", "$secondary")
HALF, WARN = 0.5, 0.85  # share of the time gone at which the arc turns yellow, then red
GAUGE_WIDTH = 30


@dataclass(frozen=True)
class Step:
    """One TICK of time."""


class Timer(Model):
    name: str
    clock: Countdown


class Timers(Model):
    timers: tuple[Timer, ...] = (Timer("5 min", Countdown(300)),)
    sel: int = 0
    frame: int = 0
    celebrate_until: int = 0  # fireworks play while frame < this
    focus: Stopwatch = Stopwatch()  # time spent with at least one timer running
    arc: bool = False  # the clock face: big digits with a bar, or the arc gauge

    @property
    def current(self) -> Timer | None:
        return self.timers[min(self.sel, len(self.timers) - 1)] if self.timers else None

    @property
    def running(self) -> bool:
        return any(t.clock.running for t in self.timers)

    def change(self, fn) -> Timers:
        """Apply `fn` to the selected timer's Countdown."""
        if not self.timers:
            return self
        i = min(self.sel, len(self.timers) - 1)
        timer = self.timers[i]
        return self.set(timers=(*self.timers[:i], timer.set(clock=fn(timer.clock)), *self.timers[i + 1 :]))


def parse(text: str) -> int | None:
    """"m:ss" or "m" to seconds; None if it is not a duration."""
    minutes, _, seconds = text.strip().partition(":")
    if not minutes.isdigit() or (seconds and not seconds.isdigit()):
        return None
    total = int(minutes) * 60 + int(seconds or 0)
    return total or None


def add(m: Timers, name: str, seconds: int) -> Timers:
    return m.set(timers=(*m.timers, Timer(name, Countdown(seconds))), sel=len(m.timers))


update = Update()


def subscriptions(m: Timers):
    return [every(TICK, Step())] if m.running or m.frame < m.celebrate_until else []


@update.on(Step)
def step(m: Timers):
    ticked = tuple(t.set(clock=t.clock.tick(TICK)) for t in m.timers)
    ended = [t.name for old, t in zip(m.timers, ticked, strict=True) if old.clock.running and t.clock.done]
    moved = m.set(timers=ticked, frame=m.frame + 1, focus=m.focus.set(running=m.running).tick(TICK))
    if not ended:
        return moved
    return moved.set(celebrate_until=moved.frame + CELEBRATE), [toast(f"{n} is done", "success", "Time!")
                                                                  for n in ended]


@update.key(" ", help="start/pause")
def toggle(m: Timers) -> Timers:
    return m.change(lambda c: c.toggle())


@update.key("r", help="reset")
def reset(m: Timers) -> Timers:
    return m.change(lambda c: c.reset())


@update.key("x", help="delete")
def delete(m: Timers) -> Timers:
    i = min(m.sel, len(m.timers) - 1)
    return m.set(timers=m.timers[:i] + m.timers[i + 1 :], sel=max(0, i - 1)) if m.timers else m


@update.key("up", "down", help="choose")
def choose(m: Timers, key: Key) -> Timers:
    return m.set(sel=max(0, min(len(m.timers) - 1, m.sel + (1 if key.name == "down" else -1))))


@update.key("1", "2", "3", "4", help="presets")
def preset(m: Timers, key: Key) -> Timers:
    name, seconds = PRESETS[int(key.name) - 1]
    return add(m, name, seconds)


@update.key("v", help="digits/arc")
def switch_face(m: Timers) -> Timers:
    return m.set(arc=not m.arc)


@update.key("n", help="custom")
def custom(m: Timers):
    return m, prompt("Duration (minutes:seconds)", tag="custom", placeholder="mm:ss")


@update.on(Prompted, tag="custom")
def typed(m: Timers, msg: Prompted):
    seconds = parse(msg.value)
    if seconds is None:
        return m, toast(f"{msg.value!r} is not a duration: use mm:ss", "error")
    return add(m, format_duration(seconds), seconds)


update.key("q", help="quit")(quit)

CLICKS = {"toggle": toggle, "reset": reset, "delete": delete, "custom": custom, "face": switch_face}


@update.on(Click, target=lambda t: t in CLICKS)
def button(m: Timers, msg: Click):
    return CLICKS[msg.target](m)


@update.on(Click, target=("preset", int))
def click_preset(m: Timers, msg: Click) -> Timers:
    return preset(m, Key(str(msg.target[1] + 1)))


@update.on(Click, target=("timers", int))
def pick(m: Timers, msg: Click) -> Timers:
    return m.set(sel=msg.target[1])


def label(t: Timer) -> Text:
    icon = "▶" if t.clock.running else "✓" if t.clock.done else "‖"
    return Text((f"{icon} ", "$primary"), t.name.ljust(10), (format_duration(math.ceil(t.clock.remaining)), "$muted"))


def clock(m: Timers):
    t = m.current
    if t is None:
        return center(Text("no timers: press 1-4 or n", style="$muted"))
    left = format_duration(math.ceil(t.clock.remaining))
    if m.arc:
        color = "$error" if t.clock.ratio > WARN else "$warning" if t.clock.ratio > HALF else "$success"
        face = [center(Gauge(t.clock.ratio, label="elapsed", style=color, width=GAUGE_WIDTH)),
                Text(left, style="bold $primary", align="center")]
    else:
        face = [center(BigText(left, colors=COLORS)),
                Progress(t.clock.ratio, gradient=("$success", "$warning", "$error"), fill="█", empty="░")]
    body = col(*face,
               row(Button("Pause" if t.clock.running else "Start", variant="primary", id="toggle"),
                   Button("Reset", id="reset"), Button("Delete", variant="error", id="delete"),
                   Button("Digits" if m.arc else "Arc", id="face"), gap=2),
               gap=1)
    card = center(Panel(body, title=t.name, focused=t.clock.running, style="on $surface", padding=(1, 3),
                        width=56))
    return Fireworks(m.frame, content=card, density=0.8 if m.frame < m.celebrate_until else 0, grow=1)


def view(m: Timers):
    timers = ListView([label(t) for t in m.timers], m.sel, id="timers") if m.timers else Text("")
    presets = row(*(Button(name, id=("preset", i)) for i, (name, _) in enumerate(PRESETS)),
                  Button("Custom…", id="custom"), gap=1)
    return col(
        Header("countdown", f"{len(m.timers)} timers", right=f"focus {format_duration(m.focus.elapsed)}"),
        presets,
        row(Panel(timers, title="timers", width=30), clock(m), gap=1, grow=1),
        Footer(update, model=m),
        gap=1,
    )


if __name__ == "__main__":
    App(Timers(), update, view, subscriptions=subscriptions, theme_key="ctrl+t", border="square").run()
