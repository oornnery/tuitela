"""Dialogs: alert, confirm, choose, prompt, palette and toast, all as App effects."""

from __future__ import annotations

from ... import (
    Button,
    Cancelled,
    Click,
    Closed,
    Confirmed,
    Key,
    Model,
    Picked,
    Prompted,
    Rule,
    Text,
    Update,
    alert,
    choose,
    col,
    confirm,
    markup,
    palette,
    prompt,
    row,
    toast,
)
from ..page import Ctx, Page

KINDS = ("info", "success", "warning", "error")
ACTIONS = (("a", "alert", "informative modal"), ("c", "confirm", "yes/no question"),
           ("o", "choose", "several options as buttons"), ("p", "prompt", "asks for text"),
           ("l", "palette", "list with search"), ("n", "toast", "notification"))


class State(Model):
    reply: str = "none yet"
    toasts: int = 0


def view(s: State, ctx: Ctx):
    buttons = [Button(f"{name} ({k})", variant="primary" if i == 0 else "default", id=("action", k))
               for i, (k, name, _) in enumerate(ACTIONS)]
    return col(
        Text("Effects: the App opens the dialog, handles the keys and sends the answer as a message."),
        row(*buttons, gap=2),
        markup(f"[$muted]last answer:[/] [bold]{s.reply}"),
        Rule(),
        *(Text((f"  {k}  ", "bold $primary"), (f"{name:<8}", "bold"), (desc, "$muted")) for k, name, desc in ACTIONS),
        gap=1,
    )


update = Update()


def run(s: State, key: str):
    match key:
        case "a":
            return s, alert("This is an alert(): a Modal that closes with any key.", title="Alert", tag="a")
        case "c":
            return s, confirm("Delete the sample file?", yes="Delete", danger=True, tag="c")
        case "o":
            return s, choose("How do you want to go on?", ["Save", "Discard", "Back"], title="Choose", tag="o")
        case "p":
            return s, prompt("What is your name?", title="Prompt", placeholder="your name", tag="p")
        case "l":
            return s, palette([("apple", "fruit"), ("carrot", "vegetable"), ("rice", "grain"), ("banana", "fruit")],
                              title="Palette", tag="l")
        case "n":
            kind = KINDS[s.toasts % len(KINDS)]
            return s.set(toasts=s.toasts + 1), toast(f"a toast of kind {kind}", kind, kind.capitalize())
    return None


@update.key(*(k for k, _, _ in ACTIONS), help="open that letter's dialog")
def by_key(s: State, key: Key):
    return run(s, key.name)


@update.on(Click, target=("action", str))
def by_click(s: State, msg: Click):
    return run(s, msg.target[1])


@update.on((Confirmed, Cancelled, Prompted, Picked, Closed))
def reply(s: State, msg) -> State:
    return s.set(reply=repr(msg))


PAGE = Page("Dialogs", "App", "alert, confirm, choose, prompt, palette and toast as effects", view, '''
return m, confirm("Delete?", tag="delete")
@update.on(Confirmed, tag="delete")         # the answer arrives as a message
def delete(m): ...
return m, choose("Go on?", ["Save", "Discard"])   prompt("Name?")   toast("saved")
''', State(), update)
