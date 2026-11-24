"""Effects: a pixel logo, text reveal and decode, matrix rain, snow and fireworks, each behind a card."""

from __future__ import annotations

from .... import Click, Logo, Model, Panel, Tabs, Text, Update, center, col
from ....widgets.fx import Fireworks, Rain, Reveal, Snow
from ...page import Ctx, Page, Tick

SECTIONS = ("Reveal", "Rain", "Snow", "Fireworks", "Logo")
BACKGROUNDS = {"Rain": Rain, "Snow": Snow, "Fireworks": Fireworks}
NOTES = {"Rain": "falling code", "Snow": "three depths", "Fireworks": "bursts in theme colors"}
CARD_WIDTH = 36
TITLE = "tuitela effects"
SECRET = "ACCESS GRANTED"


class State(Model):
    section: int = 0
    frame: int = 0  # frames since the section opened (the reveal restarts)


def section(s: State, ctx: Ctx):
    name = SECTIONS[s.section]
    if name == "Logo":
        return col(Logo("tuitela", s.frame, subtitle="your own splash screen", rain=True, grow=1),
                   Text("enter restarts · Logo(text, frame, subtitle=, rain=, colors=, scale=)", style="$muted"))
    if name == "Reveal":
        return col(Reveal(TITLE, s.frame, speed=2, style="bold"),
                   Reveal(SECRET, s.frame, decode=True, style="bold $success"),
                   Text("enter restarts", style="$muted"), gap=1)
    card = Panel(Text(f"{name}(frame)"), Text(NOTES[name], style="$muted"), title="on top", style="on $surface",
                 width=CARD_WIDTH)
    return BACKGROUNDS[name](ctx.frame, content=center(card), grow=1)


def view(s: State, ctx: Ctx):
    return col(Tabs(SECTIONS, s.section, id="effect"), section(s, ctx), gap=1)


update = Update()


@update.on(Tick)
def advance(s: State) -> State:
    return s.set(frame=s.frame + 1)


@update.key("tab", "shift+tab", help="next effect")
def next_section(s: State, key) -> State:
    return s.set(section=(s.section + (-1 if key.name == "shift+tab" else 1)) % len(SECTIONS), frame=0)


@update.on(Click, target=("effect", int))
def click_section(s: State, msg: Click) -> State:
    return s.set(section=msg.target[1], frame=0)


@update.key("enter", " ", help="restart")
def restart(s: State) -> State:
    return s.set(frame=0)


PAGE = Page("Effects", "Visual", "Pixel logo, text reveal, matrix rain, snow and fireworks", view, '''
Logo("myapp", m.frame, subtitle="v1.0", rain=True)     # Logo.done(frame): finished?
Reveal("Hello", m.frame)         Reveal("ACCESS GRANTED", m.frame, decode=True)
Rain(m.frame)   Snow(m.frame)   Fireworks(m.frame)      # a function of the frame
Snow(m.frame, content=Panel(card))          # or layers(Snow(m.frame), card)
''', State(), update)
