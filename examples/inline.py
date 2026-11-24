"""Inline mode: small UIs in the middle of a plain script, drawn below the prompt.

Each one takes only the rows it needs, stays in the scrollback when it ends and hands back its
final model, so the script goes on with a plain `print`.

    uv run examples/inline.py
"""

import time

from tuitela import Button, Model, Progress, Text, Update, WorkDone, WorkProgress, col, markup, row, work
from tuitela.core.app import Quit, run_inline
from tuitela.widgets.lists import ListView

# ---------------------------------------------------------------- confirm


class Confirm(Model):
    question: str = ""
    yes: bool = True
    answer: bool | None = None


confirm_update = Update()


@confirm_update.key("left", "right", "tab", "shift+tab", help="switch")
def switch(m: Confirm) -> Confirm:
    return m.set(yes=not m.yes)


@confirm_update.key("enter", help="answer")
def answer(m: Confirm) -> Confirm:
    raise Quit(m.set(answer=m.yes))


@confirm_update.key("y")
def say_yes(m: Confirm) -> Confirm:
    raise Quit(m.set(yes=True, answer=True))


@confirm_update.key("n", "esc")
def say_no(m: Confirm) -> Confirm:
    raise Quit(m.set(yes=False, answer=False))


def confirm_view(m: Confirm):
    if m.answer is not None:
        return markup(f"[bold]?[/] {m.question} [$primary]{'yes' if m.answer else 'no'}[/]")
    return row(markup(f"[bold $primary]?[/] {m.question}  "), Button("Yes", focused=m.yes, variant="primary"),
               Text(" "), Button("No", focused=not m.yes))


# ---------------------------------------------------------------- picker


class Pick(Model):
    question: str = ""
    options: tuple = ()
    index: int = 0
    chosen: str | None = None


pick_update = Update()


@pick_update.key("up", "k", help="up")
def pick_up(m: Pick) -> Pick:
    return m.set(index=max(0, m.index - 1))


@pick_update.key("down", "j", help="down")
def pick_down(m: Pick) -> Pick:
    return m.set(index=min(len(m.options) - 1, m.index + 1))


@pick_update.key("enter", help="choose")
def choose(m: Pick) -> Pick:
    raise Quit(m.set(chosen=m.options[m.index]))


@pick_update.key("esc", help="cancel")
def give_up(m: Pick) -> Pick:
    raise Quit(m)


def pick_view(m: Pick):
    if m.chosen is not None:
        return markup(f"[bold]?[/] {m.question} [$primary]{m.chosen}[/]")
    return col(markup(f"[bold $primary]?[/] {m.question}"), ListView(m.options, m.index),
               pick_update.help())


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


job_update = Update()


@job_update.on(WorkProgress)
def progressed(m: Job, msg: WorkProgress) -> Job:
    return m.set(done=msg.value)


@job_update.on(WorkDone)
def finished(m: Job, msg: WorkDone) -> Job:
    raise Quit(m.set(done=1.0, result=msg.result))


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
    job = run_inline(Job(), job_update, job_view, init=work(download))
    print(f"downloaded: {job.result}")
