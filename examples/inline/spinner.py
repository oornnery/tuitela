"""A spinner while a job runs (no progress to show): it spins by itself until the job ends."""

import time

from tuitela import Model, Quit, Row, Spinner, Text, Update, fx, markup, run_inline

BUILD_SECONDS = 1.5


class Build(Model):
    result: str | None = None
    error: str | None = None


def build() -> str:
    time.sleep(BUILD_SECONDS)
    return "dist/app-1.0.tar.gz"


def built(m: Build, result: str) -> Build:
    raise Quit(m.set(result=result))


def failed(m: Build, error: str) -> Build:
    raise Quit(m.set(error=error))


def start():
    return fx.work(build, on_done=built, on_error=failed)


def view(m: Build):
    if m.error:
        yield markup(f"[$error]✗ build failed[/] {m.error}")
    elif m.result:
        yield markup(f"[$success]✓ built[/] {m.result}")
    else:
        with Row():
            yield Spinner()
            yield Text(" building the package…", style="$muted")


def demo() -> None:
    final = run_inline(Build(), Update(), view, init=start())
    print(f"artifact: {final.result}" if final.result else f"no artifact: {final.error or 'stopped'}")
