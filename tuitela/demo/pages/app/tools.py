"""Tools: what the app gives you around the widgets: capture, recording, the frame meter, automation, inline mode."""

from __future__ import annotations

from .... import Button, Col, FrameMeter, Model, Panel, Row, Text, Update, Wrap, default_border, set_border, toast
from ....render.options import Border
from ...page import Page

BORDERS: tuple[Border, ...] = ("square", "rounded", "double", "heavy")
METER_SECONDS = 2.0  # the stretch of time the frame meter reads
ROWS = (
    ("f12", "screenshot", "saves the screen as tuitela-<time>.svg (save_frame also writes .ans and .txt)"),
    ("f11", "record", "starts and stops an asciicast: play it with `asciinema play`, or make a GIF with `agg`"),
    ("drag", "select", "drag inside a selectable block: the text is copied when you release"),
    ("f6", "focus", "jumps between the menu and the page"),
    ("ctrl+z", "suspend", "back to the shell; `fg` returns and redraws"),
    ("ctrl+t", "themes", "the theme picker, with a live preview"),
)


class State(Model):
    border: Border = "square"


def view(s: State):
    with Col(gap=1):
        with Panel(title="always on in this gallery", selectable=True):
            for key, name, what in ROWS:
                yield Text((key.ljust(8), "bold $primary"), (name.ljust(12), "bold"), (what, "$muted"))
            yield Row(Text(("meter".ljust(8), "bold $primary"), ("FrameMeter".ljust(12), "bold")),
                      FrameMeter(seconds=METER_SECONDS))
        with Panel(title=f"set_border({default_border()!r})"):
            with Wrap(gap=2, line_gap=1):
                for name in BORDERS:
                    yield Button(name, variant="primary" if name == s.border else "default", on_click=use, value=name)
            yield Text("the default border of every Panel, dialog and Box(border=True)  ·  b cycles", style="$muted")
        with Panel(title="automation and inline mode (see the code below)", selectable=True):
            yield Text("a script can drive the real app (press, click, wait_for, screenshot): workflows and pytest")
            yield Text("and an app can run inline, below the prompt, in a normal script", style="$muted")


update = Update()


def use(s: State, name: Border):
    set_border(name)  # a global of the library, like the theme: every frame after this uses it
    return s.set(border=name), toast(f"default border: {name}", "success")


@update.key("b", help="next border")
def next_border(s: State):
    return use(s, BORDERS[(BORDERS.index(s.border) + 1) % len(BORDERS)])


PAGE = Page("Tools", "App", "capture, recording, automation, inline mode and the default border", view, '''
App(m, update, view, screenshot_key="f12", record_key="f11", select=True).run()
App(m, update, view).run(autopilot=script, headless=True)   # async def script(pilot)
await pilot.press("a"); await pilot.click("save"); await pilot.wait_for("saved")
pilot.screenshot("shot.svg")           save_frame(buffer, "shot.ans")
choice = run_inline(Pick(), update, view).chosen    # below the prompt, no full screen
set_border("rounded")                  Header("app", clock=True)
App(m, update, view, meter=True)       FrameMeter(seconds=2)   # ms a frame, fps, kB/s
''', State(), update)
