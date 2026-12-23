"""A yes/no question: y, n, ←/→ and enter, or a click on a button. Leaving it (esc, q, ctrl+c) is a no."""

from tuitela import Button, Model, Quit, Row, Text, Update, fx, markup, run_inline


class Confirm(Model):
    question: str = ""
    answer: bool | None = None


update = Update()


@update.key("y")
def yes(m: Confirm) -> Confirm:
    raise Quit(m.set(answer=True))


@update.key("n", "esc", "q", "ctrl+c")
def no(m: Confirm) -> Confirm:
    raise Quit(m.set(answer=False))


@update.key("left")
def to_yes(m: Confirm):
    return m, fx.focus("yes")


@update.key("right")
def to_no(m: Confirm):
    return m, fx.focus("no")


def view(m: Confirm):
    if m.answer is not None:
        yield markup(f"[bold]?[/] {m.question} [$primary]{'yes' if m.answer else 'no'}[/]")
        return
    with Row():
        yield markup(f"[bold $primary]?[/] {m.question}  ")
        yield Button("Yes", on_click=yes, variant="primary", key="yes")
        yield Text(" ")
        yield Button("No", on_click=no, key="no")
        yield Text("  y/n", style="$muted")


def ask(question: str) -> bool | None:
    return run_inline(Confirm(question=question), update, view).answer


def demo() -> None:
    print("installing" if ask("Install the extras?") else "not installing")
