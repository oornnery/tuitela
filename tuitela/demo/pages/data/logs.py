"""Log view: a LogState written by a timer; levels filter the view, scrolling up stops following the end. Beside
it, Traceback draws a caught exception as Python prints it, colored: its frames, their code and the cause."""

from __future__ import annotations

from .... import Checkbox, Col, Log, LogState, Model, Panel, Row, Switch, Text, Update, Wrap
from ....render.options import LogLevel
from ....widgets.data.pretty import Traceback
from ...page import Page

EVERY = 0.5  # seconds between two new lines
EVENTS: tuple[tuple[str, LogLevel], ...] = (
    ("request received", "info"), ("cache updated", "debug"), ("user signed in", "success"),
    ("slow connection", "warning"), ("task finished", "info"), ("login attempt failed", "error"),
    ("file saved", "success"), ("retrying the upload", "debug"),
)
LEVELS = ("debug", "info", "success", "warning", "error")
TRACEBACK_WIDTH = 58  # the panel with the caught exception: a frame's file:line in name on one line


def parse_port(text: str) -> int:
    if not text.isdigit():
        raise ValueError(f"not a port: {text!r}")
    return int(text)


def load_config() -> int:
    try:
        return parse_port("eighty")
    except ValueError as exc:
        raise RuntimeError("bad config") from exc


def failure() -> BaseException:
    """A real exception, caught, for Traceback to draw."""
    try:
        load_config()
    except RuntimeError as exc:
        return exc
    return RuntimeError("the config loaded")


FAILURE = failure()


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


def view(s: State):
    status = ("following the end" if s.log.offset == 0
              else f"scrolled up {s.log.offset} line(s) · {s.log.unseen} new · end follows again")
    with Col(gap=1, grow=1):
        with Row(gap=3):
            yield Switch(s.running, "writing", on_change=set_running)
            yield Switch(s.stamps, "timestamps", on_change=set_stamps)
        with Wrap(gap=2, line_gap=1):
            for level in LEVELS:
                yield Checkbox(level in s.levels, level, on_change=toggle_level, value=level)
        with Row(gap=1, grow=1):
            with Panel(title=f"Log · {len(s.log)} lines", grow=1):
                yield Log(s.log, timestamps=s.stamps, levels=s.levels)
            with Panel(title="Traceback(exc)", width=TRACEBACK_WIDTH):
                yield Traceback(FAILURE)
        yield Text(status, style="$muted")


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
Traceback(exc)                                        # frames, code lines and cause
''', State(), update)
