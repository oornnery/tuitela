"""Effects the App runs for you: return them as a cmd from `update`.

    return m, toast("saved", "success")
    return m, confirm("Remove?", on_yes=remove)     # remove(m) runs when the user confirms
    return m, prompt("Name:", on_submit=rename)     # rename(m, text)
    return m, focus("draft")                        # the widget over m.draft gets the focus; blur() clears it
    return m, push(Details(), details_view, on_close=closed)   # a screen above; pop(value) closes it
    return m, palette(["open", "save"], on_pick=run)    # run(m, label)
    return m, pick_theme()                          # preview while browsing
    return m, send(Msg())                           # delivers a message on the next cycle

Dialogs sit above the screen and receive keys and clicks while they are open; their answers call the callbacks.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from typing import Any

from ..layout.overlay import Modal
from ..layout.stack import row, spacer
from ..render.node import UNSET, Node, Text, key_path
from ..render.theme import SetTheme, current_theme
from ..widgets.data.list import Rows
from ..widgets.dialogs.theme import ThemePicker, theme_names
from ..widgets.frame.footer import Help
from ..widgets.input.button import Button
from ..widgets.input.field import Input
from .keys import Click, Key, MouseMove, Scroll
from .state import Field, clamp


class Effect:
    """Base of the effects handled by the App (they do not reach update)."""


@dataclass(frozen=True)
class Send(Effect):
    msg: Any


@dataclass(frozen=True)
class ShowToast(Effect):
    message: str
    kind: str = "info"
    title: str | None = None
    seconds: float = 3.0


@dataclass(frozen=True)
class Copy(Effect):
    """Copy text to the terminal clipboard (OSC 52)."""

    text: str


@dataclass(frozen=True)
class OpenDialog(Effect):
    dialog: Any


@dataclass(frozen=True)
class Call:
    """Message: call `fn(model)` or `fn(model, value)` (a callback of a dialog, worker or timer)."""

    fn: Callable
    value: Any = UNSET


@dataclass(frozen=True)
class FocusOn(Effect):
    """Give the focus to the widget whose state is at `path` (or whose `key=` is it)."""

    path: Hashable


@dataclass(frozen=True)
class Blur(Effect):
    """Take the focus away from every widget."""


@dataclass(frozen=True)
class Push(Effect):
    """Open a screen above the current one: its own model, view and update."""

    model: Any
    view: Callable
    update: Callable | None = None
    on_close: Callable | None = None


@dataclass(frozen=True)
class Pop(Effect):
    """Close the current screen; `value` goes to the `on_close` given to `push`."""

    value: Any = None


def focus(path: str) -> FocusOn:
    """Focus the widget whose state is at this field path ("draft", "page.form", "items.2") or whose `key=` it is.
    A path to a sub-model ("page") focuses the first widget drawn inside it (none there: no widget)."""
    return FocusOn(key_path(path))


def blur() -> Blur:
    return Blur()


def push(model: Any, view: Callable, update: Callable | None = None, *, on_close: Callable | None = None) -> Push:
    """Open a screen above the current one. Its widgets get their own focus; `pop(value)` closes it and calls
    `on_close(parent_model, value)` (or `on_close(parent_model)`)."""
    return Push(model, view, update, on_close)


def pop(value: Any = None) -> Pop:
    return Pop(value)


def send(msg: Any) -> Send:
    return Send(msg)


def copy(text: str) -> Copy:
    """Copy `text` to the clipboard (also works over SSH, if the terminal supports OSC 52)."""
    return Copy(text)


def toast(message: str, kind: str = "info", title: str | None = None, seconds: float = 3.0) -> ShowToast:
    return ShowToast(message, kind, title, seconds)


@dataclass(frozen=True)
class RunProgram(Effect):
    argv: tuple[str, ...]
    on_done: Callable | None = None  # (model, returncode)


def run(argv: Sequence[str], *, on_done: Callable | None = None) -> RunProgram:
    """Effect: hand the terminal to a program (an editor, a pager, a shell) until it ends, then take it back and
    draw again. `argv` is the command as a list (no shell). `on_done(model, returncode)` runs after it; the code
    is 127 when the program was not found, and None when nothing ran (headless, the Tester).

        return m, run([os.environ.get("EDITOR", "vi"), str(path)], on_done=edited)
    """
    if isinstance(argv, str) or not argv:
        raise ValueError("run: argv must be a non-empty list of strings, e.g. ['vim', 'notes.txt']")
    return RunProgram(tuple(str(a) for a in argv), on_done)


# ---------------------------------------------------------------- dialog callbacks


@dataclass(frozen=True)
class Change:
    """What the `settings` dialog passes to `on_change`: the setting's `key` and its new `value`."""

    key: str
    value: Any


@dataclass(frozen=True, eq=False)
class Reply:
    """The callbacks a dialog answers through (`on_pick=`, `on_cancel=`...)."""

    on_yes: Callable | None = None
    on_no: Callable | None = None
    on_pick: Callable | None = None
    on_submit: Callable | None = None
    on_cancel: Callable | None = None
    on_close: Callable | None = None
    on_change: Callable | None = None


def answer(reply: Reply, name: str, value: Any = UNSET) -> list[Call]:
    """What a dialog returns to run its callback `on_<name>` (nothing when it has none for that answer)."""
    fn = getattr(reply, f"on_{name}")
    return [] if fn is None else [Call(fn, value)]


# ---------------------------------------------------------------- dialogs
# handle(event) -> (dialog or None to close, [messages or effects])


@dataclass(frozen=True)
class ConfirmDialog:
    question: str
    title: str
    yes: str
    no: str
    reply: Reply
    danger: bool
    also: tuple[str, ...] = ()  # extra keys that confirm (e.g. ctrl+c again to quit)
    choice: int = 1  # 0 = yes, 1 = no (safe default)

    def handle(self, ev: Any):
        match ev:
            case Key(name="left" | "right" | "tab" | "shift+tab"):
                return replace(self, choice=1 - self.choice), []
            case Key(name="enter" | " "):
                return None, answer(self.reply, "yes" if self.choice == 0 else "no")
            case Key(name=name) if name in ("y", *self.also):
                return None, answer(self.reply, "yes")
            case Key(name="esc" | "n"):
                return None, answer(self.reply, "no")
            case Click(target=("dialog", "yes")):
                return None, answer(self.reply, "yes")
            case Click(target=("dialog", "no") | ("dialog", "backdrop")):
                return None, answer(self.reply, "no")
        return self, []

    def view(self) -> Node:
        return Modal(
            Text(self.question, align="center"),
            Text(""),
            row(
                spacer(),
                Button(self.yes, variant="error" if self.danger else "primary", focused=self.choice == 0,
                       width=max(10, len(self.yes) + 4), id=("dialog", "yes")),
                Button(self.no, focused=self.choice == 1, width=max(10, len(self.no) + 4), id=("dialog", "no")),
                spacer(),
                gap=2,
            ),
            title=self.title,
            title_align="center",
            width=56,
            id="dialog",
        )


@dataclass(frozen=True)
class ChoiceDialog:
    question: str
    options: tuple[str, ...]
    title: str
    reply: Reply
    body: tuple
    choice: int = 0

    def handle(self, ev: Any):
        n = len(self.options)
        match ev:
            case Key(name="left" | "shift+tab" | "up"):
                return replace(self, choice=(self.choice - 1) % n), []
            case Key(name="right" | "tab" | "down"):
                return replace(self, choice=(self.choice + 1) % n), []
            case Key(name="enter" | " "):
                return None, answer(self.reply, "pick", self.options[self.choice])
            case Key(name=d) if d.isdigit() and 1 <= int(d) <= n:
                return None, answer(self.reply, "pick", self.options[int(d) - 1])
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, answer(self.reply, "cancel")
            case Click(target=("dialog-option", int(i))):
                return None, answer(self.reply, "pick", self.options[i])
        return self, []

    def view(self) -> Node:
        buttons = [Button(f"{i + 1}. {o}", focused=i == self.choice, id=("dialog-option", i))
                   for i, o in enumerate(self.options)]
        return Modal(
            Text(self.question),
            *self.body,
            Text(""),
            row(*buttons, gap=2),
            Text(""),
            Help([("←/→", "choose"), ("enter", "confirm"), ("1-9", "shortcut"), ("esc", "cancel")], wrap=False),
            title=self.title,
            width=72,
            id="dialog",
        )


@dataclass(frozen=True)
class PromptDialog:
    question: str
    title: str
    field: Field
    placeholder: str
    reply: Reply

    def handle(self, ev: Any):
        match ev:
            case Key(name="enter"):
                return None, answer(self.reply, "submit", self.field.value)
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, answer(self.reply, "cancel")
            case Key():
                return replace(self, field=self.field.handle(ev)), []
        return self, []

    def view(self) -> Node:
        return Modal(
            Text(self.question),
            Text(""),
            Input(self.field, placeholder=self.placeholder, focused=True, style="on $bg"),
            Text(""),
            Help([("enter", "confirm"), ("esc", "cancel")], wrap=False),
            title=self.title,
            width=56,
            id="dialog",
        )


@dataclass(frozen=True)
class AlertDialog:
    body: tuple
    title: str
    width: int
    reply: Reply

    def handle(self, ev: Any):
        match ev:
            case Key() | Click(target=("dialog", "backdrop")):
                return None, answer(self.reply, "close")
        return self, []

    def view(self) -> Node:
        return Modal(*self.body, Text(""), Text("press any key to close", style="$muted", align="right"),
                     title=self.title, width=self.width, id="dialog")


def fuzzy(query: str, text: str) -> int | None:
    """Score `text` if it contains the letters of `query` in order (lower = better); None if it does not."""
    if not query:
        return 0
    q, t = query.lower(), text.lower()
    if q in t:
        return t.index(q)
    pos = score = 0
    for ch in q:
        found = t.find(ch, pos)
        if found < 0:
            return None
        score += found - pos
        pos = found + 1
    return 100 + score


PALETTE_STEPS = {"up": -1, "down": 1, "pgup": -10, "pgdn": 10}


@dataclass(frozen=True)
class PaletteDialog:
    items: tuple[tuple[str, str], ...]  # (label, description)
    title: str
    reply: Reply
    field: Field = Field()
    sel: int = 0  # marked row among the matches
    rows: int = 10

    def _start(self, found: list) -> int:
        sel = min(self.sel, max(0, len(found) - 1))
        return max(0, sel - self.rows + 1)

    def _to(self, i: int, found: list) -> PaletteDialog:
        return replace(self, sel=clamp(i, 0, len(found) - 1))

    def matches(self) -> list[tuple[str, str]]:
        scored = [(s, i) for i in self.items if (s := fuzzy(self.field.value, i[0] + " " + i[1])) is not None]
        return [i for _, i in sorted(scored, key=lambda p: p[0])]

    def handle(self, ev: Any):
        found = self.matches()
        match ev:
            case Key(name="enter") if found:
                return None, answer(self.reply, "pick", found[min(self.sel, len(found) - 1)][0])
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, answer(self.reply, "cancel")
            case Key(name="up" | "down" | "pgup" | "pgdn" as name):
                return self._to(self.sel + PALETTE_STEPS[name], found), []
            case Key(name="home"):
                return self._to(0, found), []
            case Key(name="end"):
                return self._to(len(found) - 1, found), []
            case Key():
                return replace(self, field=self.field.handle(ev), sel=0), []
            case Click(target=("dialog-item", int(i))) if i + self._start(found) < len(found):
                return None, answer(self.reply, "pick", found[i + self._start(found)][0])
            case Scroll(delta=d):
                return self._to(self.sel + d, found), []
            case MouseMove(target=("dialog-item", int(i))):
                return self._to(i + self._start(found), found), []
        return self, []

    def view(self) -> Node:
        found = self.matches()
        sel = min(self.sel, max(0, len(found) - 1))
        start = self._start(found)
        width = max((len(lbl) for lbl, _ in found), default=10) + 3
        items = found[start : start + self.rows]
        body = (Rows(items, sel - start, render=partial(_palette_row, width), marker=" ", id="dialog-item")
                if items else Text("nothing found", style="$muted"))
        return Modal(
            row(Text("› ", style="$primary"), Input(self.field, placeholder="search…", focused=True, grow=1)),
            Text(""),
            body,
            title=self.title,
            width=64,
            id="dialog",
        )


def _palette_row(width: int, item: tuple[str, str]) -> Text:
    return Text((item[0].ljust(width), "bold"), (item[1], "$muted"))


@dataclass(frozen=True)
class ThemeDialog:
    reply: Reply
    before: str
    sel: int

    def _go(self, i: int):
        names = theme_names()
        i = clamp(i, 0, len(names) - 1)
        return replace(self, sel=i), ([SetTheme(names[i])] if i != self.sel else [])

    def handle(self, ev: Any):
        names = theme_names()
        match ev:
            case Key(name="up" | "k"):
                return self._go(self.sel - 1)
            case Key(name="down" | "j"):
                return self._go(self.sel + 1)
            case Key(name="enter" | " "):
                return None, answer(self.reply, "pick", names[self.sel])
            case Key(name="esc" | "q") | Click(target=("themes", "backdrop")):
                return None, [SetTheme(self.before), *answer(self.reply, "cancel")]
            case MouseMove(target=("themes", int(i))):
                return self._go(i)
            case Click(target=("themes", int(i))):
                dialog, out = self._go(i)
                return None, [*out, *answer(self.reply, "pick", names[dialog.sel])]
        return self, []

    def view(self) -> Node:
        return ThemePicker(self.sel, active=self.before)


def alert(*body: Any, title: str = "", width: int = 60, on_close: Callable | None = None) -> OpenDialog:
    """Informational modal; closes on any key and calls `on_close(model)`."""
    return OpenDialog(AlertDialog(tuple(Text(b) if isinstance(b, str) else b for b in body), title, width,
                                  Reply(on_close=on_close)))


def confirm(question: str, *, title: str = "Confirm", yes: str = "Yes", no: str = "Cancel",
            on_yes: Callable | None = None, on_no: Callable | None = None,
            danger: bool = False, also: tuple[str, ...] = ()) -> OpenDialog:
    """Yes/no question: calls `on_yes(model)` or `on_no(model)`. `also`: extra keys that confirm."""
    return OpenDialog(ConfirmDialog(question, title, yes, no, Reply(on_yes=on_yes, on_no=on_no), danger, also))


def choose(question: str, options: Sequence[str], *, title: str = "Choose", on_pick: Callable | None = None,
           on_cancel: Callable | None = None, body: Sequence[Any] = (), default: int = 0) -> OpenDialog:
    """Several options as buttons: calls `on_pick(model, option)` or `on_cancel(model)`."""
    if not options:
        raise ValueError("choose: pass at least one option")
    nodes = tuple(Text(b) if isinstance(b, str) else b for b in body)
    reply = Reply(on_pick=on_pick, on_cancel=on_cancel)
    return OpenDialog(ChoiceDialog(question, tuple(options), title, reply, nodes, default))


def prompt(question: str, *, title: str = "", value: str = "", placeholder: str = "",
           on_submit: Callable | None = None, on_cancel: Callable | None = None) -> OpenDialog:
    """A line of text: calls `on_submit(model, text)` or `on_cancel(model)`."""
    reply = Reply(on_submit=on_submit, on_cancel=on_cancel)
    return OpenDialog(PromptDialog(question, title or question, Field(value), placeholder, reply))


def palette(items: Sequence[str | tuple[str, str]], *, title: str = "Commands", on_pick: Callable | None = None,
            on_cancel: Callable | None = None, rows: int = 10) -> OpenDialog:
    """Fuzzy command list: calls `on_pick(model, label)` or `on_cancel(model)`."""
    pairs = tuple((i, "") if isinstance(i, str) else (i[0], i[1]) for i in items)
    return OpenDialog(PaletteDialog(pairs, title, Reply(on_pick=on_pick, on_cancel=on_cancel), rows=rows))


def pick_theme(*, on_pick: Callable | None = None, on_cancel: Callable | None = None) -> OpenDialog:
    """Theme list that previews while browsing: calls `on_pick(model, name)` or `on_cancel(model)`."""
    name = current_theme().name
    return OpenDialog(ThemeDialog(Reply(on_pick=on_pick, on_cancel=on_cancel), name, theme_names().index(name)))
