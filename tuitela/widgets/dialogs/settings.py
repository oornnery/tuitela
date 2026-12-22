"""Settings dialog: a list of on/off switches and choices, applied right away.

    return m, settings([
        Setting("markdown", "Markdown", m.markdown, help="formats the replies"),
        Setting("mode", "Mode", m.mode, options=("read", "auto", "full")),
        Setting("volume", "Volume", m.volume, minimum=0, maximum=10),     # a number: ←/→ step it
    ], on_change=changed)

    def changed(m, change):                     # called on every change, with the dialog still open
        return m.set(**{change.key: change.value})
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ...core.effects import Push, Reply, dialog
from ...core.state import Model
from ...core.update import Update
from ...layout.overlay import Modal
from ...render.node import Text
from ...render.text import str_width
from ..data.list import List, ListState
from ..frame.footer import Help

SETTINGS_WIDTH = 64
ROW_WIDTH = SETTINGS_WIDTH - 2 - 4 - 2  # inside the border, the padding and the list's marker
SWITCH_ON, SWITCH_OFF = ("━━●", "bold $success"), ("●━━", "$muted")
NUMBER_DIGITS = 10  # decimals kept when a float steps
SETTING_TAG = "setting"  # the click targets of the rows: (SETTING_TAG, index)


@dataclass(frozen=True)
class Change:
    """What the `settings` dialog passes to `on_change`: the setting's `key` and its new `value`."""

    key: str
    value: Any


@dataclass(frozen=True)
class Setting:
    """A setting: on/off (`value` is a bool), a choice among `options` (`value` is one of them) or a number from
    `minimum` to `maximum`, changed by `increment` and stopping at the ends."""

    key: str
    label: str
    value: Any
    options: tuple = ()
    help: str = ""
    minimum: float | None = None
    maximum: float | None = None
    increment: float = 1

    @property
    def numeric(self) -> bool:
        return self.minimum is not None

    def __post_init__(self) -> None:
        object.__setattr__(self, "options", tuple(self.options))
        if self.numeric:
            self._check_number()
            return
        if self.options and self.value not in self.options:
            raise ValueError(f"Setting {self.key!r}: {self.value!r} is not in {self.options}")
        if not self.options and not isinstance(self.value, bool):
            raise ValueError(f"Setting {self.key!r}: without options, value must be True or False")

    def _check_number(self) -> None:
        low, high = self.minimum, self.maximum
        if self.options or low is None or high is None or not low <= high or self.increment <= 0:
            raise ValueError(f"Setting {self.key!r}: a number needs minimum <= maximum, increment > 0, no options")
        if isinstance(self.value, bool) or not isinstance(self.value, (int, float)) or not low <= self.value <= high:
            raise ValueError(f"Setting {self.key!r}: {self.value!r} is not a number from {low} to {high}")

    def step(self, delta: int) -> Setting:
        """The next value: a number moves by `increment` and stops at its ends; choices cycle; on/off goes to on
        (+1) or off (-1)."""
        if self.minimum is not None and self.maximum is not None:
            value = round(self.value + delta * self.increment, NUMBER_DIGITS)  # 0.1 + 0.2 stays 0.3
            return replace(self, value=min(max(value, self.minimum), self.maximum))
        if self.options:
            return replace(self, value=self.options[(self.options.index(self.value) + delta) % len(self.options)])
        return replace(self, value=delta > 0)

    def toggle(self) -> Setting:
        if self.numeric:
            return self
        return self.step(1) if self.options else replace(self, value=not self.value)


class Settings(Model):
    items: ListState
    title: str = "Settings"


def _row(item: Setting) -> Text:
    control = ((("‹ ", "$muted"), (str(item.value), "bold"), (" ›", "$muted")) if item.options or item.numeric else
               ((SWITCH_ON if item.value else SWITCH_OFF),))
    width = sum(str_width(t) for t, _ in control)
    return Text(item.label.ljust(max(0, ROW_WIDTH - width)), *control, wrap=False)


def _view(s: Settings) -> Modal:
    hint = s.items.current.help
    return Modal(
        List(s.items, render=_row, on_pick=_toggled, id=SETTING_TAG),
        Text(""),
        Text(hint or " ", style="$muted"),
        Text(""),
        Help([("↑/↓", "move"), ("space", "toggle"), ("←/→", "change"), ("esc", "close")], wrap=False),
        title=s.title,
        width=SETTINGS_WIDTH,
    )


def _changed(s: Settings, new: Setting) -> Settings | tuple[Settings, Reply]:
    if new == s.items.current:
        return s
    return s.set(items=s.items.replace(new)), Reply(("change", Change(new.key, new.value)))


def _toggled(s: Settings, item: Setting) -> Any:
    return _changed(s, item.toggle())


def _lower(s: Settings) -> Any:
    return _changed(s, s.items.current.step(-1))


def _higher(s: Settings) -> Any:
    return _changed(s, s.items.current.step(1))


_UPDATE = Update()
_UPDATE.key("left", "h")(_lower)
_UPDATE.key("right", "l")(_higher)


def settings(items: Sequence[Setting], *, title: str = "Settings", on_change: Callable | None = None,
             on_close: Callable | None = None) -> Push:
    """Dialog with the settings. Each change calls `on_change(model, change)` right away (`change.key`,
    `change.value`); closing calls `on_close(model)`."""
    if not items:
        raise ValueError("settings: pass at least one Setting")
    return dialog(Settings(ListState(tuple(items)), title), _view, _UPDATE, on_change=on_change,
                  on_cancel=on_close)
