"""Controls: Slider (f2 shows or hides its label), Tags and Breadcrumbs (f3 changes the separator). The page keys
are function keys: letters go into Tags while it has the focus."""

from __future__ import annotations

from .... import Breadcrumbs, Col, Model, Panel, Row, Slider, Tags, TagsState, Text, Update
from ...page import Page

PATH = ("home", "projects", "tuitela", "demo")
VOLUME_STEP = 5
BRIGHTNESS_STEP = 0.05
SEPARATORS = (" › ", " / ", " > ", " · ")  # " › " is the default


class State(Model):
    volume: float = 40
    brightness: float = 0.7
    tags: TagsState = TagsState(tags=("python", "tui"))
    crumb: int = len(PATH) - 1
    label: bool = True  # the value at the right of the volume slider
    separator: str = SEPARATORS[0]


def set_volume(s: State, value: float) -> State:
    return s.set(volume=value)


def set_brightness(s: State, value: float) -> State:
    return s.set(brightness=round(value, 2))


def go_to(s: State, index: int) -> State:
    return s.set(crumb=index)


def view(s: State):
    with Col(gap=1):
        with Panel(title=f"Slider (←/→ · pgup/pgdn · home/end · click) · label={s.label}  (f2: next)"):
            with Row():
                yield Text("volume", style="$muted", width=9)
                yield Slider(s.volume, step=VOLUME_STEP, label=s.label, on_change=set_volume, grow=1)
            with Row():
                yield Text("bright", style="$muted", width=9)
                yield Slider(s.brightness, minimum=0, maximum=1, step=BRIGHTNESS_STEP, on_change=set_brightness,
                             style="$warning", grow=1)
        with Panel(title="Tags (enter adds · ⌫ deletes · click × removes)"):
            yield Tags(s.tags)
        with Panel(title=f'Breadcrumbs(separator="{s.separator}")  (f3: next)'):
            yield Breadcrumbs(PATH[: s.crumb + 1], on_pick=go_to, separator=s.separator)
            yield Text("")
            yield Text(f"click a part, or ←/→ and enter (now: {PATH[s.crumb]})", style="$muted")


update = Update()


@update.key("r", help="reset path")
def reset_path(s: State) -> State:
    return s.set(crumb=len(PATH) - 1)


@update.key("f2", help="slider label")
def toggle_label(s: State) -> State:
    return s.set(label=not s.label)


@update.key("f3", help="separator")
def next_separator(s: State) -> State:
    return s.set(separator=SEPARATORS[(SEPARATORS.index(s.separator) + 1) % len(SEPARATORS)])


PAGE = Page("Controls", "Input", "Slider, Tags and Breadcrumbs", view, '''
Slider(m.volume, step=5, on_change=set_volume)   # set_volume(m, value); label=False
Tags(m.tags)                                  # TagsState: typing, enter, ⌫, clicks
Breadcrumbs(("home", "docs"), on_pick=go_to, separator=" / ")   # go_to(m, index)
''', State(), update)
