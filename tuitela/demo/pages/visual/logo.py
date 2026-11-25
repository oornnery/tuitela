"""Logo: big pixel letters that appear pixel by pixel, in the wide or small font, with a subtitle and rain."""

from __future__ import annotations

from .... import Col, Logo, Model, Panel, RadioGroup, Row, Slider, Switch, Text, Update
from ....render.font import FONTS
from ...page import Page

SUBTITLE = "your own splash screen"
REVEAL_FRAMES = (8, 60)  # how fast the pixels come in: slider limits
HOLD = 1.0  # seconds the whole logo stays before on_done


class State(Model):
    font: str = "wide"
    subtitle: bool = True
    rain: bool = True
    reveal: float = 28
    plays: int = 0  # each restart plays the logo again (it is keyed by it)
    shown: int = 0  # times on_done was called


def set_font(s: State, font: str) -> State:
    return s.set(font=font, plays=s.plays + 1)


def set_subtitle(s: State, on: bool) -> State:
    return s.set(subtitle=on, plays=s.plays + 1)


def set_rain(s: State, on: bool) -> State:
    return s.set(rain=on)


def set_reveal(s: State, frames: float) -> State:
    return s.set(reveal=frames, plays=s.plays + 1)


def finished(s: State) -> State:
    return s.set(shown=s.shown + 1)


def view(s: State):
    with Col(gap=1, grow=1):
        with Panel(title="Logo", grow=1):
            yield Logo("tuitela", subtitle=SUBTITLE if s.subtitle else "", rain=s.rain, font=FONTS[s.font],
                       reveal=int(s.reveal), hold=HOLD, on_done=finished, key=("logo", s.plays), grow=1)
        with Row(gap=4):
            yield RadioGroup(tuple(FONTS), s.font, on_change=set_font)
            with Col():
                yield Switch(s.subtitle, "subtitle", on_change=set_subtitle)
                yield Switch(s.rain, "rain", on_change=set_rain)
            with Col():
                yield Text("reveal (frames)", style="$muted")
                yield Slider(s.reveal, minimum=REVEAL_FRAMES[0], maximum=REVEAL_FRAMES[1], on_change=set_reveal,
                             width=30)
        yield Text(f"on_done called {s.shown} time(s), {HOLD:.0f}s after the logo is whole · enter restarts",
                   style="$muted")


update = Update()


@update.key("enter", help="restart")
def restart(s: State) -> State:
    return s.set(plays=s.plays + 1)


PAGE = Page("Logo", "Visual", "Pixel logo: wide and small fonts, subtitle, rain and reveal speed", view, '''
Logo("myapp", subtitle="v1.0", rain=True)        # plays by itself on the App's clock
Logo("myapp", font=SMALL, reveal=12)    # tuitela.render.font: WIDE, SMALL
Logo("myapp", hold=1.5, on_done=enter)           # a splash screen: enter(m) once read
''', State(), update)
