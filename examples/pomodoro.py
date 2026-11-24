"""Pomodoro: big clock, gradient bar and focus and break cycles.

    uv run python examples/pomodoro.py

Shows: a timer that only runs while the clock is on (`@update.every`), BigText, Progress with a gradient,
a Slider to set the length, a toast at the end of each cycle and a question before quitting a running clock.
"""

from __future__ import annotations

from tuitela import (
    App,
    BigText,
    Footer,
    Header,
    Model,
    Panel,
    Progress,
    Slider,
    Text,
    Update,
    center,
    col,
    confirm,
    quit,
    row,
    toast,
)

MIN_MINUTES, MAX_MINUTES = 1, 60
PAUSE_MINUTES = 5


class Pomodoro(Model):
    minutes: float = 25
    left: int = 25 * 60  # seconds left
    running: bool = False
    resting: bool = False
    done: int = 0  # finished focus cycles

    @property
    def total(self) -> int:
        return int((PAUSE_MINUTES if self.resting else self.minutes) * 60)

    @property
    def idle(self) -> bool:
        return not self.running and not self.resting


update = Update()


@update.every(1, when="running")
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



@update.key("q", help="quit")
def leave(m: Pomodoro):
    if not m.running:
        quit()
    return m, confirm("The clock is running. Quit anyway?", title="Quit", yes="Quit", danger=True, on_yes=quit,
                      also=("q", "ctrl+c"))


update.key("ctrl+c")(leave)


def set_length(m: Pomodoro, minutes: float) -> Pomodoro:
    return m.set(minutes=minutes, left=int(minutes * 60)) if m.idle else m


def view(m: Pomodoro):
    colors = ("$success", "$primary") if m.resting else ("$primary", "$secondary")
    clock = f"{m.left // 60:02d}:{m.left % 60:02d}"
    state = "break" if m.resting else "focus"
    body = col(
        center(BigText(clock, colors=colors)),
        Progress(1 - m.left / m.total, gradient=colors, fill="█", empty="░"),
        row(Text("length ", style="$muted"),
            Slider(m.minutes, minimum=MIN_MINUTES, maximum=MAX_MINUTES, on_change=set_length, grow=1),
            Text(" min", style="$muted")),
        Text(f"{'running' if m.running else 'stopped'} · {state} · cycles done: {m.done}", style="$muted",
             align="center"),
        gap=1,
    )
    return col(
        Header("pomodoro", state, right=f"{m.done} cycles"),
        center(Panel(body, title=state.capitalize(), padding=(1, 3), width=60), grow=1),
        Footer(),
        gap=1,
    )


if __name__ == "__main__":
    App(Pomodoro(), update, view, border="square", quit_on_ctrl_c=False).run()
