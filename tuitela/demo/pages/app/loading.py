"""Async data: Resource (loading, ready or failed) and load(fn, on_done=), which runs the fetch in a thread."""

from __future__ import annotations

import time
from functools import partial

from .... import Button, List, Model, Panel, Resource, Spinner, Text, Update, col, load, row
from ...page import Ctx, Page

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
    data: Resource = Resource.loading()
    shown: tuple[str, ...] = ()  # the last data that arrived: stays on screen, faded, while it reloads
    started: bool = False
    fail_next: bool = False
    loads: int = 0

    @property
    def idle(self) -> bool:
        return not self.data.is_loading


def loaded(s: State, resource: Resource) -> State:
    """`on_done`: the Resource is ready (with the value) or failed (with the message)."""
    return s.set(data=resource, shown=resource.value if resource.value is not None else s.shown)


update = Update()


@update.every(FIRST_LOAD, unless="started")
def start(s: State):
    """The page loads as soon as it opens, and again on r."""
    fresh = s.set(data=Resource.loading(), started=True, fail_next=False, loads=s.loads + 1)
    return fresh, load(partial(fetch, s.fail_next), on_done=loaded)


@update.key("r", help="reload", when="idle")
def reload(s: State):
    return start(s) if s.idle else s  # the button is always there; one load at a time


@update.key("f", help="fail the next one")
def arm_failure(s: State) -> State:
    return s.set(fail_next=not s.fail_next)


def body(s: State):
    if s.data.error is not None:
        return col(Text(f"failed: {s.data.error}", style="$error"), Text("press r to try again", style="$muted"))
    if s.shown:
        return List(s.shown)
    return row(Spinner(), Text(" loading languages…", style="$muted"))


def view(s: State, ctx: Ctx):
    armed = "the next load will fail" if s.fail_next else "the next load will succeed"
    busy = s.data.is_loading and bool(s.shown)  # a reload: the old list stays, under the loading overlay
    return col(
        Panel(body(s), title=f"Resource · {s.data.status}", height=len(LANGS) + PANEL_BORDER,
              loading="reloading…" if busy else False),
        row(Button("Reload (r)", variant="primary", on_click=reload), Text(" "),
            Button("Fail the next one (f)", variant="error", on_click=arm_failure)),
        Text(f"{armed} · loads so far: {s.loads}", style="$muted"),
        gap=1,
    )


PAGE = Page("Async data", "App", "Resource and load(fn, on_done=): loading, ready or failed", view, '''
return m.set(data=Resource.loading()), load(fetch, on_done=loaded)   # in a thread
def loaded(m, resource): return m.set(data=resource)
m.data.is_loading / m.data.value / m.data.error       Panel(..., loading=True)
''', State(), update)
