"""Date picker dialog: a calendar.

return m, pick_date(on_pick=set_due)              # set_due(m, date); on_cancel=fn for esc
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from ...core.effects import OpenDialog, Reply, answer
from ...core.keys import Click, Key
from ...layout.overlay import Modal
from ...render.node import Node, Text
from ..frame.footer import Help
from ..input.calendar import Calendar, DateState

# ---------------------------------------------------------------- date

DATE_DIALOG_WIDTH = 46


@dataclass(frozen=True)
class DateDialog:
    state: DateState
    reply: Reply

    @property
    def value(self) -> date:
        return self.state.value

    def handle(self, ev: Any):
        match ev:
            case Key(name="enter" | " "):
                return None, answer(self.reply, "pick", self.value)
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, answer(self.reply, "cancel")
            case Key() if self.state.handles(ev):
                return replace(self, state=self.state.handle(ev)), []
            case Click(target=("date", int(day))):
                return None, answer(self.reply, "pick", self.value.replace(day=day))
            case Click(target=("date", str(arrow))):
                return replace(self, state=self.state.click(arrow)), []
        return self, []

    def view(self) -> Node:
        return Modal(
            Calendar(self.state, id="date"),
            Text(""),
            Help([("←↑↓→", "day"), ("pgup/pgdn", "month"), ("{ }", "year"), ("t", "today"), ("enter", "pick")],
                 wrap=False),
            title="Pick a date",
            width=DATE_DIALOG_WIDTH,
            id="dialog",
        )


def pick_date(initial: date | None = None, *, on_pick: Callable | None = None,
              on_cancel: Callable | None = None) -> OpenDialog:
    """Month calendar; arrows move by day/week, pgup/pgdn by month. Calls `on_pick(model, date)` or
    `on_cancel(model)`."""
    if initial is not None and not isinstance(initial, date):
        raise ValueError(f"pick_date: initial must be a date (got {initial!r})")
    reply = Reply(on_pick=on_pick, on_cancel=on_cancel)
    return OpenDialog(DateDialog(DateState(initial or date.today()), reply))
