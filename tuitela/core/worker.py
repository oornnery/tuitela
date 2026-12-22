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
"""

from __future__ import annotations

import asyncio
import inspect
import threading
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from functools import partial
from typing import Any

from ..render.node import UNSET
from .effects import Call, Effect, Toast, toast

Jobs = dict[Any, list[tuple[asyncio.Task, threading.Event]]]  # the App's running jobs by name


@dataclass(frozen=True)
class Work(Effect):
    fn: Callable[[], Any]
    name: Hashable = "work"
    exclusive: bool = True
    on_done: Callable | None = None  # (model, result)
    on_progress: Callable | None = None  # (model, value) for each `yield`
    on_error: Callable | None = None  # (model, "Type: message")
    on_cancel: Callable | None = None  # (model)


@dataclass(frozen=True)
class CancelWork(Effect):
    name: Hashable = "work"


def work(fn: Callable[[], Any], *, on_done: Callable | None = None, on_progress: Callable | None = None,
         on_error: Callable | None = None, on_cancel: Callable | None = None, name: Hashable = "work",
         exclusive: bool = True) -> Work:
    """Effect: run `fn` in the background as the job `name`. Each callback is `(model)` or `(model, value)`.
    With no `on_error`, a failure shows in an error toast."""
    if not callable(fn):
        raise TypeError(f"work: expected a function with no arguments, got {type(fn).__name__}")
    failed = on_error if on_error is not None else partial(_error_toast, str(name))
    return Work(fn, name, exclusive, on_done, on_progress, failed, on_cancel)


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


def _drain(job: Work, stop: threading.Event, emit: Callable[[Any], Any]) -> Any:
    """Thread side of a plain function or generator job. Generators stop at the next `yield` once cancelled."""
    result = job.fn()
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


async def run_job(job: Work, stop: threading.Event, emit: Callable[[Any], Any]) -> Any:
    """Run the job to the end and return its result. `emit(value)` gets each `yield`; it must be safe to call
    from another thread."""
    if inspect.isasyncgenfunction(job.fn):
        async for value in job.fn():
            emit(value)
        return None
    if inspect.iscoroutinefunction(job.fn):
        return await job.fn()
    return await asyncio.to_thread(_drain, job, stop, emit)


def run_job_now(job: Work, screen: Any = None) -> list[Call]:
    """Run the job to the end without an event loop (used by the Tester) and return its callback calls."""
    progress: list[Any] = []
    try:
        result = asyncio.run(run_job(job, threading.Event(), progress.append))
    except Exception as e:  # noqa: BLE001 - a job's error of any type goes to on_error
        end = callback(job.on_error, failure(e), screen)
    else:
        end = callback(job.on_done, result, screen)
    return [call for value in progress for call in callback(job.on_progress, value, screen)] + end


def start_job(job: Work, jobs: Jobs, deliver: Callable[[list[Call]], Any], screen: Any) -> asyncio.Task:
    """Start `job` on the running loop and register it in `jobs`; its callbacks are delivered as calls for the App's
    `screen`. A job replaced by a newer one of the same name ends quietly; a cancelled one calls `on_cancel`."""
    loop = asyncio.get_running_loop()
    stop = threading.Event()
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
