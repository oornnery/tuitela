"""A progress bar for a background job: the worker yields its progress, the bar follows."""

import time

from tuitela import Model, Progress, Quit, Row, Update, fx, markup, run_inline

STEPS = 40
STEP_SECONDS = 0.03


class Job(Model):
    done: float = 0.0
    result: str | None = None


def download():
    for i in range(1, STEPS + 1):
        time.sleep(STEP_SECONDS)
        yield i / STEPS
    return f"{STEPS} files"


def progressed(m: Job, done: float) -> Job:
    return m.set(done=done)


def finished(m: Job, result: str) -> Job:
    raise Quit(m.set(done=1.0, result=result))


def fetch():
    """The download as a background job (a generator: each `yield` is its progress)."""
    return fx.work(download, on_progress=progressed, on_done=finished)


def view(m: Job):
    label = "[$success]✓ done[/]" if m.result else "downloading"
    with Row():
        yield markup(f"{label}  ")
        yield Progress(m.done, label=True, width=40)


def demo() -> None:
    result = run_inline(Job(), Update(), view, init=fetch()).result
    print("download stopped" if result is None else f"downloaded: {result}")
