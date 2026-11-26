"""Workers: background jobs with progress, errors and cancel. They keep running while you visit other pages."""

from __future__ import annotations

import time

from .... import Button, Col, Model, Panel, Progress, Row, Text, Update, Wrap, fx
from ...page import Page

STEPS = 40
STEP_SECONDS = 0.15
PRIME_LIMIT = 60_000
FAIL_AFTER = 8  # steps the failing job takes before it raises
JOBS = ("download", "primes", "flaky")


def download():
    """A slow job that reports progress: every `yield` calls `on_progress`."""
    for step in range(1, STEPS + 1):
        time.sleep(STEP_SECONDS)
        yield step / STEPS
    return f"{STEPS} chunks"


def primes() -> str:
    """CPU-heavy work in a thread: the screen stays responsive meanwhile."""
    found = [n for n in range(2, PRIME_LIMIT) if all(n % d for d in range(2, int(n**0.5) + 1))]
    return f"{len(found):,} primes below {PRIME_LIMIT:,}"


def flaky():
    """A job that fails half way: its exception calls `on_error` and the app keeps running."""
    for step in range(1, FAIL_AFTER + 1):
        time.sleep(STEP_SECONDS)
        yield step / STEPS
    raise ConnectionError("the server went away (failing on purpose)")


class State(Model):
    progress: float = 0.0
    status: tuple[tuple[str, str], ...] = tuple((job, "idle") for job in JOBS)

    def say(self, job: str, text: str) -> State:
        return self.set(status=tuple((name, text if name == job else old) for name, old in self.status))


def progressed(s: State, value: float) -> State:
    return s.set(progress=value)


def downloaded(s: State, result: str) -> State:
    return s.say("download", f"done: {result}")


def counted(s: State, result: str) -> State:
    return s.say("primes", f"done: {result}")


def failed(s: State, error: str) -> State:
    return s.say("flaky", f"failed: {error}")


def download_cancelled(s: State) -> State:
    return s.say("download", "cancelled")


def primes_cancelled(s: State) -> State:
    return s.say("primes", "cancelled")


def flaky_cancelled(s: State) -> State:
    return s.say("flaky", "cancelled")


def start(s: State, job: str):
    """Starting a job that is running replaces it (exclusive, the default)."""
    match job:
        case "download":
            cmd = fx.work(download, name=job, on_progress=progressed, on_done=downloaded,
                       on_cancel=download_cancelled)
        case "primes":
            cmd = fx.work(primes, name=job, on_done=counted, on_cancel=primes_cancelled)
        case _:
            cmd = fx.work(flaky, name=job, on_progress=progressed, on_error=failed, on_cancel=flaky_cancelled)
    return s.set(progress=0.0 if job != "primes" else s.progress).say(job, "running…"), cmd


update = Update()


@update.key("d", help="download")
def start_download(s: State):
    return start(s, "download")


@update.key("p", help="primes")
def start_primes(s: State):
    return start(s, "primes")


@update.key("f", help="failing job")
def start_flaky(s: State):
    return start(s, "flaky")


@update.key("c", help="cancel")
def cancel_all(s: State):
    return s, [fx.cancel(job) for job in JOBS]


def view(s: State):
    status = dict(s.status)
    with Col(gap=1):
        with Panel(title="generator jobs: on_progress, on_error"):
            yield Row(Text("progress ", style="bold"), Progress(s.progress, label=True, grow=1))
            yield Text(f"download: {status['download']}", style="$muted")
            yield Text(f"flaky: {status['flaky']}", style="$muted")
        with Panel(title="thread job: heavy computation, on_done"):
            yield Text(status["primes"], style="$muted")
        with Wrap(gap=2, line_gap=1):
            yield Button("Download (d)", variant="primary", on_click=start, value="download")
            yield Button("Primes (p)", on_click=start, value="primes")
            yield Button("Failing job (f)", variant="warning", on_click=start, value="flaky")
            yield Button("Cancel (c)", variant="error", on_click=cancel_all)
        yield Text("start a job and open another page: it keeps running, and the result is here when you come back",
                   style="$muted")


PAGE = Page("Workers", "App", "background jobs with progress, errors and cancel", view, '''
return m, fx.work(download, name="download", on_progress=step,  # each yield
               on_done=done, on_error=failed, on_cancel=stopped)
def step(m, value): ...        def failed(m, error): ...    # "Type: message"
return m, fx.cancel("download")  # on_cancel runs; the same name again replaces it
''', State(), update)
