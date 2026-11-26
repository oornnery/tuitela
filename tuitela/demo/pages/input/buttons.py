"""Buttons: the five variants, plain (brackets; only the focused one is filled) and solid (always a block of
color), sizes and styles, one handler for many buttons with `value=`, Checkbox (plain and solid) and Switch, a
Clickable (any node as a click target) and a link (a Button with `link=`: focusable, opened by the terminal)."""

from __future__ import annotations

from .... import Button, Checkbox, Clickable, Col, Model, Panel, Row, Switch, Text, Update, remove_at
from ....render.options import Variant
from ...page import Page

VARIANTS: tuple[Variant, ...] = ("default", "primary", "success", "warning", "error")
FRUITS = ("apple", "banana", "grape")
WIDE = 16  # columns of the button with a fixed width
NAME_WIDTH = 10
DOCS = "https://pypi.org/project/tuitela/"


class State(Model):
    last: str = "nothing yet"
    presses: int = 0
    fruits: tuple[str, ...] = FRUITS
    agree: bool = False
    notify: bool = True


def pressed(s: State, name: str) -> State:
    return s.set(last=name, presses=s.presses + 1)


def remove(s: State, i: int) -> State:
    return s.set(fruits=remove_at(s.fruits, i), last=f"removed {s.fruits[i]}")


def set_agree(s: State, checked: bool) -> State:
    return s.set(agree=checked)


def set_notify(s: State, on: bool) -> State:
    return s.set(notify=on)


def waved(s: State) -> State:
    return s.set(last="the hand (a Clickable)")


update = Update()


@update.key("r", help="restore the list")
def restore(s: State) -> State:
    return s.set(fruits=FRUITS, last="restored the list")


def solid(s: State):
    with Panel(title="solid=True (a block of color; the focused one is lighter)"), Row(gap=2):
        for variant in VARIANTS:
            yield Button(variant.capitalize(), variant=variant, solid=True, on_click=pressed,
                         value=f"solid {variant}", key=("solid", variant))


def sizes(s: State):
    with Panel(title="width=, grow= and style="), Row(gap=2):
        yield Button("natural", on_click=pressed, value="natural")
        yield Button(f"width={WIDE}", width=WIDE, on_click=pressed, value="wide")
        yield Button("italic", style="italic", on_click=pressed, value="italic")
        yield Button("grow=1", grow=1, on_click=pressed, value="growing")


def fruit_rows(s: State):
    with Panel(title="value=: one handler, many buttons", grow=1):
        for i, fruit in enumerate(s.fruits):
            with Row():
                yield Text(fruit, width=NAME_WIDTH)
                yield Button("Remove", variant="error", on_click=remove, value=i, key=("remove", i))
        if not s.fruits:
            yield Row(Button("Restore (r)", variant="primary", on_click=restore))


def toggles(s: State):
    with Panel(title="Checkbox, Switch, Clickable and a link", grow=1):
        with Row(gap=3):
            yield Checkbox(s.agree, "I accept the terms", on_change=set_agree, key="agree")
            yield Checkbox(s.agree, "solid=True", on_change=set_agree, solid=True, key="agree-solid")
        yield Switch(s.notify, "notifications", on_change=set_notify, key="notify")
        yield Clickable(Text("✋ a Clickable: any node, never focused", style="$secondary"), on_click=waved,
                        tip="click it: the focus stays where it was", key="hand")
        yield Button("tuitela on PyPI (a link)", link=DOCS, on_click=pressed, value="the link", key="link")


def view(s: State):
    with Col(gap=1):
        with Panel(title="variant= (only the focused button is filled)"), Row(gap=2):
            for variant in VARIANTS:
                yield Button(variant.capitalize(), variant=variant, on_click=pressed, value=variant)
        yield from solid(s)
        yield from sizes(s)
        with Row(gap=1):
            yield from fruit_rows(s)
            yield from toggles(s)
        yield Text(f"last: {s.last} · presses: {s.presses} · tab moves, enter, space or a click presses",
                   style="$muted")


PAGE = Page("Buttons", "Input", "Button variants, sizes, value= and links; Checkbox, Switch, Clickable", view, '''
Button("Save", variant="primary", on_click=save)    # save(m): click, enter or space
Button("Save", variant="primary", solid=True)       # a block of color, no brackets
Button("Delete", variant="error", on_click=remove, value=i)     # remove(m, i)
Button("Wide", width=16)   Button("Fills", grow=1)   Button("Quiet", style="italic")
Checkbox(m.agree, "I accept", on_change=set_agree)     # solid=True: a filled box
Switch(m.sound, "sound", on_change=set_sound)        # plain values: a callback each
Clickable(Text("✕"), on_click=clear, tip="clear")     # any node as a click target
Button("docs", link="https://tuitela.dev", on_click=opened)  # a link, focusable
''', State(), update)
