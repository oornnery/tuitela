"""Inline mode: small UIs in the middle of a plain script, drawn below the prompt.

Each one takes only the rows it needs, stays in the scrollback when it ends and hands back its
final model, so the script goes on with a plain `print`.

    uv run examples/inline.py
"""

import time

from tuitela import Button, Footer, List, Model, Progress, Quit, Text, Update, col, focus, markup, row, run_inline, work

# ---------------------------------------------------------------- confirm


class Confirm(Model):
    question: str = ""
    answer: bool | None = None


confirm_update = Update()


@confirm_update.key("y")
def say_yes(m: Confirm) -> Confirm:
    raise Quit(m.set(answer=True))


@confirm_update.key("n", "esc")
def say_no(m: Confirm) -> Confirm:
    raise Quit(m.set(answer=False))


@confirm_update.key("left")
def to_yes(m: Confirm):
    return m, focus("yes")


@confirm_update.key("right")
def to_no(m: Confirm):
    return m, focus("no")


def confirm_view(m: Confirm):
    if m.answer is not None:
        return markup(f"[bold]?[/] {m.question} [$primary]{'yes' if m.answer else 'no'}[/]")
    return row(markup(f"[bold $primary]?[/] {m.question}  "),
               Button("Yes", on_click=say_yes, variant="primary", key="yes"), Text(" "),
               Button("No", on_click=say_no, key="no"))


# ---------------------------------------------------------------- picker


class Pick(Model):
    question: str = ""
    options: tuple = ()
    chosen: str | None = None


pick_update = Update()


def choose(m: Pick, option: str) -> Pick:
    raise Quit(m.set(chosen=option))


@pick_update.key("esc", help="cancel")
def give_up(m: Pick) -> Pick:
    raise Quit(m)


def pick_view(m: Pick):
    if m.chosen is not None:
        return markup(f"[bold]?[/] {m.question} [$primary]{m.chosen}[/]")
    return col(markup(f"[bold $primary]?[/] {m.question}"), List(m.options, on_select=choose), Footer())


# ---------------------------------------------------------------- progress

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
    return work(download, on_progress=progressed, on_done=finished)


def job_view(m: Job):
    label = "[$success]done[/]" if m.result else "downloading"
    return row(markup(f"{label}  "), Progress(m.done, label=True, width=40))


if __name__ == "__main__":
    print("A plain script prints this line.")
    sure = run_inline(Confirm(question="Install the extras?"), confirm_update, confirm_view)
    print(f"answer: {sure.answer}")
    flavor = run_inline(Pick(question="Pick a theme", options=("tokyo-night", "nord", "gruvbox", "dracula")),
                        pick_update, pick_view)
    print(f"picked: {flavor.chosen}")
    job = run_inline(Job(), Update(), job_view, init=fetch())
    print(f"downloaded: {job.result}")
