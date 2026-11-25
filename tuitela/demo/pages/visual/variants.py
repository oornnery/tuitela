"""Effect variants: Rain, Snow and Fireworks in other colors and densities, a Logo in two colors at a fixed scale,
a Reveal with no cursor, one that decodes from its own seed, and a Shimmer in other colors. Enter plays them again."""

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
HEAVY_RAIN, HEAVY_SNOW, MANY_BURSTS = 1.0, 0.8, 1.0  # the defaults are 0.6, 0.3 and 0.8; 1 is the most


class State(Model):
    plays: int = 0  # each restart plays the logo and the reveals again (they are keyed by it)


update = Update()


@update.key("enter", " ", help="play again")
def restart(s: State) -> State:
    return s.set(plays=s.plays + 1)


def weather():
    with Row(gap=1, height=EFFECT_ROWS):
        with Panel(title="Rain", subtitle="color=, density=1.0", padding=0, grow=1):
            yield Rain(color="$primary", density=HEAVY_RAIN, grow=1)
        with Panel(title="Snow", subtitle="color=, density=0.8", padding=0, grow=1):
            yield Snow(color="$secondary", density=HEAVY_SNOW, grow=1)
        with Panel(title="Fireworks", subtitle="density=1.0", padding=0, grow=1):
            yield Fireworks(density=MANY_BURSTS, grow=1)


def view(s: State):
    with Col(gap=1):
        yield from weather()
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
