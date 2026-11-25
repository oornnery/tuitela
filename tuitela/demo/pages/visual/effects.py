"""Effects: text reveal and decode, matrix rain, snow and fireworks, each behind a card; all play by themselves."""

from __future__ import annotations

from .... import Center, Col, Model, Panel, Tabs, Text, Update
from ....widgets.effects.ambient import Fireworks, Rain, Snow
from ....widgets.effects.reveal import Reveal
from ...page import Page

SECTIONS = ("Reveal", "Rain", "Snow", "Fireworks")
BACKGROUNDS = {"Rain": Rain, "Snow": Snow, "Fireworks": Fireworks}
NOTES = {"Rain": "falling code", "Snow": "three depths", "Fireworks": "bursts in theme colors"}
CARD_WIDTH = 36
TITLE = "tuitela effects"
SECRET = "ACCESS GRANTED"  # noqa: S105 - text the effect reveals, not a credential


class State(Model):
    section: int = 0
    plays: int = 0  # each restart plays the reveal again (it is keyed by it)


def section(s: State):
    name = SECTIONS[s.section]
    if name == "Reveal":
        with Col(gap=1):
            yield Reveal(TITLE, speed=2, style="bold", key=("title", s.plays))
            yield Reveal(SECRET, decode=True, style="bold $success", key=("secret", s.plays))
            yield Text("enter restarts", style="$muted")
        return
    card = Panel(Text(f"{name}(content=card)"), Text(NOTES[name], style="$muted"), title="on top",
                 style="on $surface", width=CARD_WIDTH)
    yield BACKGROUNDS[name](content=Center(card), grow=1)


def set_section(s: State, index: int) -> State:
    return s.set(section=index)


def view(s: State):
    with Col(gap=1):
        yield Tabs(SECTIONS, s.section, on_change=set_section)
        yield from section(s)


update = Update()


@update.key("enter", " ", help="restart")
def restart(s: State) -> State:
    return s.set(plays=s.plays + 1)


PAGE = Page("Effects", "Visual", "Text reveal, matrix rain, snow and fireworks", view, '''
Reveal("Hello", speed=2)        Reveal("ACCESS GRANTED", decode=True, on_done=unlock)
Rain()   Snow()   Fireworks()               # play by themselves on the App's clock
Snow(content=Panel(card))                   # or Layers(Snow(), card)
''', State(), update)
