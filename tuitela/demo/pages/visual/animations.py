"""Animations: a Tween whose easing changes with a key (and plays again), a Spring, pulse, blend, typed text and
BigText in a gradient, all on the App's clock."""

from __future__ import annotations

from collections.abc import Hashable
from typing import get_args

from .... import Col, Model, Progress, Row, Spring, Text, Timer, TimerState, Tween, Update, blend, pulse
from ....render.anim import again, elapsed
from ....render.options import Ease
from ....widget import Buffer, Node, Rect, frame_now
from ....widgets.effects.reveal import Reveal
from ...page import Page

EASES: tuple[Ease, ...] = get_args(Ease)
FPS = 30
SLIDE_FRAMES = 40
PULSE_FRAMES = 40
MESSAGE = "Animations are just values that change every frame."
BOUNCY = 10  # spring damping: low enough to overshoot and bounce
LABEL_WIDTH = 16


class Eased(Node):
    """A bar that fills with a Tween from the moment it is shown (`key`: a new key plays it again)."""

    __slots__ = ("ease", "key")

    def __init__(self, ease: Ease, key: Hashable, **layout) -> None:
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


class Sprung(Node):
    """A dot carried by a Spring from one end to the other (its value goes from 0 to 1, overshooting)."""

    __slots__ = ("spring",)

    def __init__(self, spring: Spring, **layout) -> None:
        super().__init__(**layout)
        self.spring = spring

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        x = round(self.spring.at(buf) * (rect.w - 1))
        Text("·" * rect.w, style="$border").render(buf, rect)
        Text("●", style="bold $primary").render(buf, Rect(rect.x + max(0, min(rect.w - 1, x)), rect.y, 1, 1))


class State(Model):
    plays: int = 0  # each restart plays the animations again (they are keyed by it)
    spring: Spring = Spring(damping=BOUNCY)
    clock: TimerState = TimerState().start()
    ease: Ease = "out"


def label(text: str) -> Text:
    return Text(text, style="$muted", width=LABEL_WIDTH)


def view(s: State):
    with Col(gap=1):
        yield Row(label(f'ease="{s.ease}"'), Eased(s.ease, ("ease", s.ease, s.plays), grow=1))
        yield Text("e: next easing (it plays again) · space or enter: restart everything", style="$muted")
        yield Row(label("spring"), Sprung(s.spring, grow=1))
        yield Row(label("pulse+blend"), Breathing())
        yield Row(label("typing"), Reveal(MESSAGE, key=("typing", s.plays)))
        yield Row(label(""), Timer(s.clock, big=True, colors=("$primary", "$secondary")))


update = Update()


@update.key(" ", "enter", help="restart")
def restart(s: State) -> State:
    return s.set(plays=s.plays + 1, clock=s.clock.reset().start(), spring=s.spring.to(1 - s.spring.target))


@update.key("e", help="next easing")
def next_ease(s: State) -> State:
    return s.set(ease=EASES[(EASES.index(s.ease) + 1) % len(EASES)])


PAGE = Page("Animations", "Visual", "Tween with easing, Spring, pulse, blend and big text", view, '''
tween = Tween(0, 1, frames=40, ease="out").started()       # in update
tween.at(buf)          # in a widget: the value now; asks for the next frame by itself
spring = m.spring.to(1)    # in update: follows 1 with spring physics; spring.at(buf)
blend("$primary", "$secondary", pulse(frame_now(buf, 30), 40))   # breathing color
Reveal("typed text")       Timer(m.clock, big=True, colors=("$primary", "$secondary"))
''', State(), update)
