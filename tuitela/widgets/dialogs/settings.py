"""Settings dialog: a list of on/off switches and choices, applied right away.

    return m, settings([
        Setting("markdown", "Markdown", m.markdown, help="formats the replies"),
        Setting("mode", "Mode", m.mode, options=("read", "auto", "full")),
    ], on_change=changed)

    def changed(m, change):                     # called on every change, with the dialog still open
        return m.set(**{change.key: change.value})
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ...core.effects import Change, OpenDialog, Reply, answer
from ...core.keys import Click, Key
from ...layout.overlay import Modal
from ...layout.stack import row, spacer
from ...render.node import Node, Text
from ..frame.footer import Help
from ..input.toggle import Switch

SETTINGS_WIDTH = 64
MARKER = "› "
PREVIOUS_KEYS = ("up", "k", "shift+tab")
NEXT_KEYS = ("down", "j", "tab")


@dataclass(frozen=True)
class Setting:
    """A setting: on/off (`value` is a bool) or a choice among `options` (`value` is one of them)."""

    key: str
    label: str
    value: Any
    options: tuple = ()
    help: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "options", tuple(self.options))
        if self.options and self.value not in self.options:
            raise ValueError(f"Setting {self.key!r}: {self.value!r} is not in {self.options}")
        if not self.options and not isinstance(self.value, bool):
            raise ValueError(f"Setting {self.key!r}: without options, value must be True or False")

    def step(self, delta: int) -> Setting:
        """The next value: choices cycle; on/off goes to on (+1) or off (-1)."""
        if self.options:
            return replace(self, value=self.options[(self.options.index(self.value) + delta) % len(self.options)])
        return replace(self, value=delta > 0)

    def toggle(self) -> Setting:
        return self.step(1) if self.options else replace(self, value=not self.value)


@dataclass(frozen=True)
class SettingsDialog:
    items: tuple[Setting, ...]
    title: str
    reply: Reply
    sel: int = 0

    def _change(self, index: int, new: Setting):
        if new == self.items[index]:
            return replace(self, sel=index), []
        items = self.items[:index] + (new,) + self.items[index + 1:]
        return replace(self, items=items, sel=index), answer(self.reply, "change", Change(new.key, new.value))

    def handle(self, ev: Any):
        current = self.items[self.sel]
        match ev:
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, answer(self.reply, "close")
            case Key(name=name) if name in PREVIOUS_KEYS + NEXT_KEYS:
                step = -1 if name in PREVIOUS_KEYS else 1
                return replace(self, sel=(self.sel + step) % len(self.items)), []
            case Key(name="enter" | " "):
                return self._change(self.sel, current.toggle())
            case Key(name="left" | "h"):
                return self._change(self.sel, current.step(-1))
            case Key(name="right" | "l"):
                return self._change(self.sel, current.step(1))
            case Click(target=("setting", int(i))):
                return self._change(i, self.items[i].toggle())
        return self, []

    def _row(self, i: int, item: Setting) -> Node:
        on = i == self.sel
        label = Text((MARKER if on else " " * len(MARKER), "$primary"), (item.label, "bold $primary" if on else ""),
                     wrap=False)
        if item.options:
            control: Node = Text(("‹ ", "$muted"), (str(item.value), "bold" if on else ""), (" ›", "$muted"),
                                 wrap=False)
        else:
            control = Switch(item.value)
        return row(label, spacer(), control, id=("setting", i))

    def view(self) -> Node:
        hint = self.items[self.sel].help
        return Modal(
            *(self._row(i, item) for i, item in enumerate(self.items)),
            Text(""),
            Text(hint or " ", style="$muted"),
            Text(""),
            Help([("↑/↓", "move"), ("space", "toggle"), ("←/→", "change"), ("esc", "close")], wrap=False),
            title=self.title,
            width=SETTINGS_WIDTH,
            id="dialog",
        )


def settings(items: Sequence[Setting], *, title: str = "Settings", on_change: Callable | None = None,
             on_close: Callable | None = None) -> OpenDialog:
    """Dialog with the settings. Each change calls `on_change(model, change)` right away (`change.key`,
    `change.value`); closing calls `on_close(model)`."""
    if not items:
        raise ValueError("settings: pass at least one Setting")
    return OpenDialog(SettingsDialog(tuple(items), title, Reply(on_change=on_change, on_close=on_close)))
