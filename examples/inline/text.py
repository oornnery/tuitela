"""A line of text checked on enter: the error shows under the field until the text is valid."""

import re

from tuitela import Field, Input, Model, Quit, Row, Text, Update, markup, run_inline

NAME = re.compile(r"[a-z][a-z0-9-]{2,19}")


class Ask(Model):
    question: str = ""
    draft: Field = Field()
    error: str = ""
    answer: str | None = None
    cancelled: bool = False


update = Update()


def problem(text: str) -> str:
    """Why `text` is not a valid project name ("" when it is)."""
    if not text:
        return "type a name"
    if not NAME.fullmatch(text):
        return "3-20 characters: lowercase letters, digits and -, starting with a letter"
    return ""


def submit(m: Ask, text: str):
    error = problem(text.strip())
    if error:
        return m.set(error=error)
    raise Quit(m.set(answer=text.strip()))


def typed(m: Ask, _text: str) -> Ask:
    return m.set(error="")


@update.key("ctrl+c")
def cancel(m: Ask) -> Ask:
    raise Quit(m.set(cancelled=True))


def view(m: Ask):
    if m.cancelled:
        yield markup(f"[bold]?[/] {m.question} [$muted]cancelled[/]")
        return
    if m.answer is not None:
        yield markup(f"[bold]?[/] {m.question} [$primary]{m.answer}[/]")
        return
    with Row():
        yield markup(f"[bold $primary]?[/] {m.question} ")
        yield Input(m.draft, placeholder="my-project", on_submit=submit, on_change=typed, on_cancel=cancel, grow=1)
    if m.error:
        yield Text(f"  ✗ {m.error}", style="$error")
    else:
        yield Text("  enter confirms · esc cancels", style="$muted")


def ask(question: str) -> str | None:
    return run_inline(Ask(question=question), update, view).answer


def demo() -> None:
    name = ask("Project name?")
    print("no project" if name is None else f"project: {name}")
