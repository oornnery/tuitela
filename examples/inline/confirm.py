"""A yes/no question: y, n, ←/→ and enter, or a click on a button."""

from tuitela import Button, Model, Quit, Text, Update, focus, markup, row, run_inline


class Confirm(Model):
    question: str = ""
    answer: bool | None = None


update = Update()


@update.key("y")
def yes(m: Confirm) -> Confirm:
    raise Quit(m.set(answer=True))


@update.key("n", "esc")
def no(m: Confirm) -> Confirm:
    raise Quit(m.set(answer=False))


@update.key("left")
def to_yes(m: Confirm):
    return m, focus("yes")


@update.key("right")
def to_no(m: Confirm):
    return m, focus("no")


def view(m: Confirm):
    if m.answer is not None:
        return markup(f"[bold]?[/] {m.question} [$primary]{'yes' if m.answer else 'no'}[/]")
    return row(markup(f"[bold $primary]?[/] {m.question}  "),
               Button("Yes", on_click=yes, variant="primary", key="yes"), Text(" "),
               Button("No", on_click=no, key="no"), Text("  y/n", style="$muted"))


def ask(question: str) -> bool | None:
    return run_inline(Confirm(question=question), update, view).answer


def demo() -> None:
    print(f"answer: {ask('Install the extras?')}")
