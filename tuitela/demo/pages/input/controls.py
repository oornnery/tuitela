"""Controls: Slider, Tags and Breadcrumbs."""

from __future__ import annotations

from .... import Breadcrumbs, Col, Model, Panel, Row, Slider, Tags, TagsState, Text, Update
from ...page import Page

PATH = ("home", "projects", "tuitela", "demo")
VOLUME_STEP = 5
BRIGHTNESS_STEP = 0.05


class State(Model):
    volume: float = 40
    brightness: float = 0.7
    tags: TagsState = TagsState(tags=("python", "tui"))
    crumb: int = len(PATH) - 1


def set_volume(s: State, value: float) -> State:
    return s.set(volume=value)


def set_brightness(s: State, value: float) -> State:
    return s.set(brightness=round(value, 2))


def go_to(s: State, index: int) -> State:
    return s.set(crumb=index)


def view(s: State):
    with Col(gap=1):
        with Panel(title="Slider (←/→ · pgup/pgdn · home/end · click)"):
            with Row():
                yield Text("volume", style="$muted", width=9)
                yield Slider(s.volume, step=VOLUME_STEP, on_change=set_volume, grow=1)
            with Row():
                yield Text("bright", style="$muted", width=9)
                yield Slider(s.brightness, minimum=0, maximum=1, step=BRIGHTNESS_STEP, on_change=set_brightness,
                             style="$warning", grow=1)
            with Row():
                yield Text("no label", style="$muted", width=9)
                yield Slider(s.volume, step=VOLUME_STEP, label=False, on_change=set_volume, style="$success", grow=1)
        with Panel(title="Tags (enter adds · ⌫ deletes · click × removes)"):
            yield Tags(s.tags)
        with Panel(title="Breadcrumbs"):
            yield Breadcrumbs(PATH[: s.crumb + 1], on_pick=go_to)
            yield Breadcrumbs(PATH[: s.crumb + 1], on_pick=go_to, separator=" / ")
            yield Text("")
            yield Text(f"click a part, or ←/→ and enter (now: {PATH[s.crumb]})", style="$muted")


update = Update()


@update.key("r", help="reset path")
def reset_path(s: State) -> State:
    return s.set(crumb=len(PATH) - 1)


PAGE = Page("Controls", "Input", "Slider, Tags and Breadcrumbs", view, '''
Slider(m.volume, step=5, on_change=set_volume)   # set_volume(m, value); label=False
Tags(m.tags)                                  # TagsState: typing, enter, ⌫, clicks
Breadcrumbs(("home", "docs"), on_pick=go_to, separator=" / ")   # go_to(m, index)
''', State(), update)
