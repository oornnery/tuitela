"""Tools: what the app gives you around the widgets: capture, recording, automation, inline mode."""

from __future__ import annotations

from .... import Button, Click, Model, Panel, Text, Update, col, default_border, row, set_border, toast
from ...page import Ctx, Page

BORDERS = ("square", "rounded", "double", "heavy")
ROWS = (
    ("f12", "screenshot", "saves the screen as tuitela-<time>.svg (save_frame also writes .ans and .txt)"),
    ("f11", "record", "starts and stops an asciicast: play it with `asciinema play`, or make a GIF with `agg`"),
    ("drag", "select", "drag inside a selectable block: the text is copied when you release"),
    ("f6", "focus", "jumps between the menu and the page"),
    ("ctrl+z", "suspend", "back to the shell; `fg` returns and redraws"),
    ("ctrl+t", "themes", "the theme picker, with a live preview"),
)


class State(Model):
    border: str = "square"


def view(s: State, ctx: Ctx):
    keys = [Text((key.ljust(8), "bold $primary"), (name.ljust(12), "bold"), (what, "$muted"))
            for key, name, what in ROWS]
    borders = row(*(Button(name, variant="primary" if name == s.border else "default", id=("border", name))
                    for name in BORDERS), gap=2)
    return col(
        Panel(*keys, title="always on in this gallery", selectable=True),
        Panel(borders, Text("the default border of every Panel, dialog and Box(border=True)  ·  b cycles",
                            style="$muted"), title=f"set_border({default_border()!r})"),
        Panel(Text("a script can drive the real app (press, click, wait_for, screenshot): workflows and pytest"),
              Text("and an app can run inline, below the prompt, in a normal script", style="$muted"),
              title="automation and inline mode (see the code below)", selectable=True),
        gap=1,
    )


update = Update()


def use(s: State, name: str):
    set_border(name)  # a global of the library, like the theme: every frame after this uses it
    return s.set(border=name), toast(f"default border: {name}", "success")


@update.key("b", help="next border")
def next_border(s: State):
    return use(s, BORDERS[(BORDERS.index(s.border) + 1) % len(BORDERS)])


@update.on(Click, target=("border", str))
def click_border(s: State, msg: Click):
    return use(s, msg.target[1])


PAGE = Page("Tools", "App", "capture, recording, automation, inline mode and the default border", view, '''
App(m, update, view, screenshot_key="f12", record_key="f11", select=True).run()
App(m, update, view).run(autopilot=script, headless=True)   # async def script(pilot)
await pilot.press("a"); await pilot.click("save"); await pilot.wait_for("saved")
pilot.screenshot("shot.svg")           save_frame(buffer, "shot.ans")
choice = run_inline(Pick(), update, view).chosen    # below the prompt, no full screen
set_border("rounded")                  Header("app", clock=True)
''', State(), update)
