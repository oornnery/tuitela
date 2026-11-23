"""Workers: background jobs with progress and cancel. They keep running while you visit other pages."""

from __future__ import annotations

import time

from ... import (
    Button,
    Click,
    Model,
    Panel,
    Progress,
    Text,
    Update,
    WorkCancelled,
    WorkDone,
    WorkFailed,
    WorkProgress,
    cancel,
    col,
    row,
    work,
)
from ..page import Ctx, Page

STEPS = 40
STEP_SECONDS = 0.15
PRIME_LIMIT = 60_000
JOBS = ("download", "primes")


def download():
    """A slow job that reports progress: every `yield` becomes a WorkProgress message."""
    for step in range(1, STEPS + 1):
        time.sleep(STEP_SECONDS)
        yield step / STEPS
    return f"{STEPS} chunks"


def primes() -> str:
    """CPU-heavy work in a thread: the screen stays responsive meanwhile."""
    found = [n for n in range(2, PRIME_LIMIT) if all(n % d for d in range(2, int(n**0.5) + 1))]
    return f"{len(found):,} primes below {PRIME_LIMIT:,}"


WORK = {"download": download, "primes": primes}


class State(Model):
    progress: float = 0.0
    status: tuple[tuple[str, str], ...] = (("download", "idle"), ("primes", "idle"))

    def say(self, job: str, text: str) -> State:
        return self.set(status=tuple((name, text if name == job else old) for name, old in self.status))


def view(s: State, ctx: Ctx):
    status = dict(s.status)
    return col(
        Panel(row(Text("download ", style="bold"), Progress(s.progress, label=True, grow=1)),
              Text(status["download"], style="$muted"), title="generator job: progress"),
        Panel(Text(status["primes"], style="$muted"), title="thread job: heavy computation"),
        row(Button("Download (d)", variant="primary", id="download"), Button("Primes (p)", id="primes"),
            Button("Cancel (c)", variant="error", id="cancel"), gap=2),
        Text("start a job and open another page: it keeps running, and the result is here when you come back",
             style="$muted"),
        gap=1,
    )


update = Update()


def start(s: State, job: str):
    fresh = s.set(progress=0.0) if job == "download" else s
    return fresh.say(job, "running…"), work(WORK[job], name=job)


@update.key("d", "p", help="start a job")
def by_key(s: State, key):
    return start(s, "download" if key.name == "d" else "primes")


@update.on(Click, target=lambda t: t in JOBS)
def by_click(s: State, msg: Click):
    return start(s, msg.target)


@update.key("c", help="cancel")
def cancel_all(s: State):
    return s, [cancel(job) for job in JOBS]


update.on(Click, target="cancel")(cancel_all)


@update.on(WorkProgress, name="download")
def progressed(s: State, msg: WorkProgress) -> State:
    return s.set(progress=msg.value)


@update.on(WorkDone, name=lambda n: n in JOBS)
def done(s: State, msg: WorkDone) -> State:
    return s.say(msg.name, f"done: {msg.result}")


@update.on(WorkFailed, name=lambda n: n in JOBS)
def failed(s: State, msg: WorkFailed) -> State:
    return s.say(msg.name, f"failed: {msg.error}")


@update.on(WorkCancelled, name=lambda n: n in JOBS)
def cancelled(s: State, msg: WorkCancelled) -> State:
    return s.say(msg.name, "cancelled")


PAGE = Page("Workers", "App", "background jobs with progress and cancel", view, '''
return m, work(download, name="download")       # function, generator, async function or async generator
@update.on(WorkProgress, name="download")       # each yield;  WorkDone has the result, WorkFailed the error
return m, cancel("download")                    # then WorkCancelled("download") arrives
''', State(), update, background=True)
