"""Controls: Slider, Tags and Breadcrumbs."""

from __future__ import annotations

from .... import Breadcrumbs, Model, Panel, Slider, Tags, TagsState, Text, Update, col, row
from ...page import Ctx, Page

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


def view(s: State, ctx: Ctx):
    return col(
        Panel(row(Text("volume", style="$muted", width=9),
                  Slider(s.volume, step=VOLUME_STEP, on_change=set_volume, grow=1)),
              row(Text("bright", style="$muted", width=9),
                  Slider(s.brightness, minimum=0, maximum=1, step=BRIGHTNESS_STEP, on_change=set_brightness,
                         style="$warning", grow=1)),
              title="Slider (←/→ · pgup/pgdn · home/end · click)"),
        Panel(Tags(s.tags), title="Tags (enter adds · ⌫ deletes · click × removes)"),
        Panel(Breadcrumbs(PATH[: s.crumb + 1], on_pick=go_to), Text(""),
              Text(f"click a part, or ←/→ and enter (now: {PATH[s.crumb]})", style="$muted"),
              title="Breadcrumbs"),
        gap=1,
    )


update = Update()


@update.key("r", help="reset path")
def reset_path(s: State) -> State:
    return s.set(crumb=len(PATH) - 1)


PAGE = Page("Controls", "Input", "Slider, Tags and Breadcrumbs", view, '''
Slider(m.volume, step=5, on_change=set_volume)      # set_volume(m, value)
Tags(m.tags)                                  # TagsState: typing, enter, ⌫, clicks
Breadcrumbs(("home", "docs", "guide"), on_pick=go_to)   # go_to(m, index)
''', State(), update)
