"""BigText: block letters for numbers and short words, in one style or a gradient per column."""

from __future__ import annotations

from .... import BigText, Field, Input, Model, Panel, RadioGroup, Text, col, row
from ...page import Ctx, Page

LOOKS = ("$primary", "$success", "gradient")
GRADIENT = ("$primary", "$secondary", "$warning")
MAX_LENGTH = 16


class State(Model):
    text: Field = Field("12:45", max_length=MAX_LENGTH)
    look: str = LOOKS[0]


def set_look(s: State, look: str) -> State:
    return s.set(look=look)


def view(s: State, ctx: Ctx):
    words = s.text.value or " "
    big = BigText(words, colors=GRADIENT) if s.look == "gradient" else BigText(words, style=s.look)
    return col(
        Panel(big, title="BigText", grow=1),
        row(Panel(Input(s.text, placeholder="digits, letters, : . - %"), title="text", grow=1),
            Panel(RadioGroup(LOOKS, s.look, on_change=set_look), title="look", width=20), gap=1),
        Text("digits, unaccented letters and : . - %; other characters show as blanks", style="$muted"),
        gap=1,
        grow=1,
    )


PAGE = Page("BigText", "Visual", "block letters in one style or a gradient per column", view, '''
BigText("12:45")                                 # style="$primary" by default
BigText("done", style="$success")
BigText("42%", colors=("$primary", "$secondary", "$warning"))   # gradient per column
''', State())
