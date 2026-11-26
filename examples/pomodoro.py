"""Pomodoro: big clock, gradient bar and focus and break cycles.

    uv run python examples/pomodoro.py

Shows: a timer that only runs while the clock is on (`@update.every`), BigText, Progress with a gradient,
a Slider to set the length, a toast at the end of each cycle (top right, with a line that runs down with its
time: `App(toasts="top-right", toast_bar=True)`) and a question before quitting a running clock
(`App(confirm_quit=...)`).
"""

from __future__ import annotations

from tuitela import App, BigText, Center, Col, Footer, Header, Model, Panel, Progress, Row, Slider, Text, Update, fx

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
        return (m.set(resting=False, left=int(m.minutes * 60), running=False),
                fx.toast("Break is over", "info", "Pomodoro"))
    return (m.set(resting=True, left=PAUSE_MINUTES * 60, done=m.done + 1),
            fx.toast(f"Cycle {m.done + 1} done: time for a break", "success", "Pomodoro"))


@update.key(" ", "enter", help="start/pause")
def toggle(m: Pomodoro) -> Pomodoro:
    return m.set(running=not m.running)


@update.key("r", help="restart")
def reset(m: Pomodoro) -> Pomodoro:
    return m.set(left=m.total, running=False)


def quit_question(m: Pomodoro) -> str | None:
    """q and ctrl+c ask first while the clock runs."""
    return "The clock is running. Quit anyway?" if m.running else None


def set_length(m: Pomodoro, minutes: float) -> Pomodoro:
    return m.set(minutes=minutes, left=int(minutes * 60)) if m.idle else m


def view(m: Pomodoro):
    colors = ("$success", "$primary") if m.resting else ("$primary", "$secondary")
    clock = f"{m.left // 60:02d}:{m.left % 60:02d}"
    state = "break" if m.resting else "focus"
    with Col(gap=1, grow=1):
        yield Header("pomodoro", state, right=f"{m.done} cycles")
        with Center(grow=1), Panel(title=state.capitalize(), padding=(1, 3), width=60), Col(gap=1):
            yield Center(BigText(clock, colors=colors))
            yield Progress(1 - m.left / m.total, gradient=colors, fill="█", empty="░")
            with Row():
                yield Text("length ", style="$muted")
                yield Slider(m.minutes, minimum=MIN_MINUTES, maximum=MAX_MINUTES, on_change=set_length, grow=1)
                yield Text(" min", style="$muted")
            yield Text(f"{'running' if m.running else 'stopped'} · {state} · cycles done: {m.done}",
                       style="$muted", align="center")
        yield Footer()


if __name__ == "__main__":
    App(Pomodoro(), update, view, border="square", confirm_quit=quit_question, toasts="top-right", toast_bar=True).run()
