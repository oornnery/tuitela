"""Dialogs: alert, confirm, choose, prompt, find (also as a command palette) and toast (placed with `App(toasts=)`,
with the time left with `toast_bar=True`), all with callbacks."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .... import Button, Col, ListGroup, Model, Text, Update, Wrap, fx, markup
from ....render.options import ToastKind
from ...page import Page

KINDS: tuple[ToastKind, ...] = ("info", "success", "warning", "error")
ACTIONS = (("a", "alert", "informative modal: on_close"), ("c", "confirm", "yes/no: on_yes, on_no, danger"),
           ("o", "choose", "options as buttons: on_pick, on_cancel"), ("p", "prompt", "asks for text: on_submit"),
           ("l", "commands", "find with ListGroup headers and notes"),
           ("f", "find", "fuzzy finder with a preview"),
           ("b", "boxed", "find(..., boxed=True): two boxes, no window"),
           ("n", "toast", "notification: kind, title, subtitle, seconds"))
FILES = ("src/app.py", "src/models/user.py", "tests/test_app.py", "docs/guide.md", "README.md")
COMMANDS = (ListGroup("File"), ("Save", "save", "ctrl+s"), ("Export", "export", "ctrl+e"),
            ListGroup("View"), ("Zoom in", "zoom in", "ctrl+="), ("Full screen", "full screen", "f11"))


class State(Model):
    reply: str = "none yet"
    name: str = ""
    toasts: int = 0


def answered(s: State, value: object = "closed") -> State:
    return s.set(reply=repr(value))


def yes(s: State) -> State:
    return s.set(reply="yes: deleted")


def no(s: State) -> State:
    return s.set(reply="no: kept")


def cancelled(s: State) -> State:
    return s.set(reply="cancelled")


def named(s: State, name: str) -> State:
    return s.set(reply=repr(name), name=name)


def preview(path: str) -> Text:
    return Text(f"preview of {path}")


def open_alert(s: State):
    return s, fx.alert("This is an alert(): a Modal that closes with any key.", title="Alert", on_close=answered)


def open_confirm(s: State):
    return s, fx.confirm("Delete the sample file?", yes="Delete", danger=True, on_yes=yes, on_no=no)


def open_choose(s: State):
    return s, fx.choose("How do you want to go on?", ["Save", "Discard", "Back"], title="Choose", on_pick=answered,
                     on_cancel=cancelled)


def open_prompt(s: State):
    return s, fx.prompt("What is your name?", title="Prompt", text=s.name, placeholder="your name", on_submit=named,
                     on_cancel=cancelled)


def open_commands(s: State):
    return s, fx.find(COMMANDS, title="Commands", on_pick=answered, on_cancel=cancelled)


def open_find(s: State):
    return s, fx.find(FILES, title="Find a file", preview=preview, on_pick=answered, on_cancel=cancelled)


def open_boxed(s: State):
    return s, fx.find(FILES, preview=preview, on_pick=answered, on_cancel=cancelled, boxed=True)


def open_toast(s: State):
    kind = KINDS[s.toasts % len(KINDS)]
    shown = f"{s.toasts + 1} shown"
    return s.set(toasts=s.toasts + 1), fx.toast(f"a toast of kind {kind}", kind, kind.capitalize(), subtitle=shown)


OPEN: dict[str, Callable[..., Any]] = {"a": open_alert, "c": open_confirm, "o": open_choose, "p": open_prompt,
                                       "l": open_commands, "f": open_find, "b": open_boxed,
                                       "n": open_toast}
update = Update.from_keys(OPEN)


def run(s: State, key: str):
    return OPEN[key](s)


def view(s: State):
    with Col(gap=1):
        yield Text("The App opens the dialog, handles its keys and calls your function with the answer.")
        with Wrap(gap=2, line_gap=1):
            for i, (k, name, _) in enumerate(ACTIONS):
                yield Button(f"{name} ({k})", variant="primary" if i == 0 else "default", on_click=run, value=k)
        yield markup(f"[$muted]last answer:[/] [bold]{s.reply}")
        for k, name, desc in ACTIONS:
            yield Text((f"  {k}  ", "bold $primary"), (f"{name:<10}", "bold"), (desc, "$muted"))


PAGE = Page("Dialogs", "App", "alert, confirm, choose, prompt, find, a command list and toast", view, '''
return m, fx.confirm("Delete?", danger=True, on_yes=delete, on_no=keep)  # delete(m)
return m, fx.choose("Go on?", ["Save", "Discard"], on_pick=went)  # went(m, option)
return m, fx.prompt("Name?", text=m.name, on_submit=rename)  # rename(m, text)
return m, fx.find((ListGroup("Docs"), *docs), preview=show, on_pick=open_file)
return m, fx.toast("3 files", "success", "Saved", subtitle="ctrl+z undoes")  # boxed
App(m, update, view, toasts="top-right", toast_bar=True)   # where they go; time left
''', State(), update)
