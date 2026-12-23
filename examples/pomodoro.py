"""Pomodoro: big clock, gradient bar, focus and break cycles, and a long break after every fourth one.

    uv run python examples/pomodoro.py

Shows: a timer that only runs while the clock is on (`@update.every`), BigText, Progress with a gradient,
a Slider to set the length before the clock starts, a toast at the end of each cycle (top right, with a line that
runs down with its time: `App(toasts="top-right", toast_bar=True)`) and a question before quitting a running clock
(`App(confirm_quit=...)`).
"""

from __future__ import annotations

from tuitela import App, BigText, Center, Col, Footer, Header, Model, Panel, Progress, Row, Slider, Text, Update, fx

MIN_MINUTES, MAX_MINUTES = 1, 60
PAUSE_MINUTES, LONG_PAUSE_MINUTES = 5, 15
ROUND = 4  # focus cycles before a long break


class Pomodoro(Model):
    minutes: float = 25
    left: int = 25 * 60  # seconds left
    running: bool = False
    resting: bool = False
    done: int = 0  # finished focus cycles

    @property
    def pause(self) -> int:
        """Minutes of the break of this cycle: `done` already counts it during the break."""
        cycle = self.done if self.resting else self.done + 1
        return LONG_PAUSE_MINUTES if cycle % ROUND == 0 else PAUSE_MINUTES

    @property
    def total(self) -> int:
        return int((self.pause if self.resting else self.minutes) * 60)

    @property
    def fresh(self) -> bool:
        """A focus cycle that has not started: the length can still change."""
        return not self.running and not self.resting and self.left == self.total

    @property
    def phase(self) -> str:
        return "focus" if not self.resting else "long break" if self.pause == LONG_PAUSE_MINUTES else "break"


update = Update()


@update.every(1, when="running")
def second(m: Pomodoro):
    if m.left > 1:
        return m.set(left=m.left - 1)
    if m.resting:
        return skip_break(m), fx.toast("Break is over", "info", "Pomodoro")
    rest = m.set(resting=True, done=m.done + 1)
    done = f"Cycle {rest.done} done: time for a {rest.phase}"
    return rest.set(left=rest.total), fx.toast(done, "success", "Pomodoro")


@update.key(" ", "enter", help="start/pause")
def toggle(m: Pomodoro) -> Pomodoro:
    return m.set(running=not m.running)


@update.key("r", help="restart")
def reset(m: Pomodoro) -> Pomodoro:
    return m.set(left=m.total, running=False)


@update.key("s", help="skip the break", when="resting")
def skip_break(m: Pomodoro) -> Pomodoro:
    return m.set(resting=False, left=int(m.minutes * 60), running=False)


def quit_question(m: Pomodoro) -> str | None:
    """q and ctrl+c ask first while the clock runs."""
    return "The clock is running. Quit anyway?" if m.running else None


def set_length(m: Pomodoro, minutes: float) -> Pomodoro:
    return m.set(minutes=minutes, left=int(minutes * 60)) if m.fresh else m


def cycles(m: Pomodoro) -> Text:
    """A dot per focus cycle of this round, filled as they end."""
    filled = m.done % ROUND or (ROUND if m.phase == "long break" else 0)
    return Text(("● " * filled, "$primary"), ("○ " * (ROUND - filled), "$muted"),
                ("running" if m.running else "stopped", "$muted"), align="center")


def view(m: Pomodoro):
    colors = ("$success", "$primary") if m.resting else ("$primary", "$secondary")
    clock = f"{m.left // 60:02d}:{m.left % 60:02d}"
    count = f"{m.done} cycle{'' if m.done == 1 else 's'}"
    with Col(gap=1, grow=1):
        yield Header("pomodoro", m.phase, right=count)
        with Center(grow=1), Panel(title=m.phase.capitalize(), padding=(1, 3), width=60), Col(gap=1):
            yield Center(BigText(clock, colors=colors))
            yield Progress(1 - m.left / m.total, gradient=colors, fill="█", empty="░")
            if m.fresh:
                with Row():
                    yield Text("length ", style="$muted")
                    yield Slider(m.minutes, minimum=MIN_MINUTES, maximum=MAX_MINUTES, on_change=set_length, grow=1)
                    yield Text(" min", style="$muted")
            else:
                yield Text(f"{m.minutes:g} min of focus, {m.pause} of break", style="$muted", align="center")
            yield cycles(m)
        yield Footer()


if __name__ == "__main__":
    App(Pomodoro(), update, view, border="square", confirm_quit=quit_question, toasts="top-right", toast_bar=True).run()
