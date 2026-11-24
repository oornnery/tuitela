"""Pomodoro: big clock, gradient bar and focus and break cycles.

    uv run python examples/pomodoro.py

Shows: an every() subscription that only runs while the clock is on, BigText, Progress with a gradient,
a Slider to set the length and a toast at the end of each cycle.
"""

from __future__ import annotations

from dataclasses import dataclass

from tuitela import (
    App,
    BigText,
    Footer,
    Header,
    Key,
    Model,
    Panel,
    Progress,
    Slider,
    Text,
    Update,
    center,
    col,
    every,
    quit,
    row,
    slide,
    toast,
)

MIN_MINUTES, MAX_MINUTES = 1, 60
PAUSE_MINUTES = 5


@dataclass(frozen=True)
class Second:
    pass


class Pomodoro(Model):
    minutes: float = 25
    left: int = 25 * 60  # seconds left
    running: bool = False
    resting: bool = False
    done: int = 0  # finished focus cycles

    @property
    def total(self) -> int:
        return int((PAUSE_MINUTES if self.resting else self.minutes) * 60)


update = Update()


def subscriptions(m: Pomodoro):
    return [every(1, Second())] if m.running else []


@update.on(Second)
def second(m: Pomodoro):
    if m.left > 1:
        return m.set(left=m.left - 1)
    if m.resting:
        return m.set(resting=False, left=int(m.minutes * 60), running=False), toast("Break is over", "info", "Pomodoro")
    return (m.set(resting=True, left=PAUSE_MINUTES * 60, done=m.done + 1),
            toast(f"Cycle {m.done + 1} done: time for a break", "success", "Pomodoro"))


@update.key(" ", "enter", help="start/pause")
def toggle(m: Pomodoro) -> Pomodoro:
    return m.set(running=not m.running)


@update.key("r", help="restart")
def reset(m: Pomodoro) -> Pomodoro:
    return m.set(left=m.total, running=False)


@update.key("left", "right", "h", "l", help="length", when=lambda m: not m.running and not m.resting)
def duration(m: Pomodoro, key: Key) -> Pomodoro:
    minutes = slide(m.minutes, key, minimum=MIN_MINUTES, maximum=MAX_MINUTES)
    return m.set(minutes=minutes, left=int(minutes * 60))


update.key("q", help="quit")(quit)


def view(m: Pomodoro):
    colors = ("$success", "$primary") if m.resting else ("$primary", "$secondary")
    clock = f"{m.left // 60:02d}:{m.left % 60:02d}"
    state = "break" if m.resting else "focus"
    body = col(
        center(BigText(clock, colors=colors)),
        Progress(1 - m.left / m.total, gradient=colors, fill="█", empty="░"),
        row(Text("length ", style="$muted"),
            Slider(m.minutes, minimum=MIN_MINUTES, maximum=MAX_MINUTES, focused=not m.running, grow=1),
            Text(" min", style="$muted")),
        Text(f"{'running' if m.running else 'stopped'} · {state} · cycles done: {m.done}", style="$muted",
             align="center"),
        gap=1,
    )
    return col(
        Header("pomodoro", state, right=f"{m.done} cycles"),
        center(Panel(body, title=state.capitalize(), focused=m.running, padding=(1, 3), width=60), grow=1),
        Footer(update, model=m),
        gap=1,
    )


if __name__ == "__main__":
    App(Pomodoro(), update, view, subscriptions=subscriptions, theme_key="ctrl+t", border="square").run()
