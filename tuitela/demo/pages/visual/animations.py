"""Animations: Tween with easing, pulse, blend, typed text and BigText in a gradient."""

from __future__ import annotations

from .... import (
    BigText,
    Model,
    Progress,
    Text,
    Tween,
    Update,
    blend,
    bounce,
    col,
    ease_in,
    ease_in_out,
    ease_out,
    linear,
    pulse,
    row,
)
from ...page import Ctx, Page, Tick

EASES = (("linear", linear), ("ease_in", ease_in), ("ease_out", ease_out), ("ease_in_out", ease_in_out),
         ("bounce", bounce))
SLIDE_FRAMES = 40
PULSE_FRAMES = 40
MESSAGE = "Animations are just values that change every frame."


class State(Model):
    frame: int = 0  # frames since the animation (re)started


def label(text: str) -> Text:
    return Text(text, style="$muted", width=12)


def view(s: State, ctx: Ctx):
    rows = [row(label(name), Progress(Tween(0.0, 1.0, frames=SLIDE_FRAMES, ease=ease).value(s.frame), label=True,
                                      grow=1)) for name, ease in EASES]
    glow = blend("$primary", "$secondary", pulse(ctx.frame, PULSE_FRAMES))
    clock = f"{ctx.frame // 600 % 60:02d}:{ctx.frame // 10 % 60:02d}"
    return col(
        *rows,
        row(label("pulse+blend"), Text("● breathing", style=f"bold {glow}")),
        row(label("typing"), Text((MESSAGE[: s.frame // 2], "$fg"), ("▌", "$primary"))),
        row(label(""), BigText(clock, colors=("$primary", "$secondary"))),
        gap=1,
    )


update = Update()


@update.on(Tick)
def advance(s: State) -> State:
    return s.set(frame=s.frame + 1)


@update.key(" ", "enter", help="restart")
def restart(s: State) -> State:
    return s.set(frame=0)


PAGE = Page("Animations", "Visual", "Tween with easing, pulse, blend and big text", view, '''
t = Tween(0, 1, start=m.start, frames=40, ease=ease_out)     t.value(m.frame)
blend("$primary", "$secondary", pulse(m.frame, 40))          # breathing color
BigText("12:45", colors=("$primary", "$secondary"))
''', State(), update)
