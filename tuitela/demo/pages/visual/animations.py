"""Animations: Tween with easing, pulse, blend, typed text and BigText in a gradient, all on the App's clock."""

from __future__ import annotations

from collections.abc import Callable, Hashable

from .... import (
    Model,
    Progress,
    Text,
    Timer,
    TimerState,
    Tween,
    Update,
    blend,
    bounce,
    col,
    ease_in,
    ease_in_out,
    ease_out,
    frame_now,
    linear,
    pulse,
    row,
)
from ....render.anim import again, elapsed
from ....render.buffer import Buffer
from ....render.node import Node, Rect
from ....widgets.effects.reveal import Reveal
from ...page import Ctx, Page

EASES = (("linear", linear), ("ease_in", ease_in), ("ease_out", ease_out), ("ease_in_out", ease_in_out),
         ("bounce", bounce))
FPS = 30
SLIDE_FRAMES = 40
PULSE_FRAMES = 40
MESSAGE = "Animations are just values that change every frame."


class Eased(Node):
    """A bar that fills with a Tween from the moment it is shown (`key`: a new key plays it again)."""

    __slots__ = ("ease", "key")

    def __init__(self, ease: Callable[[float], float], key: Hashable, **layout) -> None:
        super().__init__(**layout)
        self.ease, self.key = ease, key

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        seconds = elapsed(buf, self.key)
        frame = SLIDE_FRAMES if seconds is None else int(seconds * FPS)
        if frame < SLIDE_FRAMES:
            again(buf, 1 / FPS)
        value = Tween(0.0, 1.0, frames=SLIDE_FRAMES, ease=self.ease).value(frame)
        Progress(value, label=True).render(buf, rect)


class Breathing(Node):
    """A dot whose color goes back and forth between two theme colors."""

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, len("● breathing")), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        glow = blend("$primary", "$secondary", pulse(frame_now(buf, FPS), PULSE_FRAMES))
        Text("● breathing", style=f"bold {glow}").render(buf, rect)


class State(Model):
    plays: int = 0  # each restart plays the animations again (they are keyed by it)
    clock: TimerState = TimerState().start()


def label(text: str) -> Text:
    return Text(text, style="$muted", width=12)


def view(s: State, ctx: Ctx):
    rows = [row(label(name), Eased(ease, ("ease", name, s.plays), grow=1)) for name, ease in EASES]
    return col(
        *rows,
        row(label("pulse+blend"), Breathing()),
        row(label("typing"), Reveal(MESSAGE, key=("typing", s.plays))),
        row(label(""), Timer(s.clock, big=True, colors=("$primary", "$secondary"))),
        gap=1,
    )


update = Update()


@update.key(" ", "enter", help="restart")
def restart(s: State) -> State:
    return s.set(plays=s.plays + 1, clock=s.clock.reset().start())


PAGE = Page("Animations", "Visual", "Tween with easing, pulse, blend and big text", view, '''
tween = Tween(0, 1, frames=40, ease=ease_out).started()    # in update
tween.at(buf)          # in a widget: the value now; asks for the next frame by itself
blend("$primary", "$secondary", pulse(frame_now(buf, 30), 40))   # breathing color
Reveal("typed text")       Timer(m.clock, big=True, colors=("$primary", "$secondary"))
''', State(), update)
