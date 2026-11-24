"""Log view: a LogState written by a timer; levels filter the view, scrolling up stops following the end."""

from __future__ import annotations

from .... import Checkbox, Log, LogState, Model, Panel, Switch, Text, Update, col, row
from ...page import Ctx, Page

EVERY = 0.5  # seconds between two new lines
EVENTS = (("request received", "info"), ("cache updated", "debug"), ("user signed in", "success"),
          ("slow connection", "warning"), ("task finished", "info"), ("login attempt failed", "error"),
          ("file saved", "success"), ("retrying the upload", "debug"))
LEVELS = ("debug", "info", "success", "warning", "error")


class State(Model):
    log: LogState = LogState(max_lines=500)
    count: int = 0
    running: bool = True
    levels: frozenset = frozenset(LEVELS)
    stamps: bool = True


def toggle_level(s: State, level: str) -> State:
    return s.set(levels=s.levels ^ {level})


def set_running(s: State, on: bool) -> State:
    return s.set(running=on)


def set_stamps(s: State, on: bool) -> State:
    return s.set(stamps=on)


def view(s: State, ctx: Ctx):
    filters = row(*(Checkbox(level in s.levels, level, on_change=toggle_level, value=level) for level in LEVELS),
                  gap=2)
    status = ("following the end" if s.log.offset == 0
              else f"scrolled up {s.log.offset} line(s) · {s.log.unseen} new · end follows again")
    return col(
        row(Switch(s.running, "writing", on_change=set_running), Switch(s.stamps, "timestamps", on_change=set_stamps),
            gap=3),
        filters,
        Panel(Log(s.log, timestamps=s.stamps, levels=s.levels), title=f"Log · {len(s.log)} lines", grow=1),
        Text(status, style="$muted"),
        gap=1,
        grow=1,
    )


update = Update()


@update.every(EVERY, when="running")
def write(s: State) -> State:
    text, level = EVENTS[s.count % len(EVENTS)]
    return s.set(log=s.log.write(f"#{s.count + 1} {text}", level=level), count=s.count + 1)


@update.key("x", help="clear")
def clear(s: State) -> State:
    return s.set(log=s.log.clear())


PAGE = Page("Log view", "Data", "Log and LogState: levels, timestamps, follow the end, filter by level", view, '''
log: LogState = LogState(max_lines=500)               # in the model
m.set(log=m.log.write("disk almost full", level="warning"))
Log(m.log, timestamps=True, levels={"warning", "error"})   # ↑/↓ scroll, end follows
@update.every(0.5, when="running")                    # a timer that writes lines
''', State(), update)
