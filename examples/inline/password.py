"""A password: shown as dots, checked for length and never printed. Only its strength leaves the prompt."""

from tuitela import Field, Input, Model, Quit, Row, Text, Update, markup, run_inline

MIN_LENGTH = 8
DOTS = "•" * 8  # the final line shows a fixed number of dots: not even the length leaks into the scrollback
LEVELS = ("weak", "weak", "fair", "good", "strong")  # by how many kinds of character it mixes


class Secret(Model):
    draft: Field = Field()
    error: str = ""
    done: bool = False
    cancelled: bool = False


update = Update()


def strength(text: str) -> str:
    if len(text) < MIN_LENGTH:
        return "too short"
    kinds = (any(c.islower() for c in text), any(c.isupper() for c in text), any(c.isdigit() for c in text),
             any(not c.isalnum() for c in text))
    return LEVELS[sum(kinds)]


def submit(m: Secret, text: str):
    if len(text) < MIN_LENGTH:
        return m.set(error=f"at least {MIN_LENGTH} characters")
    raise Quit(m.set(done=True, error=""))


def typed(m: Secret, _text: str) -> Secret:
    return m.set(error="")


@update.key("ctrl+c")
def cancel(m: Secret) -> Secret:
    raise Quit(m.set(draft=Field(), cancelled=True))


def view(m: Secret):
    if m.cancelled:
        yield markup("[bold]?[/] Password [$muted]cancelled[/]")
        return
    if m.done:  # the last frame stays in the scrollback: dots only, never the text
        yield markup(f"[bold]?[/] Password [$primary]{DOTS}[/] [$muted]({strength(m.draft.value)})[/]")
        return
    with Row():
        yield markup("[bold $primary]?[/] Password ")
        yield Input(m.draft, password=True, on_submit=submit, on_change=typed, on_cancel=cancel, grow=1)
    if m.error:
        yield Text(f"  ✗ {m.error}", style="$error")
    else:
        yield Text(f"  {strength(m.draft.value)}", style="$muted")


def ask() -> str | None:
    """The password, for the caller to use (hash it, pass it on); None when cancelled."""
    final = run_inline(Secret(), update, view)
    return final.draft.value if final.done else None


def demo() -> None:
    secret = ask()
    print("no password set" if secret is None else f"password set ({strength(secret)})")  # never the text itself
