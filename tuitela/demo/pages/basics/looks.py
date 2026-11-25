"""Looks: the widgets that have two. On each row the plain one and, beside it, the same widget with `solid=True`
(blocks of color): Button, Checkbox, Switch, RadioGroup, Slider, Stepper, Tabs, Header and Footer. `set_solid(True)`
makes the blocks the default of every widget, the buttons of the dialogs included."""

from __future__ import annotations

from .... import (
    Button,
    Checkbox,
    Col,
    Footer,
    Header,
    Model,
    Panel,
    RadioGroup,
    Row,
    Slider,
    Stepper,
    Switch,
    Tabs,
    Text,
    Update,
    confirm,
    default_solid,
    set_solid,
)
from ...page import Page

SIZES = ("small", "large")
STEPS = ("Account", "Profile", "Review")
TABS = ("One", "Two", "Three")
KEYS = (("s", "solid"), ("a", "ask"))
LABEL_WIDTH = 11
SLIDER_WIDTH = 22


class State(Model):
    on: bool = True
    size: str = SIZES[0]
    volume: float = 40
    step: int = 1
    tab: int = 0
    solid: bool = False  # what set_solid was last given: the default look of the page


def set_on(s: State, on: bool) -> State:
    return s.set(on=on)


def set_size(s: State, size: str) -> State:
    return s.set(size=size)


def set_volume(s: State, volume: float) -> State:
    return s.set(volume=volume)


def set_step(s: State, step: int) -> State:
    return s.set(step=step)


def set_tab(s: State, tab: int) -> State:
    return s.set(tab=tab)


def pressed(s: State) -> State:
    return s.set(on=not s.on)


update = Update()


@update.key("s", help="solid by default")
def toggle_default(s: State) -> State:
    set_solid(not default_solid())  # a global of the library, like the theme: every frame after this uses it
    return s.set(solid=default_solid())


@update.key("a", help="ask")
def ask(s: State):
    return s, confirm("The buttons of a dialog follow set_solid too.", title="Confirm")


def label(text: str) -> Text:
    return Text(text, style="$muted", width=LABEL_WIDTH)


def pair(solid: bool, s: State):
    """One column of the page: every widget in one of its two looks."""
    with Panel(title="solid=True" if solid else "solid=False", grow=1):
        yield Header("app", "3 tasks", right="v1.2", solid=solid)
        yield Row(label("Button"), Button("Save", variant="primary", on_click=pressed, solid=solid), Text(" "),
                  Button("Cancel", on_click=pressed, solid=solid))
        yield Row(label("Checkbox"), Checkbox(s.on, "sound", on_change=set_on, solid=solid))
        yield Row(label("Switch"), Switch(s.on, "sound", on_change=set_on, solid=solid))
        yield Row(label("RadioGroup"), RadioGroup(SIZES, s.size, on_change=set_size, solid=solid))
        yield Row(label("Slider"), Slider(s.volume, on_change=set_volume, solid=solid, width=SLIDER_WIDTH))
        yield Row(label("Stepper"), Stepper(STEPS, s.step, on_change=set_step, solid=solid))
        yield Tabs(TABS, s.tab, on_change=set_tab, solid=solid)
        yield Footer(KEYS, "v1.2", solid=solid)


def view(s: State):
    with Col(gap=1):
        with Row(gap=1):
            yield from pair(False, s)
            yield from pair(True, s)
        with Row(gap=2):
            yield Text(f"set_solid({s.solid}): the look of a widget that does not say", style="$muted")
            yield Button("Ask", on_click=ask, key="ask")
            yield Switch(s.solid, "solid by default (s)", on_change=set_default, key="default")


def set_default(s: State, on: bool) -> State:
    set_solid(on)
    return s.set(solid=on)


PAGE = Page("Looks", "Basics", "the widgets with two looks, plain and solid=True, and set_solid for all of them", view,
            '''
Button("Save", solid=True)     Checkbox(m.on, "sound", solid=True)
Switch(m.on, solid=True)       Slider(m.volume, solid=True)      # ON · █████░░░ 40
RadioGroup(SIZES, m.size, solid=True)
Stepper(STEPS, m.step, solid=True)     Tabs(labels, m.tab, solid=True)
Header("app", "3 tasks", solid=True)   Footer(solid=True)    # bars from edge to edge
set_solid(True)        # the default of every widget that does not say; dialogs too
''', State(), update)
