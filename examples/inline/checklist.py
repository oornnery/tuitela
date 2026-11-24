"""Choose several options: space toggles (or a click), a all, n none, enter confirms."""

from tuitela import Footer, Model, MultiSelect, MultiSelectState, Quit, Update, col, markup, run_inline


class Checklist(Model):
    question: str = ""
    options: tuple[str, ...] = ()
    marks: MultiSelectState = MultiSelectState()
    chosen: tuple[str, ...] | None = None


update = Update()


@update.key("enter", help="confirm")
def confirm(m: Checklist) -> Checklist:
    raise Quit(m.set(chosen=tuple(o for i, o in enumerate(m.options) if i in m.marks.chosen)))


@update.key("esc", help="cancel")
def cancel(m: Checklist) -> Checklist:
    raise Quit(m)


def view(m: Checklist):
    if m.chosen is not None:
        return markup(f"[bold]?[/] {m.question} [$primary]{', '.join(m.chosen) or 'none'}[/]")
    count = f"[$muted]{len(m.marks.chosen)} of {len(m.options)}[/]"
    return col(markup(f"[bold $primary]?[/] {m.question}  {count}"), MultiSelect(m.marks, m.options), Footer())


def ask(question: str, options: tuple[str, ...]) -> tuple[str, ...] | None:
    return run_inline(Checklist(question=question, options=options), update, view).chosen


def demo() -> None:
    print(f"installing: {ask('Which extras?', ('docs', 'tests', 'images', 'terminal', 'chat'))}")
