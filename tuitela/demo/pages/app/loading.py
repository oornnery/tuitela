"""Async data: work(fn, on_done=, on_error=) runs the fetch in a thread; the state says loading, ready or failed."""

from __future__ import annotations

import time
from functools import partial

from .... import Button, Col, List, Model, Panel, Row, Spinner, Text, Update, fx
from ...page import Page

DELAY = 1.5  # seconds the fake fetch takes
FIRST_LOAD = 0.1  # seconds after the page opens before it starts loading
LANGS = ("Python", "Rust", "Go", "Elixir", "Haskell", "Zig")
PANEL_BORDER = 2  # lines of the Panel frame


def fetch(fail: bool) -> tuple[str, ...]:
    """A slow fake fetch. Runs in a thread (the App calls plain functions outside the event loop)."""
    time.sleep(DELAY)
    if fail:
        raise ConnectionError("the server did not answer (failing on purpose)")
    return LANGS


class State(Model):
    loading: bool = True
    error: str = ""  # why the last load failed ("": it did not)
    shown: tuple[str, ...] = ()  # the last data that arrived: stays on screen, faded, while it reloads
    started: bool = False
    fail_next: bool = False
    loads: int = 0

    @property
    def idle(self) -> bool:
        return not self.loading

    @property
    def status(self) -> str:
        return "loading" if self.loading else "failed" if self.error else "ready"


def loaded(s: State, langs: tuple[str, ...]) -> State:
    return s.set(loading=False, error="", shown=langs)


def failed(s: State, error: str) -> State:
    """`on_error`: "Type: message" (with no on_error, `work` shows it in a toast)."""
    return s.set(loading=False, error=error)


update = Update()


@update.every(FIRST_LOAD, unless="started")
def start(s: State):
    """The page loads as soon as it opens, and again on r."""
    fresh = s.set(loading=True, error="", started=True, fail_next=False, loads=s.loads + 1)
    return fresh, fx.work(partial(fetch, s.fail_next), on_done=loaded, on_error=failed, name="languages")


@update.key("r", help="reload", when="idle")
def reload(s: State):
    return start(s) if s.idle else s  # the button is always there; one load at a time


@update.key("f", help="fail the next one")
def arm_failure(s: State) -> State:
    return s.set(fail_next=not s.fail_next)


def body(s: State):
    if s.error:
        yield Text(f"failed: {s.error}", style="$error")
        yield Text("press r to try again", style="$muted")
    elif s.shown:
        yield List(s.shown)
    else:
        with Row():
            yield Spinner()
            yield Text(" loading languages…", style="$muted")


def view(s: State):
    armed = "the next load will fail" if s.fail_next else "the next load will succeed"
    busy = s.loading and bool(s.shown)  # a reload: the old list stays, under the loading overlay
    title = f"languages · {s.status}"
    with Col(gap=1):
        with Panel(title=title, height=len(LANGS) + PANEL_BORDER, loading="reloading…" if busy else False):
            yield from body(s)
        with Row():
            yield Button("Reload (r)", variant="primary", on_click=reload)
            yield Text(" ")
            yield Button("Fail the next one (f)", variant="error", on_click=arm_failure)
        yield Text(f"{armed} · loads so far: {s.loads}", style="$muted")


PAGE = Page("Async data", "App", "work(fn, on_done=, on_error=): loading, ready or failed", view, '''
return m.set(loading=True), fx.work(fetch, on_done=loaded, on_error=failed)  # thread
def loaded(m, langs): return m.set(loading=False, shown=langs)
def failed(m, error): return m.set(loading=False, error=error)  # "Type: message"
Panel(List(m.shown), loading=m.loading)       # no on_error: a toast shows the error
''', State(), update)
