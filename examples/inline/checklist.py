"""Choose several options: space toggles (or a click), a all, n none, enter confirms."""

from tuitela import Footer, List, ListState, Model, Quit, Update, markup, run_inline


class Checklist(Model):
    question: str = ""
    marks: ListState = ListState()  # the options; `chosen` holds the checked ones
    chosen: tuple[str, ...] | None = None
    cancelled: bool = False


update = Update()


@update.key("enter", help="confirm")
def confirm(m: Checklist) -> Checklist:
    raise Quit(m.set(chosen=m.marks.chosen_items))


@update.key("esc", "q", "ctrl+c", help="cancel")
def cancel(m: Checklist) -> Checklist:
    raise Quit(m.set(cancelled=True))


def view(m: Checklist):
    if m.cancelled:
        yield markup(f"[bold]?[/] {m.question} [$muted]cancelled[/]")
        return
    if m.chosen is not None:
        yield markup(f"[bold]?[/] {m.question} [$primary]{', '.join(m.chosen) or 'none'}[/]")
        return
    count = f"[$muted]{len(m.marks.chosen)} of {len(m.marks)}[/]"
    yield markup(f"[bold $primary]?[/] {m.question}  {count}")
    yield List(m.marks, multi=True)
    yield Footer()


def ask(question: str, options: tuple[str, ...]) -> tuple[str, ...] | None:
    return run_inline(Checklist(question=question, marks=ListState(options)), update, view).chosen


def demo() -> None:
    chosen = ask("Which extras?", ("docs", "tests", "images", "terminal", "chat"))
    print(f"installing: {', '.join(chosen)}" if chosen else "installing no extras")
