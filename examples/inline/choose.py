"""Pick one option from a list: ↑/↓ and enter, or a click."""

from tuitela import Footer, List, Model, Quit, Update, markup, run_inline


class Choose(Model):
    question: str = ""
    options: tuple[str, ...] = ()
    chosen: str | None = None
    cancelled: bool = False


update = Update()


def pick(m: Choose, option: str) -> Choose:
    raise Quit(m.set(chosen=option))


@update.key("esc", "q", "ctrl+c", help="cancel")
def cancel(m: Choose) -> Choose:
    raise Quit(m.set(cancelled=True))


def view(m: Choose):
    if m.cancelled:
        yield markup(f"[bold]?[/] {m.question} [$muted]cancelled[/]")
        return
    if m.chosen is not None:
        yield markup(f"[bold]?[/] {m.question} [$primary]{m.chosen}[/]")
        return
    yield markup(f"[bold $primary]?[/] {m.question}")
    yield List(m.options, on_pick=pick)
    yield Footer()


def ask(question: str, options: tuple[str, ...]) -> str | None:
    return run_inline(Choose(question=question, options=options), update, view).chosen


def demo() -> None:
    chosen = ask("Pick a theme", ("tokyo-night", "nord", "gruvbox", "dracula"))
    print("nothing picked" if chosen is None else f"picked: {chosen}")
