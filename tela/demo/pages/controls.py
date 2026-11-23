"""Controls: Slider, Tags and Breadcrumbs."""

from __future__ import annotations

from ... import Breadcrumbs, Click, Key, Model, Panel, Slider, Tags, TagsState, Text, Update, col, row, slide
from ..page import Ctx, Page

PATH = ("home", "projects", "tela", "demo")
FOCUS = ("volume", "brightness", "tags")


class State(Model):
    volume: float = 40
    brightness: float = 0.7
    tags: TagsState = TagsState(tags=("python", "tui"))
    sel: int = 0
    crumb: int = len(PATH) - 1


def view(s: State, ctx: Ctx):
    def on(i: int) -> bool:
        return ctx.focused and s.sel == i

    return col(
        Panel(row(Text("volume", style="$muted", width=9), Slider(s.volume, focused=on(0), id="volume", grow=1)),
              row(Text("bright", style="$muted", width=9),
                  Slider(s.brightness, minimum=0, maximum=1, focused=on(1), style="$warning", id="brightness",
                         grow=1)),
              title="Slider (←/→ or click)", focused=on(0) or on(1)),
        Panel(Tags(s.tags, focused=on(2), id="tags"), title="Tags (enter adds · ⌫ deletes · click × removes)",
              focused=on(2)),
        Panel(Breadcrumbs(PATH[: s.crumb + 1], id="crumbs"), Text(""),
              Text(f"click a part to go back to it (now: {PATH[s.crumb]})", style="$muted"),
              title="Breadcrumbs"),
        gap=1,
    )


update = Update()


@update.key("tab", help="next control")
def next_control(s: State) -> State:
    return s.set(sel=(s.sel + 1) % len(FOCUS))


@update.on(Key, when=lambda s: s.sel == 0)
def volume_keys(s: State, key: Key):
    value = slide(s.volume, key, step=5)
    return s.set(volume=value) if value != s.volume else None


@update.on(Key, when=lambda s: s.sel == 1)
def brightness_keys(s: State, key: Key):
    value = slide(s.brightness, key, minimum=0, maximum=1, step=0.05)
    return s.set(brightness=round(value, 2)) if value != s.brightness else None


@update.on(Key, when=lambda s: s.sel == 2)
def tag_keys(s: State, key: Key):
    return s.set(tags=s.tags.handle(key)) if s.tags.handles(key) else None


@update.on(Click, target=("volume", float))
def click_volume(s: State, msg: Click) -> State:
    return s.set(volume=round(msg.target[1]), sel=0)


@update.on(Click, target=("brightness", float))
def click_brightness(s: State, msg: Click) -> State:
    return s.set(brightness=round(msg.target[1], 2), sel=1)


@update.on(Click, target=("tags", int))
def remove_tag(s: State, msg: Click) -> State:
    return s.set(tags=s.tags.remove(msg.target[1]), sel=2)


@update.on(Click, target=("crumbs", int))
def go_to(s: State, msg: Click) -> State:
    return s.set(crumb=msg.target[1])


@update.key("r", help="reset path", when=lambda s: s.sel != 2)
def reset_path(s: State) -> State:
    return s.set(crumb=len(PATH) - 1)


PAGE = Page("Controls", "Input", "Slider, Tags and Breadcrumbs", view, '''
Slider(m.volume, id="volume")                 m.set(volume=slide(m.volume, key, step=5))
Tags(m.tags)                                  m.set(tags=m.tags.handle(key))     # TagsState
Breadcrumbs(("home", "docs", "guide"), id="path")         # Click(target=("path", i))
''', State(), update, typing=lambda s: s.sel == 2)
