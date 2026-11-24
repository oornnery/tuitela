"""Async data: Resource (loading, ready or failed) and load(), which runs the fetch in a thread."""

from __future__ import annotations

import time

from .... import Button, Click, ListView, Loaded, Model, Panel, Resource, Spinner, Text, Update, col, load, row
from ...page import Ctx, Page, Tick

DELAY = 1.5  # seconds the fake fetch takes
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
    started: bool = False
    fail_next: bool = False
    loads: int = 0


def body(s: State, ctx: Ctx):
    if s.data.is_loading:
        return row(Spinner(ctx.frame), Text(" loading languages…", style="$muted"))
    if s.data.error is not None:
        return col(Text(f"failed: {s.data.error}", style="$error"), Text("press r to try again", style="$muted"))
    return ListView(s.data.value, -1, focused=False)


def view(s: State, ctx: Ctx):
    armed = "the next load will fail" if s.fail_next else "the next load will succeed"
    return col(
        Panel(body(s, ctx), title=f"Resource · {s.data.status}", height=len(LANGS) + PANEL_BORDER),
        row(Button("Reload (r)", variant="primary", id="reload"), Text(" "),
            Button("Fail the next one (f)", variant="error", id="fail")),
        Text(f"{armed} · loads so far: {s.loads}", style="$muted"),
        gap=1,
    )


def start(s: State):
    fresh = s.set(data=Resource.loading(), started=True, fail_next=False, loads=s.loads + 1)
    return fresh, load(lambda: fetch(s.fail_next), "langs")


update = Update()


@update.on(Tick, when=lambda s: not s.started)
def first_load(s: State):
    return start(s)  # the page loads on the first step after it opens


@update.key("r", help="reload", when=lambda s: not s.data.is_loading)
def reload(s: State):
    return start(s)


@update.key("f", help="fail the next one")
def arm_failure(s: State) -> State:
    return s.set(fail_next=not s.fail_next)


@update.on(Click, target="reload", when=lambda s: not s.data.is_loading)
def click_reload(s: State):
    return start(s)


@update.on(Click, target="fail")
def click_fail(s: State) -> State:
    return arm_failure(s)


@update.on(Loaded, tag="langs")
def loaded(s: State, msg: Loaded) -> State:
    return s.set(data=msg.resource)


PAGE = Page("Async data", "App", "Resource and load(): loading, ready or failed", view, '''
return m.set(data=Resource.loading()), load(fetch, "data")    # in a thread
@update.on(Loaded, tag="data")     # m.set(data=msg.resource)
m.data.is_loading / m.data.value / m.data.error                # in the view
''', State(), update)
