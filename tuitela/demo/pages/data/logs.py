"""Log view: a LogState written by a timer and by the `logging` module (a LogHandler, also from worker threads);
levels filter the view, scrolling up stops following the end. Beside it, Traceback draws a caught exception as
Python prints it, colored: its frames, their code and the cause."""

from __future__ import annotations

import logging

from .... import (
    Checkbox,
    Col,
    Log,
    Logged,
    LogHandler,
    LogState,
    Model,
    Panel,
    Row,
    Switch,
    Text,
    Traceback,
    Update,
    Wrap,
    fx,
)
from ....render.options import LogLevel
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

LOGGER = logging.getLogger("tuitela.demo.logs")
HANDLER = LogHandler()
LOGGER.addHandler(HANDLER)  # a demo logger of its own: the records reach no other handler
LOGGER.propagate = False
LOGGER.setLevel(logging.DEBUG)


class State(Model):
    log: LogState = LogState(max_lines=500)
    count: int = 0
    running: bool = True
    levels: frozenset = frozenset(LEVELS)
    stamps: bool = True
    listening: bool = False  # the App runs HANDLER.listen (started by the first `l`)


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


def records() -> None:
    """A worker thread that writes with the `logging` module."""
    LOGGER.info("worker started")
    LOGGER.warning("disk %d%% full", 91)
    LOGGER.error("upload failed")


@update.key("l", help="log from a thread")
def log_from_thread(s: State):
    job = fx.work(records, name="records")
    return s.set(listening=True), job if s.listening else [HANDLER.listen, job]


@update.on(Logged)
def logged(s: State, msg: Logged) -> State:
    return s.set(log=s.log.write(f"{msg.logger}: {msg.text}", level=msg.level))


@update.key("x", help="clear")
def clear(s: State) -> State:
    return s.set(log=s.log.clear())


PAGE = Page("Log view", "Data", "Log and LogState: levels, timestamps, follow the end, filter by level", view, '''
log: LogState = LogState(max_lines=500)               # in the model
m.set(log=m.log.write("disk almost full", level="warning"))
Log(m.log, timestamps=True, levels={"warning", "error"})   # ↑/↓ scroll, end follows
@update.every(0.5, when="running")                    # a timer that writes lines
Traceback(exc)                                        # frames, code lines and cause
logging.getLogger().addHandler(handler := LogHandler())   # records as Logged
App(model, update, view, init=handler.listen)   # @update.on(Logged): m.log.write
''', State(), update)
