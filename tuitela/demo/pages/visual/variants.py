"""Effect variants: one ambient effect (Rain, Snow or Fireworks) whose color and density change live with a key, a
Logo in two colors at a fixed scale, a Reveal with no cursor, one that decodes from its own seed, and a Shimmer in
other colors. Enter plays them again."""

from __future__ import annotations

from .... import Col, Logo, Model, Panel, Row, Shimmer, Text, Update
from ....widgets.effects.ambient import Fireworks, Rain, Snow
from ....widgets.effects.reveal import Reveal
from ...page import Page

EFFECT_ROWS = 7
LOGO_WIDTH = 34
WORDS = "typed with no cursor"
SECRET = "decoded from seed 7"  # noqa: S105 - text the effect reveals, not a credential
SEED = 7
AMBIENTS = {"Rain": Rain, "Snow": Snow, "Fireworks": Fireworks}
NAMES = tuple(AMBIENTS)
COLORS = ("$primary", "$secondary", "$success", "$warning")  # Fireworks burst in every theme color instead
DENSITIES = (0.3, 0.6, 1.0)  # the share of columns, cells or launches with something in them; 1 is the most


class State(Model):
    plays: int = 0  # each restart plays the logo and the reveals again (they are keyed by it)
    effect: str = NAMES[0]
    color: str = COLORS[0]
    density: float = DENSITIES[-1]


update = Update()


@update.key("enter", " ", help="play again")
def restart(s: State) -> State:
    return s.set(plays=s.plays + 1)


@update.key("e", help="next effect")
def next_effect(s: State) -> State:
    return s.set(effect=NAMES[(NAMES.index(s.effect) + 1) % len(NAMES)])


@update.key("c", help="next color")
def next_color(s: State) -> State:
    return s.set(color=COLORS[(COLORS.index(s.color) + 1) % len(COLORS)])


@update.key("d", help="next density")
def next_density(s: State) -> State:
    return s.set(density=DENSITIES[(DENSITIES.index(s.density) + 1) % len(DENSITIES)])


def view(s: State):
    color = "" if s.effect == "Fireworks" else f'color="{s.color}", '
    title = f"{s.effect}({color}density={s.density})"
    with Col(gap=1):
        with Panel(title=title, subtitle="e effect · c color · d density", padding=0, height=EFFECT_ROWS):
            yield AMBIENTS[s.effect](color=s.color, density=s.density, grow=1)
        with Row(gap=1):
            with Panel(title="Logo", subtitle="colors=, scale=1", width=LOGO_WIDTH):
                yield Logo("hi tui", colors=("$error", "$warning"), scale=1, key=("logo", s.plays))
            with Panel(title="Reveal and Shimmer", subtitle="cursor=False · seed=7 · base=, glow=", grow=1):
                yield Reveal(WORDS, cursor=False, key=("typed", s.plays))
                yield Reveal(SECRET, decode=True, seed=SEED, style="$success", key=("secret", s.plays))
                yield Shimmer("a shimmer in other colors", base="$primary", glow="$warning")
        yield Text("enter plays the logo and the reveals again", style="$muted")


PAGE = Page("Effect variants", "Visual", "colors and densities of Rain, Snow and Fireworks; Logo colors and scale; "
            "Reveal and Shimmer options", view, '''
Rain(color="$primary", density=1.0)     Snow(color="$secondary", density=0.8)
Fireworks(density=1.0)                  # more bursts at a time (0 to 1)
Logo("hi tui", colors=("$error", "$warning"), scale=1)     # scale: cells per pixel
Reveal("typed", cursor=False)           Reveal("decoded", decode=True, seed=7)
Shimmer("loading…", base="$primary", glow="$warning")
''', State(), update)
