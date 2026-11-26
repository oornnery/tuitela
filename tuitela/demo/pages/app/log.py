"""Live log: an @update.every timer that only runs while the page is open and not paused, and a Log that follows
the end."""

from __future__ import annotations

from .... import Log, LogState, Model, Panel, Update
from ....render.options import LogLevel
from ...page import Page

EVERY = 0.4
MAX_LINES = 500
LEVELS: tuple[LogLevel, ...] = ("info", "info", "debug", "warning", "error", "success")
EVENTS = ("request received", "cache updated", "user signed in", "task finished", "slow connection",
          "new version available", "file saved", "login attempt failed")


class State(Model):
    log: LogState = LogState(max_lines=MAX_LINES)
    count: int = 0
    paused: bool = False


update = Update()


@update.every(EVERY, unless="paused")
def new_line(s: State) -> State:
    n = s.count
    return s.set(log=s.log.write(EVENTS[(n * 5) % len(EVENTS)], level=LEVELS[(n * 7) % len(LEVELS)]), count=n + 1)


@update.key(" ", help="pause/resume")
def pause(s: State) -> State:
    return s.set(paused=not s.paused)


@update.key("c", help="clear")
def clear(s: State) -> State:
    return s.set(log=s.log.clear())


def view(s: State):
    with Panel(title=f"{len(s.log)} lines · {'paused' if s.paused else 'live'}", grow=1):
        yield Log(s.log, timestamps=True, grow=1)


PAGE = Page("Live log", "App", "@update.every timer + a Log that follows the end", view, '''
@update.every(0.4, unless="paused")          # runs only while the page is open
def new_line(m): return m.set(log=m.log.write("saved", level="success"))
Log(m.log, timestamps=True)      # ↑/↓, pgup/pgdn, wheel; end follows the end again
''', State(), update)
