"""Masked fields: a date and a phone number. The fixed characters are typed for you; enter moves on, then checks."""

from datetime import date, datetime

from tuitela import Field, Input, Model, Quit, Row, Text, Update, fx, markup, run_inline

DATE_MASK, PHONE_MASK = "00/00/0000", "(000) 000-0000"


class Contact(Model):
    born: Field = Field()
    phone: Field = Field()
    error: str = ""
    done: bool = False
    cancelled: bool = False


update = Update()


def parse_date(text: str) -> date | None:
    try:
        return datetime.strptime(text, "%d/%m/%Y").date()
    except ValueError:
        return None


def next_field(m: Contact, _text: str):
    return m, fx.focus("phone")


def submit(m: Contact, _text: str):
    if parse_date(m.born.value) is None:
        return m.set(error="not a real date (dd/mm/yyyy)"), fx.focus("born")
    if len(m.phone.value) != len(PHONE_MASK):
        return m.set(error="the phone number is incomplete")
    raise Quit(m.set(done=True, error=""))


@update.key("ctrl+c")
def cancel(m: Contact) -> Contact:
    raise Quit(m.set(cancelled=True))


def view(m: Contact):
    if m.cancelled:
        yield markup("[bold]?[/] Contact [$muted]cancelled[/]")
        return
    if m.done:
        yield markup(f"[bold]?[/] born [$primary]{m.born.value}[/] · phone [$primary]{m.phone.value}[/]")
        return
    with Row():
        yield markup("[bold $primary]?[/] Date of birth ")
        yield Input(m.born, mask=DATE_MASK, on_submit=next_field, on_cancel=cancel, width=12)
    with Row():
        yield markup("[bold $primary]?[/] Phone         ")
        yield Input(m.phone, mask=PHONE_MASK, on_submit=submit, on_cancel=cancel, width=16)
    if m.error:
        yield Text(f"  ✗ {m.error}", style="$error")
    else:
        yield Text("  tab or enter moves on · esc cancels", style="$muted")


def ask() -> Contact:
    return run_inline(Contact(), update, view)


def demo() -> None:
    contact = ask()
    print(f"born {contact.born.value}, phone {contact.phone.value}" if contact.done else "skipped")
