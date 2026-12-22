"""Workers: named background jobs that can be cancelled and report progress.

    return m, work(build_index, on_done=indexed, on_progress=step, on_error=failed, on_cancel=stopped,
                   name="index")
    return m, cancel("index")                        # then stopped(m) runs

`on_progress(model, value)` gets each `yield` of a generator job, `on_done(model, result)` the return value,
`on_error(model, "Type: message")` an exception (the app keeps running; with no `on_error` the message shows in
an error toast titled with the job's name), `on_cancel(model)` a cancel.

A job is a plain function or generator (runs in a thread) or an async function or async generator
(runs on the event loop). Starting a job whose name is already running replaces the old one, unless
`exclusive=False`; `cancel(name)` cancels every job of that name. Jobs keep running while the user navigates:
their callbacks run on the screen that started them (a screen pushed meanwhile is not touched), and are dropped
once that screen is closed.

Thread jobs share the loop's pool of threads; a job that never ends (a ping, a watch per tab) takes
`own_thread=True` so it does not hold one of them. With `stop=True` the job is called as `fn(stop=event)`, a
`threading.Event` set on cancel: a blocking loop checks `stop.is_set()`, or waits with `stop.wait(seconds)`, which a
cancel wakes at once (as the App ends, every job is told to stop and the ones on threads of their own get
`JOIN_SECONDS` to finish):

    def ping(stop):
        while not stop.wait(1):
            yield measure()

    return m, work(ping, name="ping", own_thread=True, stop=True, on_progress=pinged)
"""

from __future__ import annotations

import asyncio
import inspect
import threading
import time
from collections.abc import Callable, Hashable
from concurrent.futures import Future
from dataclasses import dataclass
from functools import partial
from typing import Any

from ..render.node import UNSET
from .effects import Call, Effect, Toast, toast

JOIN_SECONDS = 0.5  # how long the App waits, as it ends, for the jobs on threads of their own


class Stop(threading.Event):
    """A job's stop event; `thread` is the thread of its own the job runs on, when it has one."""

    thread: threading.Thread | None = None


Jobs = dict[Any, list[tuple[asyncio.Task, Stop]]]  # the App's running jobs by name


@dataclass(frozen=True)
class Work(Effect):
    fn: Callable[..., Any]  # no arguments, or `stop=` with stop=True
    name: Hashable = "work"
    exclusive: bool = True
    on_done: Callable | None = None  # (model, result)
    on_progress: Callable | None = None  # (model, value) for each `yield`
    on_error: Callable | None = None  # (model, "Type: message")
    on_cancel: Callable | None = None  # (model)
    own_thread: bool = False  # a thread of its own instead of one of the loop's shared pool
    stop: bool = False  # call `fn(stop=event)`, the event set on cancel


@dataclass(frozen=True)
class CancelWork(Effect):
    name: Hashable = "work"


def work(fn: Callable[..., Any], *, on_done: Callable | None = None, on_progress: Callable | None = None,
         on_error: Callable | None = None, on_cancel: Callable | None = None, name: Hashable = "work",
         exclusive: bool = True, own_thread: bool = False, stop: bool = False) -> Work:
    """Effect: run `fn` in the background as the job `name`. Each callback is `(model)` or `(model, value)`.
    With no `on_error`, a failure shows in an error toast. `own_thread=True` runs a thread job on a thread of its
    own; `stop=True` calls `fn(stop=event)`, a `threading.Event` set when the job is cancelled."""
    if not callable(fn):
        raise TypeError(f"work: expected a function, got {type(fn).__name__}")
    if own_thread and (inspect.iscoroutinefunction(fn) or inspect.isasyncgenfunction(fn)):
        raise TypeError("work: own_thread=True is for plain functions and generators; async jobs run on the loop")
    failed = on_error if on_error is not None else partial(_error_toast, str(name))
    return Work(fn, name, exclusive, on_done, on_progress, failed, on_cancel, own_thread, stop)


def _error_toast(title: str, model: Any, error: str) -> tuple[Any, Toast]:
    """The `on_error` of a job that has none: the error is never silent."""
    return model, toast(error, "error", title)


def callback(fn: Callable | None, value: Any = UNSET, screen: Any = None) -> list[Call]:
    """The call of a job's callback with `value`, for the App's `screen` (nothing when the job has no such
    callback)."""
    return [] if fn is None else [Call(fn, value, screen)]


def failure(error: BaseException) -> str:
    return f"{type(error).__name__}: {error}"


def cancel(name: Hashable = "work") -> CancelWork:
    """Effect: cancel the job `name` (nothing happens if it is not running)."""
    return CancelWork(name)


def _drain(fn: Callable[[], Any], stop: threading.Event, emit: Callable[[Any], Any]) -> Any:
    """Thread side of a plain function or generator job. Generators stop at the next `yield` once cancelled."""
    result = fn()
    if not inspect.isgenerator(result):
        return result
    try:
        while not stop.is_set():
            value = next(result)
            if stop.is_set():  # cancelled while it produced this one: drop it
                break
            emit(value)
    except StopIteration as done:
        return done.value
    result.close()
    return None


async def _own_thread(fn: Callable[[], Any], stop: Stop, emit: Callable[[Any], Any]) -> Any:
    """`_drain` on a thread of its own, out of the loop's shared pool."""
    future: Future = Future()

    def target() -> None:
        if not future.set_running_or_notify_cancel():  # cancelled before the thread started
            return
        try:
            future.set_result(_drain(fn, stop, emit))
        except BaseException as e:  # noqa: BLE001 - goes to the awaiting task, as an executor does
            future.set_exception(e)

    # daemon, not joined on a cancel: `stop` is set, so a job that yields or waits on it ends by itself, and one
    # stuck in a blocking call must not hold the loop or the app's exit (`end_jobs` waits a moment as the App ends)
    stop.thread = threading.Thread(target=target, name="tuitela-work", daemon=True)
    stop.thread.start()
    return await asyncio.wrap_future(future)


async def run_job(job: Work, stop: Stop, emit: Callable[[Any], Any]) -> Any:
    """Run the job to the end and return its result. `emit(value)` gets each `yield`; it must be safe to call
    from another thread."""
    fn: Callable[[], Any] = partial(job.fn, stop=stop) if job.stop else job.fn
    if inspect.isasyncgenfunction(fn):
        async for value in fn():
            emit(value)
        return None
    if inspect.iscoroutinefunction(fn):
        return await fn()
    if job.own_thread:
        return await _own_thread(fn, stop, emit)
    return await asyncio.to_thread(_drain, fn, stop, emit)


def run_job_now(job: Work, screen: Any = None) -> list[Call]:
    """Run the job to the end without an event loop (used by the Tester) and return its callback calls."""
    progress: list[Any] = []
    try:
        result = asyncio.run(run_job(job, Stop(), progress.append))
    except Exception as e:  # noqa: BLE001 - a job's error of any type goes to on_error
        end = callback(job.on_error, failure(e), screen)
    else:
        end = callback(job.on_done, result, screen)
    return [call for value in progress for call in callback(job.on_progress, value, screen)] + end


def start_job(job: Work, jobs: Jobs, deliver: Callable[[list[Call]], Any], screen: Any) -> asyncio.Task:
    """Start `job` on the running loop and register it in `jobs`; its callbacks are delivered as calls for the App's
    `screen`. A job replaced by a newer one of the same name ends quietly; a cancelled one calls `on_cancel`."""
    loop = asyncio.get_running_loop()
    stop = Stop()
    if job.exclusive:
        for old, old_stop in jobs.pop(job.name, ()):
            old_stop.set()
            old.cancel()

    def progress(value: Any) -> None:
        loop.call_soon_threadsafe(deliver, callback(job.on_progress, value, screen))

    async def runner() -> None:
        # the end goes the same way as the progress: on Python 3.13 the task can resume from `to_thread` before
        # the progress the thread sent, so a direct `deliver` made on_done arrive before them
        try:
            result = await run_job(job, stop, progress)
        except Exception as e:  # noqa: BLE001 - a job's error of any type goes to on_error
            loop.call_soon_threadsafe(deliver, callback(job.on_error, failure(e), screen))
        else:
            loop.call_soon_threadsafe(deliver, callback(job.on_done, result, screen))

    def ended(task: asyncio.Task) -> None:
        # here, not in the runner: a task cancelled before its first step never runs the runner's code
        stop.set()  # a generator running in a thread stops at its next yield
        running = jobs.get(job.name, [])
        if entry not in running:  # replaced by a newer job of that name
            return
        rest = [j for j in running if j is not entry]
        if rest:
            jobs[job.name] = rest
        else:
            del jobs[job.name]
        if task.cancelled():
            deliver(callback(job.on_cancel, screen=screen))

    task = asyncio.ensure_future(runner())
    entry = (task, stop)
    jobs[job.name] = [*jobs.get(job.name, ()), entry]
    task.add_done_callback(ended)
    return task


def end_jobs(jobs: Jobs, timeout: float = JOIN_SECONDS) -> None:
    """As the App ends: tell every job to stop and give the ones on threads of their own `timeout` seconds in all
    to finish, so a job's `finally` runs (the loop waits for its pool the same way). A thread stuck in a blocking
    call is left behind; it is a daemon."""
    stops = [stop for running in jobs.values() for _, stop in running]
    for stop in stops:
        stop.set()
    deadline = time.monotonic() + timeout
    for stop in stops:
        if stop.thread is not None:
            stop.thread.join(max(0.0, deadline - time.monotonic()))
