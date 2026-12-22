"""Effects the App runs for you: return them as a cmd from `update`.

    return m, toast("saved", "success")
    return m, confirm("Remove?", on_yes=remove)     # remove(m) runs when the user confirms
    return m, prompt("Name:", on_submit=rename)     # rename(m, text)
    return m, focus("draft")                        # the widget over m.draft gets the focus; focus(None) clears it
    return m, focus_back()                          # back to the widget that had it before the last focus(...)
    return m, push(Details(), details_view, on_close=closed)   # a screen above; pop(value) closes it
    return m, screenshot("report/frame.svg")        # the frame on screen, saved where the app says
    return m, find(["open", "save"], on_pick=run)   # run(m, label)
    return m, pick_theme()                          # preview while browsing
    return m, send(Msg())                           # delivers a message on the next cycle

A dialog is a modal screen (`push(..., modal=True)`): it sits above the screen, takes the keys and clicks while it is
open, and esc, ctrl+c or a click outside it close it. The built-in ones answer through their callbacks.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from ..render.look import SetLook
from ..render.node import UNSET, key_path
from ..render.options import (
    Border,
    ColorMode,
    InputLook,
    PaginatorKind,
    ProgressLook,
    SpinnerKind,
    TableGrid,
    TabsLook,
    ToastKind,
    TreeGuides,
)
from ..render.theme import Theme
from .wiring import call


class Effect:
    """Base of the effects handled by the App (they do not reach update)."""


def is_cmd(x: Any) -> bool:
    return x is None or callable(x) or isinstance(x, (list, Effect))


def split_result(result: Any) -> tuple[Any, Any]:
    """What update or a callback returned, as (model, cmd)."""
    if isinstance(result, tuple) and len(result) == 2 and is_cmd(result[1]):
        return result[0], result[1]
    return result, None


@dataclass(frozen=True)
class Send(Effect):
    msg: Any


@dataclass(frozen=True)
class Toast(Effect):
    """A short message in a corner (`toast(...)`); the App gives each shown one its `id`."""

    message: str
    kind: ToastKind = "info"
    title: str | None = None
    seconds: float = 3.0
    id: int = 0
    subtitle: str | None = None  # on the bottom border of its box
    shown: float = 0.0  # the App's clock when it was shown: where the bar of `App(toast_bar=True)` starts


@dataclass(frozen=True)
class Copy(Effect):
    """Copy text to the terminal clipboard (OSC 52)."""

    text: str


@dataclass(frozen=True)
class Call:
    """Message: call `fn(model)` or `fn(model, value)` (a callback of a dialog, worker or timer). `screen` is the
    App's token of the screen that asked: the callback runs on that screen's model, and is dropped once that
    screen is closed (None: the screen on top when it runs)."""

    fn: Callable
    value: Any = UNSET
    screen: Any = None


@dataclass(frozen=True)
class FocusOn(Effect):
    """Give the focus to the widget whose state is at `path` (or whose `key=` is it); None: to no widget,
    `BACK`: to the one that had it before the last `focus(...)`."""

    path: Hashable


BACK = object()  # FocusOn(BACK): the focus goes back (see `focus_back`)


@dataclass(frozen=True)
class Push(Effect):
    """Open a screen above the current one: its own model, view and update. A `modal` one is a dialog; `focus`
    names the widget focused first (a field path or a `key=`)."""

    model: Any
    view: Callable
    update: Callable | None = None
    on_close: Callable | None = None
    modal: bool = False
    focus: Hashable | None = None


@dataclass(frozen=True)
class Pop(Effect):
    """Close the current screen; `value` goes to the `on_close` given to `push`."""

    value: Any = None


@dataclass(frozen=True)
class Reply(Effect):
    """Send `value` to the `on_close` of the screen on top, which stays open (a dialog that applies changes live,
    like `settings`)."""

    value: Any


def focus(path: str | None) -> FocusOn:
    """Focus the widget whose state is at this field path ("draft", "page.form", "items.2") or whose `key=` it is.
    A path to a sub-model ("page") focuses the first widget drawn inside it (none there: no widget). None takes
    the focus away from every widget."""
    return FocusOn(key_path(path))


def focus_back() -> FocusOn:
    """Give the focus back to the widget that had it before the last `focus(...)`: a search field opened with
    `focus("query")` closes with `focus_back()`, wherever it was opened from. Each screen remembers its own: a
    screen opened with `push` starts with none, and `pop` gives the one below its own back."""
    return FocusOn(BACK)


def push(model: Any, view: Callable, update: Callable | None = None, *, on_close: Callable | None = None,
         modal: bool = False, focus: str | Hashable | None = None) -> Push:
    """Open a screen above the current one. Its widgets get their own focus (`focus`: the one focused first);
    `pop(value)` closes it and calls `on_close(parent_model, value)` (or `on_close(parent_model)`).

    `modal=True` makes it a dialog: esc or a click outside a `Modal` (that no widget or handler takes) closes it
    with `pop()`, ctrl+c too, and the app's quit and theme keys wait until it closes.

        return m, push(Rename(Field(m.name)), rename_view, on_close=renamed, modal=True)
    """
    return Push(model, view, update, on_close, modal, None if focus is None else key_path(focus))


def pop(value: Any = None) -> Pop:
    return Pop(value)


def send(msg: Any) -> Send:
    return Send(msg)


def look(*, theme: str | Theme | None = None, border: Border | None = None, solid: bool | None = None,
         colors: ColorMode | None = None, tabs: TabsLook | None = None,
         input: InputLook | None = None,  # noqa: A002  # the name of the widget, like `look.input`
         progress: ProgressLook | None = None, spinner: SpinnerKind | None = None, grid: TableGrid | None = None,
         guides: TreeGuides | None = None, paginator: PaginatorKind | None = None) -> Send:
    """Change the look from an update: the App applies it, draws the whole screen again and passes the `SetLook`
    message on to `update`. Outside an update, `look.set(...)` does the same at once. The widget defaults (`tabs`,
    `input`, `progress`, `spinner`, `grid`, `guides`, `paginator`) apply to every widget left without its own.

        return m, fx.look(theme="nord", border="rounded")
        return m, fx.look(tabs="pill", input="box")
    """
    return Send(SetLook(theme, border, solid, colors, tabs, input, progress, spinner, grid, guides, paginator))


@dataclass(frozen=True)
class Screenshot(Effect):
    """Save the frame on screen to `path` (`screenshot(path)`)."""

    path: str | Path


def screenshot(path: str | Path) -> Screenshot:
    """Save the frame on screen, as drawn before this update, to `path`; the format comes from the suffix: .svg,
    .ans (ANSI colors) or anything else as plain text. An existing file is replaced. Nothing shows on success (a
    toast would be in the next screenshot); a failure shows an error toast.

        return m, screenshot(Path("report") / f"step-{m.step}.svg")
    """
    return Screenshot(path)


def copy(text: str) -> Copy:
    """Copy `text` to the clipboard (also works over SSH, if the terminal supports OSC 52)."""
    return Copy(text)


def toast(message: str, kind: ToastKind = "info", title: str | None = None, seconds: float = 3.0, *,
          subtitle: str | None = None) -> Toast:
    """A short message in a box at the corner, for `seconds`: `kind` ("info", "success", "warning" or "error")
    colors its border, `title` goes on the top border and `subtitle` on the bottom one.

        return m, toast("3 files written", "success", "Saved", subtitle="ctrl+z undoes")
    """
    return Toast(message, kind, title, seconds, subtitle=subtitle)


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


# ---------------------------------------------------------------- dialogs


def dialog(model: Any, view: Callable, update: Callable | None = None, *, focus: Hashable | None = None,
           **replies: Callable | None) -> Push:
    """A built-in dialog: a modal screen whose update closes it with `answer(name, value)`, which calls
    `on_<name>(model, value)` on the screen that opened it. esc, ctrl+c or a click outside call `on_cancel`.

        return dialog(Ask(question), ask_view, on_pick=on_pick, on_cancel=on_cancel)
    """
    named = {name.removeprefix("on_"): fn for name, fn in replies.items() if fn is not None}
    return push(model, view, update, on_close=partial(_answered, named), modal=True, focus=focus)


def _answered(replies: dict[str, Callable], model: Any, reply: tuple[str, Any] | None = None) -> Any:
    name, value = ("cancel", UNSET) if reply is None else reply
    fn = replies.get(name)
    return model if fn is None else call(fn, model, value)


def answer(name: str, value: Any = UNSET) -> Pop:
    """Close the dialog and call its `on_<name>` (with `value`, when given)."""
    return Pop((name, value))

