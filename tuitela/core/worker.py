"""Workers: named background jobs that can be cancelled and report progress.

    return m, work(build_index, on_done=indexed, on_progress=step, on_error=failed, on_cancel=stopped,
                   name="index")
    return m, cancel("index")                        # then stopped(m) runs

`on_progress(model, value)` gets each `yield` of a generator job, `on_done(model, result)` the return value,
`on_error(model, "Type: message")` an exception (the app keeps running), `on_cancel(model)` a cancel.

A job is a plain function or generator (runs in a thread) or an async function or async generator
(runs on the event loop). Starting a job whose name is already running replaces the old one, unless
`exclusive=False`. Jobs belong to the app, not to a page: they keep running while the user navigates.
"""

from __future__ import annotations

import asyncio
import inspect
import threading
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from typing import Any

from ..render.node import UNSET
from .effects import Call, Effect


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
    """Effect: run `fn` in the background as the job `name`. Each callback is `(model)` or `(model, value)`."""
    if not callable(fn):
        raise TypeError(f"work: expected a function with no arguments, got {type(fn).__name__}")
    return Work(fn, name, exclusive, on_done, on_progress, on_error, on_cancel)


def callback(fn: Callable | None, value: Any = UNSET) -> list[Call]:
    """The call of a job's callback with `value` (nothing when the job has no such callback)."""
    return [] if fn is None else [Call(fn, value)]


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
            emit(next(result))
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


def run_job_now(job: Work) -> list[Call]:
    """Run the job to the end without an event loop (used by the Tester) and return its callback calls."""
    progress: list[Any] = []
    try:
        result = asyncio.run(run_job(job, threading.Event(), progress.append))
    except Exception as e:
        end = callback(job.on_error, failure(e))
    else:
        end = callback(job.on_done, result)
    return [call for value in progress for call in callback(job.on_progress, value)] + end
