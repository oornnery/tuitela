"""Callbacks of jobs, loads, timers and dialogs run on the screen (and the scoped sub-model) that started them."""

import asyncio
import time

from tuitela import App, Button, Col, Model, Row, Text, Update, fx
from tuitela.layout.scope import Scope

PAUSE = 0.15  # seconds the script waits for a job or a timer


class Base(Model):
    rows: tuple = ()
    log: tuple = ()
    ticks: int = 0
    busy: bool = False


class Help(Model):
    page: int = 0


def logged(m: Base, entry) -> Base:
    return m.set(log=(*m.log, entry))


def got(m: Base, rows) -> Base:
    return m.set(rows=rows)


def run(update: Update, script, model=None) -> Base:
    return App(model or Base(), update, lambda m: Text(str(m))).run(headless=True, autopilot=script, size=(60, 5))


def help_screen(m):
    return m, fx.push(Help(), lambda h: Text("help"))


def test_a_job_that_ends_while_a_screen_is_open_updates_the_screen_that_started_it():
    gate = asyncio.Event()

    async def slow():
        await gate.wait()
        return ("a", "b")

    update = Update()
    update.key("l")(lambda m: (m, fx.work(slow, on_done=got)))
    update.key("h")(help_screen)
    seen = []

    async def script(p):
        await p.press("l", "h")
        gate.set()
        await p.pause(PAUSE)
        seen.append(p.model)

    final = run(update, script)
    assert seen == [Help()] and final.rows == ("a", "b")


def test_the_base_screen_timers_keep_running_under_a_pushed_screen():
    update = Update()
    update.every(0.01)(lambda m: m.set(ticks=m.ticks + 1))
    update.key("h")(help_screen)
    seen = []

    async def script(p):
        await p.press("h")
        before = p.app.base_model().ticks
        await p.pause(PAUSE)
        seen.append((p.model, p.app.base_model().ticks > before))

    run(update, script)
    assert seen == [(Help(), True)]


def test_a_job_cancelled_before_it_started_calls_on_cancel_and_leaves_no_worker():
    async def job():
        await asyncio.sleep(1)

    update = Update()
    update.key("s")(lambda m: (m.set(busy=True), fx.work(job, on_cancel=lambda m: m.set(busy=False))))
    update.key("x")(lambda m: (m, fx.cancel()))
    workers = []

    async def script(p):
        await p.press("s", "x")
        await p.pause(PAUSE)
        workers.append(dict(p.app._workers))

    assert not run(update, script).busy and workers == [{}]


def test_cancel_reaches_every_job_of_that_name():
    async def job():
        await asyncio.sleep(PAUSE / 2)
        return "finished"

    update = Update()
    update.key("s")(lambda m: (m, fx.work(job, name="sync", exclusive=False, on_done=logged,
                                       on_cancel=lambda m: logged(m, "cancelled"))))
    update.key("x")(lambda m: (m, fx.cancel("sync")))

    async def script(p):
        await p.press("s", "s")
        await p.pause()
        await p.press("x")
        await p.pause(PAUSE)

    assert run(update, script).log == ("cancelled", "cancelled")


def test_a_newer_job_with_the_same_name_wins_over_an_older_slower_one():
    def search(text: str, seconds: float):
        def fetch():
            time.sleep(seconds)
            return text
        return fetch

    update = Update()
    update.key("a")(lambda m: (m, fx.work(search("a", PAUSE / 2), on_done=got, name="search")))
    update.key("b")(lambda m: (m, fx.work(search("ab", 0.01), on_done=got, name="search")))

    async def script(p):
        await p.press("a", "b")
        await p.pause(PAUSE)

    assert run(update, script).rows == "ab"


class Page(Model):
    name: str
    result: str = ""
    edits: int = 0


class Pages(Model):
    pages: tuple = (Page("a"), Page("b"), Page("c"))


def page_done(p: Page, value) -> Page:
    return p.set(result=value)


def pages_app(gate: asyncio.Event) -> App:
    async def slow():
        await gate.wait()
        return "done"

    def start(p: Page):
        return p, fx.work(slow, on_done=page_done, name=p.name)

    def edit(p: Page) -> Page:
        return p.set(edits=p.edits + 1)

    def page_view(p: Page):
        return Row(Text(p.name), Button("go", on_click=start, id=f"go-{p.name}"),
                   Button("edit", on_click=edit, id=f"edit-{p.name}"))

    update = Update()
    update.key("x")(lambda m: m.set(pages=m.pages[1:]))
    update.key("r")(lambda m: m.set(pages=tuple(p for p in m.pages if p.name != "b")))
    return App(Pages(), update, lambda m: Col(*(Scope(page_view(p), ("pages", i)) for i, p in enumerate(m.pages))))


def test_a_scoped_job_finds_its_page_after_the_pages_moved_and_it_was_edited():
    gate = asyncio.Event()

    async def script(p):
        await p.click("go-b")
        await p.press("x")  # page a removed: b moves from index 1 to 0
        await p.click("edit-b")  # b itself changes (a new Page object)
        gate.set()
        await p.pause(PAUSE)

    final = pages_app(gate).run(headless=True, autopilot=script, size=(40, 6))
    assert final.pages == (Page("b", "done", edits=1), Page("c"))


def test_a_scoped_job_whose_page_was_removed_is_dropped():
    gate = asyncio.Event()

    async def script(p):
        await p.click("go-b")
        await p.press("r")
        gate.set()
        await p.pause(PAUSE)

    final = pages_app(gate).run(headless=True, autopilot=script, size=(40, 6))
    assert final.pages == (Page("a"), Page("c"))
