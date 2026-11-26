"""Sub-models: `update.mount(path, sub_update)` sends keys to a part of the model, and `Scope(child, path)` makes the
widgets inside it work on that part. Two note pads share one view and one handler; the player has its own keys."""

from __future__ import annotations

from .... import Button, Col, Field, Input, Model, Panel, Progress, Row, Scope, Switch, Text, Update, clamp, fx
from ...page import Page

MAX_VOLUME = 10
KEPT = 4  # notes a pad shows
LABEL_WIDTH = 10


class Player(Model):
    volume: int = 5
    muted: bool = False


class Pad(Model):
    draft: Field = Field()
    sent: tuple[str, ...] = ()


class State(Model):
    player: Player = Player()
    left: Pad = Pad()
    right: Pad = Pad()


player = Update()  # works on a Player: mounted below at "player"


@player.key("pgup", help="louder", unless="muted")
def louder(p: Player) -> Player:
    return p.set(volume=clamp(p.volume + 1, 0, MAX_VOLUME))


@player.key("pgdn", help="quieter", unless="muted")
def quieter(p: Player) -> Player:
    return p.set(volume=clamp(p.volume - 1, 0, MAX_VOLUME))


@player.key("m", help="mute")
def mute(p: Player) -> Player:
    return p.set(muted=not p.muted)


def set_muted(p: Player, muted: bool) -> Player:
    return p.set(muted=muted)


update = Update()
update.mount("player", player)


def send(p: Pad, text: str):
    """Works on a Pad, whichever it is: the Scope around the field says which."""
    return p.set(sent=(*p.sent, text)[-KEPT:], draft=Field()), fx.focus("draft")


def controls(p: Player):
    with Row(gap=2):
        yield Text("muted" if p.muted else f"volume {p.volume}", width=LABEL_WIDTH)
        yield Progress(0 if p.muted else p.volume / MAX_VOLUME, grow=1)
        yield Button("−", on_click=quieter)
        yield Button("+", on_click=louder)
        yield Switch(p.muted, "mute (m)", on_change=set_muted)


def pad(p: Pad, name: str):
    with Panel(title=f"{name} · {len(p.sent)} sent", grow=1):
        yield Input(p.draft, placeholder=f"write in the {name} pad", on_submit=send)
        for text in p.sent:
            yield Text(f"· {text}", style="$muted")


def view(s: State):
    with Col(gap=1):
        with Panel(title='update.mount("player", player) and Scope(controls(m.player), "player")'):
            yield Scope(controls(s.player), "player")
        with Row(gap=1):
            yield Scope(pad(s.left, "left"), "left", grow=1)
            yield Scope(pad(s.right, "right"), "right", grow=1)
        yield Text("one view and one handler serve both pads: each works on its own sub-model", style="$muted")


PAGE = Page("Sub-models", "App", "update.mount and Scope: parts of the model with their own update and view", view, '''
player = Update()                       # handlers get a Player, not the whole model
@player.key("pgup", help="louder", unless="muted")
def louder(p): return p.set(volume=p.volume + 1)
update.mount("player", player)        # its keys, timers and footer hints on m.player
Scope(pad(m.left), "left")              # the widgets inside work on m.left
def send(p, text): return p.set(sent=(*p.sent, text))     # p is a Pad, not the model
''', State(), update)
