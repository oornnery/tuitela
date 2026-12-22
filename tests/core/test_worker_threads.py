"""Thread jobs: endless jobs on threads of their own leave the shared pool to short ones, and a cancel wakes a job
that waits on its stop event."""

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from tuitela import App, Model, Text, Update, fx
from tuitela.testing import Tester

POOL = 2  # threads of the loop's shared pool in these tests
STEP = 0.01  # seconds an endless job works between yields
PAUSE = 0.3  # seconds the script gives a job to finish
LONG = 10.0  # seconds a job would wait if a cancel did not wake it


class Board(Model):
    saved: bool = False
    cancelled: bool = False


def endless():
    while True:
        time.sleep(STEP)
        yield


def save() -> bool:
    return True


def saved(m: Board, ok: bool) -> Board:
    return m.set(saved=ok)


def stopped(m: Board) -> Board:
    return m.set(cancelled=True)


def open_tabs(m: Board):
    return m, [fx.work(endless, name=("tab", i), own_thread=True) for i in range(POOL + 1)]


def start_save(m: Board):
    return m, fx.work(save, name="save", on_done=saved)


def show(m: Board) -> Text:
    return Text(str(m))


def run(update: Update, script) -> Board:
    return App(Board(), update, show).run(headless=True, autopilot=script, size=(60, 5))


def test_endless_jobs_on_their_own_threads_leave_the_pool_to_a_short_job():
    update = Update()
    update.key("t")(open_tabs)
    update.key("s")(start_save)

    async def script(p):
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(POOL))
        await p.press("t")
        await p.pause(STEP * 5)
        await p.press("s")
        await p.pause(PAUSE)

    assert run(update, script).saved


def test_a_cancel_wakes_a_job_waiting_on_its_stop_event_and_its_thread_ends():
    woke: list[bool] = []
    threads: list[threading.Thread] = []

    def long_step(stop: threading.Event):
        threads.append(threading.current_thread())
        woke.append(stop.wait(LONG))
        yield

    def start(m: Board):
        return m, fx.work(long_step, name="step", own_thread=True, stop=True, on_cancel=stopped)

    def cancel(m: Board):
        return m, fx.cancel("step")

    update = Update()
    update.key("s")(start)
    update.key("x")(cancel)
    alive: list[bool] = []

    async def script(p):
        await p.press("s")
        await p.pause(STEP * 5)
        await p.press("x")
        await p.pause(PAUSE)
        alive.extend(t.is_alive() for t in threads)

    began = time.monotonic()
    assert run(update, script).cancelled
    assert woke == [True] and alive == [False]
    assert threads[0] is not threading.main_thread() and threads[0].daemon
    assert time.monotonic() - began < LONG / 2


def test_the_app_waits_for_an_own_thread_to_clean_up_as_it_ends():
    cleaned: list[bool] = []

    def tidy(stop: threading.Event):
        try:
            stop.wait(LONG)
            yield
        finally:
            time.sleep(STEP * 5)  # closing a socket, writing a file
            cleaned.append(True)

    def start(m: Board):
        return m, fx.work(tidy, name="tidy", own_thread=True, stop=True)

    update = Update()
    update.key("s")(start)

    async def script(p):
        await p.press("s")
        await p.pause(STEP * 5)

    began = time.monotonic()
    run(update, script)
    assert cleaned == [True]  # at once: the App joined the thread before `run` returned
    assert time.monotonic() - began < LONG / 2


def test_own_thread_is_refused_for_an_async_job():
    async def fetch():
        return 1

    with pytest.raises(TypeError, match="own_thread"):
        fx.work(fetch, own_thread=True)


def test_the_tester_passes_an_unset_stop_event():
    seen: list[bool] = []

    def job(stop: threading.Event) -> bool:
        seen.append(stop.is_set())
        return True

    def start(m: Board):
        return m, fx.work(job, stop=True, on_done=saved)

    update = Update()
    update.key("s")(start)
    t = Tester(App(Board(), update, show), (60, 5), cmds=True)
    t.press("s")
    assert t.model.saved and seen == [False]
