"""Calendar and CalendarState: a month grid with a marked day.

    day: CalendarState = CalendarState()                 # in the model (today)
    Calendar(m.day, on_pick=set_due)             # in the view: set_due(m, date) on enter, space or a click
"""

from __future__ import annotations

import calendar
from collections.abc import Callable, Hashable
from dataclasses import field
from datetime import date, timedelta
from typing import Any

from ...core.keys import PICK_KEYS, Click
from ...core.state import Model
from ...render.buffer import Buffer
from ...render.node import UNSET, Rect, Widget
from ...render.style import Style

MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december")
DAYS_IN_WEEK = 7
MONTHS_IN_YEAR = 12
WEEKEND_COLUMN = 5  # saturday and sunday are dimmed
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def add_months(d: date, delta: int) -> date:
    """Same date `delta` months later (the day is clamped to the month end: jan 31 + 1 = feb 29)."""
    year, month = divmod(d.month - 1 + delta, MONTHS_IN_YEAR)
    year, month = d.year + year, month + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


class CalendarState(Model):
    """Date chosen in a calendar, with navigation by day, week, month and year.

        day: CalendarState = CalendarState()                 # in the model (today)
        Calendar(m.day, on_pick=set_due)             # arrows, pgup/pgdn, [ ], { }, t; enter picks
    """

    value: date = field(default_factory=date.today)
    hints = (("←↑↓→", "day"), ("pgup/pgdn", "month"), ("{ }", "year"), ("enter", "pick"))

    def move(self, *, days: int = 0, months: int = 0, years: int = 0) -> CalendarState:
        try:
            value = self.value + timedelta(days=days) if days else self.value
            return self.set(value=add_months(value, months + years * MONTHS_IN_YEAR))
        except (OverflowError, ValueError):  # before year 1 or after 9999: stop at the edge
            return self.set(value=date.max if days + months + years > 0 else date.min)

    def handles(self, key) -> bool:
        return getattr(key, "name", None) in _DATE_KEYS or getattr(key, "name", None) == "t"

    def handle(self, key) -> CalendarState:
        name = getattr(key, "name", None)
        if name == "t":
            return self.set(value=date.today())
        return self.move(**_DATE_KEYS[name]) if name in _DATE_KEYS else self

    def click(self, target) -> CalendarState:
        """Applies the target clicked in the Calendar: a day (int) or one of the title arrows."""
        if isinstance(target, int):
            return self.set(value=self.value.replace(day=target))
        return self.move(**_DATE_CLICKS[target]) if target in _DATE_CLICKS else self


_DATE_KEYS = {
    "left": {"days": -1}, "right": {"days": 1}, "up": {"days": -DAYS_IN_WEEK}, "down": {"days": DAYS_IN_WEEK},
    "pgup": {"months": -1}, "pgdn": {"months": 1}, "[": {"months": -1}, "]": {"months": 1},
    "ctrl+pgup": {"years": -1}, "ctrl+pgdn": {"years": 1}, "{": {"years": -1}, "}": {"years": 1},
}
_DATE_CLICKS = {"prev-year": {"years": -1}, "prev": {"months": -1}, "next": {"months": 1}, "next-year": {"years": 1}}
CALENDAR_WIDTH = 4 * DAYS_IN_WEEK


class Calendar(Widget):
    """Month as a grid. The chosen day is highlighted and today is underlined.

        Calendar(m.day, on_pick=set_due)            # CalendarState: keys, clickable « ‹ › » arrows; set_due(m, date)
        Calendar(2026, 11, selected=23)             # fixed month, drawn only

    Over a `CalendarState` the App routes the keys (arrows by day/week, pgup/pgdn by month, { } by year, t today)
    and clicks: a click on a day marks it and calls `on_pick(model, date)`, as enter and space do.
    With `id`, the targets are (id, day) and (id, "prev"), (id, "next"), (id, "prev-year"), (id, "next-year").
    """

    __slots__ = ("month", "nav", "selected", "today", "year")
    default_focus = True  # drawn without an App (in a dialog), the marked day is lit

    def __init__(self, year: int | CalendarState, month: int | None = None, *, selected: int | None = None,
                 today: date | None = None, nav: bool | None = None, on_pick: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, **layout) -> None:
        state = year if isinstance(year, CalendarState) else None
        super().__init__(state=state, key=key, value=value, on={"pick": on_pick}, **layout)
        if state is not None:
            year, month, selected = state.value.year, state.value.month, state.value.day
            nav = True if nav is None else nav
        if month is None or isinstance(year, CalendarState):
            raise ValueError("Calendar: pass a CalendarState or (year, month)")
        self.year, self.month, self.selected = year, month, selected
        self.today = today or date.today()
        self.nav = bool(nav)

    def _clicked(self, msg: Any) -> Any:
        """The day (int) or arrow (str) clicked in this calendar, or None."""
        return msg.target[1] if self._mine(msg.target) else None

    def handles(self, msg: Any) -> bool:
        if self.state is None:
            return False
        if isinstance(msg, Click):
            return self._clicked(msg) is not None
        return getattr(msg, "name", None) in PICK_KEYS or self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state = self.state
        if isinstance(msg, Click):
            new = state.click(self._clicked(msg))
            return new, ((("pick", new.value),) if isinstance(self._clicked(msg), int) else ())
        if getattr(msg, "name", None) in PICK_KEYS:
            return state, (("pick", state.value),)
        return state.handle(msg), ()

    def _measure(self, max_w: int) -> tuple[int, int]:
        return CALENDAR_WIDTH, 2 + len(calendar.monthcalendar(self.year, self.month))

    def _title(self, buf: Buffer, rect: Rect) -> None:
        title = f"{MONTHS[self.month - 1]} {self.year}"
        buf.put(rect.x + max(0, (CALENDAR_WIDTH - len(title)) // 2), rect.y, title, Style(bold=True).cell, rect)
        if not self.nav:
            return
        arrow = Style(fg="$primary", bold=True).cell
        right = rect.x + CALENDAR_WIDTH
        for x, char, target in ((rect.x, "«", "prev-year"), (rect.x + 2, "‹", "prev"),
                                (right - 3, "›", "next"), (right - 1, "»", "next-year")):
            buf.put(x, rect.y, char, arrow, rect)
            if self.id is not None or self.state is not None:
                buf.regions.append(((self._tag(), target), Rect(x, rect.y, 1, 1)))

    def _day_style(self, day: int, column: int) -> Style:
        """How a day is drawn: the chosen one filled, today underlined, the weekend muted."""
        if day == self.selected:
            return Style(fg="$bg", bg="$primary", bold=True) if self.focused else Style(bg="$surface", bold=True)
        st = Style(fg="$muted") if column >= WEEKEND_COLUMN else Style()
        today = self.today
        if (self.year, self.month, day) == (today.year, today.month, today.day):
            return st | Style(underline=True, fg="$primary")
        return st

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._title(buf, rect)
        muted = Style(fg="$muted").cell
        for i, d in enumerate(WEEKDAYS):
            buf.put(rect.x + i * 4, rect.y + 1, d, muted, rect)
        for r, week in enumerate(calendar.monthcalendar(self.year, self.month)):
            y = rect.y + 2 + r
            for c, day in enumerate(week):
                if not day:
                    continue
                x = rect.x + c * 4
                buf.put(x, y, f"{day:>3}", self._day_style(day, c).cell, rect)
                if self.id is not None or self.state is not None:
                    buf.regions.append(((self._tag(), day), Rect(x, y, 3, 1)))
