"""Workers: named background jobs that can be cancelled and report progress.

    return m, work(build_index, name="index")        # runs off the UI loop; the screen stays live

    @update.on(WorkProgress, name="index")           # each `yield` of a generator job
    @update.on(WorkDone, name="index")               # msg.result is the return value
    @update.on(WorkFailed, name="index")             # msg.error is "Type: message" (the app keeps running)
    return m, cancel("index")                        # then WorkCancelled("index") arrives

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

from .effects import Effect


@dataclass(frozen=True)
class Work(Effect):
    fn: Callable[[], Any]
    name: Hashable = "work"
    exclusive: bool = True


@dataclass(frozen=True)
class CancelWork(Effect):
    name: Hashable = "work"


@dataclass(frozen=True)
class WorkProgress:
    name: Any  # the job name given to work()
    value: Any


@dataclass(frozen=True)
class WorkDone:
    name: Any  # the job name given to work()
    result: Any = None


@dataclass(frozen=True)
class WorkFailed:
    name: Any  # the job name given to work()
    error: str


@dataclass(frozen=True)
class WorkCancelled:
    name: Any  # the job name given to work()


def work(fn: Callable[[], Any], *, name: Hashable = "work", exclusive: bool = True) -> Work:
    """Effect: run `fn` in the background as the job `name`."""
    if not callable(fn):
        raise TypeError(f"work: expected a function with no arguments, got {type(fn).__name__}")
    return Work(fn, name, exclusive)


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
            emit(WorkProgress(job.name, next(result)))
    except StopIteration as done:
        return done.value
    result.close()
    return None


async def run_job(job: Work, stop: threading.Event, emit: Callable[[Any], Any]) -> Any:
    """Run the job to the end and return its result. `emit` must be safe to call from another thread."""
    if inspect.isasyncgenfunction(job.fn):
        async for value in job.fn():
            emit(WorkProgress(job.name, value))
        return None
    if inspect.iscoroutinefunction(job.fn):
        return await job.fn()
    return await asyncio.to_thread(_drain, job, stop, emit)


def run_job_now(job: Work) -> list[Any]:
    """Run the job to the end without an event loop (used by the Tester) and return its messages."""
    out: list[Any] = []
    try:
        result = asyncio.run(run_job(job, threading.Event(), out.append))
    except Exception as e:
        return [*out, WorkFailed(job.name, f"{type(e).__name__}: {e}")]
    return [*out, WorkDone(job.name, result)]
