"""The dialog of a question of the assistant: a list of options and what the marked one means. With `many`, space
checks and enter confirms; without it, enter, a click or the option's number picks. A question longer than its place
scrolls: tab goes to it."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from tuitela import Help, Key, List, ListState, Modal, Model, Text, Update, Viewport, fx

DIALOG_WIDTH = 72
TEXT_ROWS = 3  # of the question, before it scrolls: the options stay on an 80x24 screen
TEXT_WIDTH = 64  # columns of the question in the widest dialog, less its scrollbar
ABOUT_ROWS = 4  # of the description: the harness allows 200 characters, so it always fits and nothing moves
ONE_KEYS = (("↑/↓", "move"), ("enter", "pick"), ("1-9", "shortcut"), ("esc", "cancel"))
MANY_KEYS = (("space", "check"), ("a", "all"), ("n", "none"), ("enter", "confirm"), ("esc", "cancel"))


class Question(Model):
    text: str = ""
    title: str = ""
    about: tuple[tuple[str, str], ...] = ()  # (option, description) of the options that have one
    options: ListState = ListState()  # `chosen` holds the checked ones
    many: bool = False


update = Update()


@update.key("enter", when="many")
def confirm(q: Question):
    """Closes only with something checked: the assistant needs at least one option."""
    return (q, fx.pop(q.options.chosen_items)) if q.options.chosen else q


@update.key(*"123456789", unless="many")
def numbered(q: Question, key: Key):
    i = int(key.name) - 1
    return (q, fx.pop(q.options.items[i])) if i < len(q.options) else q


def is_long(text: str) -> bool:
    return Text(text).measure(TEXT_WIDTH)[1] > TEXT_ROWS


def pick(q: Question, option: str):
    return q, fx.pop(option)


def numbered_row(options: tuple[str, ...], option: str) -> str:
    return f"{options.index(option) + 1}. {option}"


def view(q: Question):
    count = len(q.options.chosen)
    with Modal(title=q.title, width=DIALOG_WIDTH):
        long = is_long(q.text)
        yield Text(f"The assistant asks{' (tab, then pgdn: the rest)' if long else ''}:", style="$muted")
        yield Viewport(Text(q.text, style="bold"), max_height=TEXT_ROWS, focusable=True)
        yield Text("")
        yield List(q.options, multi=q.many, on_pick=None if q.many else pick,
                   render=None if q.many else partial(numbered_row, q.options.items))
        yield Text("")
        if q.about:
            yield Text(dict(q.about).get(q.options.current, ""), style="$muted", height=ABOUT_ROWS)
        if q.many:
            yield Text(f"{count} of {len(q.options)} chosen" if count else "choose at least one", style="$muted")
        yield Help(MANY_KEYS if q.many else ONE_KEYS, wrap=False)


def question(text: str, options: tuple[str, ...], *, title: str, about: tuple[tuple[str, str], ...], many: bool,
             on_close: Callable):
    """Opens it: `on_close(model, answer)` gets the option, or a tuple of them with `many`; only the model when it
    was cancelled."""
    dialog = Question(text, title, about, ListState(options), many)
    return [fx.push(dialog, view, update, on_close=on_close, modal=True), fx.focus("options")]
