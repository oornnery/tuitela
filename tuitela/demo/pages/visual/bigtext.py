"""BigText: block letters for numbers and short words, in one style or a gradient per column."""

from __future__ import annotations

from .... import BigText, Col, Field, Input, Model, Panel, RadioGroup, Row, Text
from ...page import Page

LOOKS = ("$primary", "$success", "gradient")
GRADIENT = ("$primary", "$secondary", "$warning")
MAX_LENGTH = 16


class State(Model):
    text: Field = Field("12:45", max_length=MAX_LENGTH)
    look: str = LOOKS[0]


def set_look(s: State, look: str) -> State:
    return s.set(look=look)


def view(s: State):
    words = s.text.value or " "
    with Col(gap=1, grow=1):
        with Panel(title="BigText", grow=1):
            yield BigText(words, colors=GRADIENT) if s.look == "gradient" else BigText(words, style=s.look)
        with Row(gap=1):
            with Panel(title="text", grow=1):
                yield Input(s.text, placeholder="digits, letters, : . - %")
            with Panel(title="look", width=20):
                yield RadioGroup(LOOKS, s.look, on_change=set_look)
        yield Text("digits, unaccented letters and : . - %; other characters show as blanks", style="$muted")


PAGE = Page("BigText", "Visual", "block letters in one style or a gradient per column", view, '''
BigText("12:45")                                 # style="$primary" by default
BigText("done", style="$success")
BigText("42%", colors=("$primary", "$secondary", "$warning"))   # gradient per column
''', State())
