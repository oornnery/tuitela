"""Question dialogs: confirm, choose, prompt and alert.

    return m, confirm("Remove?", on_yes=remove)                  # remove(m); esc or "Cancel": on_no
    return m, choose("Save changes?", ["Save", "Discard"], on_pick=done)    # done(m, option)
    return m, prompt("Name:", on_submit=rename)                  # rename(m, text)
    return m, alert("Saved.", title="Done")                      # any key closes it

Each one is a modal screen (`dialog`) with real widgets: buttons, an input.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from ...core.effects import FocusOn, Pop, Push, Send, answer, dialog, focus
from ...core.keys import Key
from ...core.state import Field, Model
from ...core.update import Update
from ...layout.overlay import Modal
from ...layout.stack import row, spacer
from ...render.node import Text
from ..frame.footer import Help
from ..input.button import Button
from ..input.field import Input

DIALOG_WIDTH = 56
CHOICE_WIDTH = 72
CHOICE_BUTTON = 9  # columns of a choice button besides its option: "1. ", the brackets and padding, the gap
DIALOG_FRAME = 4  # the border and padding of a dialog
BUTTON_PAD = 4  # columns around a button's label
BUTTON_MIN = 10


class Confirm(Model):
    question: str = ""
    title: str = ""
    yes: str = "Yes"
    no: str = "Cancel"
    danger: bool = False


def _button_width(label: str) -> int:
    return max(BUTTON_MIN, len(label) + BUTTON_PAD)


def _confirm_view(c: Confirm) -> Modal:
    return Modal(
        Text(c.question, align="center"),
        Text(""),
        row(
            spacer(),
            Button(c.yes, variant="error" if c.danger else "primary", width=_button_width(c.yes), key="yes",
                   on_click=_said_yes),
            Button(c.no, width=_button_width(c.no), key="no", on_click=_said_no),
            spacer(),
            gap=2,
        ),
        title=c.title,
        title_align="center",
        width=DIALOG_WIDTH,
    )


def _said_yes(c: Confirm) -> tuple[Confirm, Pop]:
    return c, answer("yes")


def _said_no(c: Confirm) -> tuple[Confirm, Pop]:
    return c, answer("no")


def _to_yes(c: Confirm) -> tuple[Confirm, FocusOn]:
    return c, focus("yes")


def _to_no(c: Confirm) -> tuple[Confirm, FocusOn]:
    return c, focus("no")


def _confirm_update(also: tuple[str, ...]) -> Update:
    update = Update()
    update.key("y", *also)(_said_yes)
    if "n" not in also:
        update.key("n")(_said_no)
    update.key("left")(_to_yes)
    update.key("right")(_to_no)
    return update


def confirm(question: str, *, title: str = "Confirm", yes: str = "Yes", no: str = "Cancel",
            on_yes: Callable | None = None, on_no: Callable | None = None,
            danger: bool = False, also: tuple[str, ...] = ()) -> Push:
    """Yes/no question: calls `on_yes(model)` or `on_no(model)` (esc too). `also`: extra keys that confirm."""
    return dialog(Confirm(question, title, yes, no, danger), _confirm_view, _confirm_update(tuple(also)),
                  focus="no", on_yes=on_yes, on_no=on_no, on_cancel=on_no)


class Choice(Model):
    question: str = ""
    options: tuple[str, ...] = ()
    title: str = ""
    body: tuple = ()


def _choice_view(c: Choice) -> Modal:
    buttons = [Button(f"{i + 1}. {o}", key=("option", i), on_click=_chosen, value=o) for i, o in enumerate(c.options)]
    return Modal(
        Text(c.question),
        *c.body,
        Text(""),
        row(*buttons, gap=2),
        Text(""),
        Help([("←/→", "choose"), ("enter", "confirm"), ("1-9", "shortcut"), ("esc", "cancel")], wrap=False),
        title=c.title,
        width=max(CHOICE_WIDTH, sum(len(o) + CHOICE_BUTTON for o in c.options) + DIALOG_FRAME),
    )


def _chosen(c: Choice, option: str) -> tuple[Choice, Pop]:
    return c, answer("pick", option)


def _numbered(c: Choice, key: Key) -> tuple[Choice, Pop] | None:
    i = int(key.name) - 1
    return (c, answer("pick", c.options[i])) if i < len(c.options) else None


def _previous(c: Choice) -> tuple[Choice, Send]:
    return c, Send(Key("shift+tab"))  # the arrows move the focus between the buttons, as tab does


def _next(c: Choice) -> tuple[Choice, Send]:
    return c, Send(Key("tab"))


_CHOICE = Update()
_CHOICE.key("left", "up")(_previous)
_CHOICE.key("right", "down")(_next)
_CHOICE.key(*"123456789")(_numbered)


def _nodes(body: Sequence[Any]) -> tuple:
    return tuple(Text(b) if isinstance(b, str) else b for b in body)


def choose(question: str, options: Sequence[str], *, title: str = "Choose", on_pick: Callable | None = None,
           on_cancel: Callable | None = None, body: Sequence[Any] = (), default: int = 0) -> Push:
    """Several options as buttons: calls `on_pick(model, option)` or `on_cancel(model)`."""
    if not options:
        raise ValueError("choose: pass at least one option")
    return dialog(Choice(question, tuple(options), title, _nodes(body)), _choice_view, _CHOICE,
                  focus=("option", default), on_pick=on_pick, on_cancel=on_cancel)


class Prompt(Model):
    question: str = ""
    field: Field = Field()
    placeholder: str = ""
    title: str = ""


def _prompt_view(p: Prompt) -> Modal:
    return Modal(
        Text(p.question),
        Text(""),
        Input(p.field, placeholder=p.placeholder, on_submit=_submitted, style="on $bg"),
        Text(""),
        Help([("enter", "confirm"), ("esc", "cancel")], wrap=False),
        title=p.title,
        width=DIALOG_WIDTH,
    )


def _submitted(p: Prompt, text: str) -> tuple[Prompt, Pop]:
    return p, answer("submit", text)


def prompt(question: str, *, title: str = "", text: str = "", placeholder: str = "",
           on_submit: Callable | None = None, on_cancel: Callable | None = None) -> Push:
    """A line of text, starting with `text`: calls `on_submit(model, text)` or `on_cancel(model)`."""
    return dialog(Prompt(question, Field(text), placeholder, title), _prompt_view,
                  on_submit=on_submit, on_cancel=on_cancel)


class Alert(Model):
    body: tuple = ()
    title: str = ""
    width: int = 60


def _alert_view(a: Alert) -> Modal:
    return Modal(*a.body, Text(""), Text("press any key to close", style="$muted", align="right"),
                 title=a.title, width=a.width)


def _closed(a: Alert) -> tuple[Alert, Pop]:
    return a, Pop()


_ALERT = Update()
_ALERT.on(Key)(_closed)


def alert(*body: Any, title: str = "", width: int = 60, on_close: Callable | None = None) -> Push:
    """Informational modal; closes on any key and calls `on_close(model)`."""
    return dialog(Alert(_nodes(body), title, width), _alert_view, _ALERT, on_cancel=on_close)
