"""Date picker dialog: a calendar.

return m, pick_date(on_pick=set_due)              # set_due(m, date); on_cancel=fn for esc
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from ...core.effects import Pop, Push, answer, dialog
from ...core.state import Model
from ...layout.overlay import Modal
from ...render.node import Text
from ..frame.footer import Help
from ..input.calendar import Calendar, CalendarState

DATE_DIALOG_WIDTH = 46


class DatePick(Model):
    day: CalendarState


def _view(d: DatePick) -> Modal:
    return Modal(
        Calendar(d.day, on_pick=_picked),
        Text(""),
        Help([("←↑↓→", "day"), ("pgup/pgdn", "month"), ("{ }", "year"), ("t", "today"), ("enter", "pick")],
             wrap=False),
        title="Pick a date",
        width=DATE_DIALOG_WIDTH,
    )


def _picked(d: DatePick, day: date) -> tuple[DatePick, Pop]:
    return d, answer("pick", day)


def pick_date(initial: date | None = None, *, on_pick: Callable | None = None,
              on_cancel: Callable | None = None) -> Push:
    """Month calendar; arrows move by day/week, pgup/pgdn by month. Calls `on_pick(model, date)` or
    `on_cancel(model)`."""
    if initial is not None and not isinstance(initial, date):
        raise ValueError(f"pick_date: initial must be a date (got {initial!r})")
    return dialog(DatePick(CalendarState(initial or date.today())), _view, on_pick=on_pick, on_cancel=on_cancel)
