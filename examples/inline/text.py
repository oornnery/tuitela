"""A line of text checked on enter: the error shows under the field until the text is valid."""

import re

from tuitela import Field, Input, Model, Quit, Text, Update, col, markup, row, run_inline

NAME = re.compile(r"[a-z][a-z0-9-]{2,19}")


class Ask(Model):
    question: str = ""
    draft: Field = Field()
    error: str = ""
    answer: str | None = None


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


def cancel(m: Ask) -> Ask:
    raise Quit(m)


def view(m: Ask):
    if m.answer is not None:
        return markup(f"[bold]?[/] {m.question} [$primary]{m.answer}[/]")
    field = Input(m.draft, placeholder="my-project", on_submit=submit, on_change=typed, on_cancel=cancel, grow=1)
    note = Text(f"  ✗ {m.error}", style="$error") if m.error else Text("  enter confirms · esc cancels", style="$muted")
    return col(row(markup(f"[bold $primary]?[/] {m.question} "), field), note)


def ask(question: str) -> str | None:
    return run_inline(Ask(question=question), Update(), view).answer


def demo() -> None:
    print(f"project: {ask('Project name?')}")
