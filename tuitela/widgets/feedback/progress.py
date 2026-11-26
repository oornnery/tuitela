"""Progress: a progress bar, or rows of tasks (Task) with their count, rate and ETA on the App's clock.

    Progress(0.4, label=True)                                    # a ratio: the bar and its percentage
    copy: Task = Task("copy", total=120)                         # in the model
    m.set(copy=m.copy.advance(8))                                # in update: the first step starts the clock
    Progress((m.copy, m.upload), columns=("name", "bar", "count", "eta"))   # aligned rows
"""

from __future__ import annotations

import math
import time
from collections.abc import Sequence
from itertools import groupby
from typing import get_args

from ...core.state import Model
from ...render.anim import again, clock
from ...render.anim import gradient as make_gradient
from ...render.buffer import Buffer, CellStyle
from ...render.look import defaults
from ...render.node import Node, Rect
from ...render.options import ProgressColumn, ProgressLook
from ...render.style import Style, StyleLike, as_style
from ...render.text import str_width
from .timers import CLOCK_DIGITS, format_duration

LOOKS: dict[str, tuple[str, str]] = {  # the fill and empty characters of each look
    "bar": ("━", "─"),
    "line": ("─", "─"),  # thin: only the colors tell filled from empty
    "segments": ("▌", "▌"),  # half blocks: a gap after each cell
}
COLUMNS = get_args(ProgressColumn)
TASK_COLUMNS: tuple[ProgressColumn, ...] = ("name", "bar", "count", "percent", "eta")  # the default for tasks
TIME_COLUMNS = frozenset({"rate", "eta", "elapsed"})  # they change with the clock alone
BAR_WIDTH = 20  # columns a bar asks for
GAP = 1  # columns between two columns of a row
# the least width of the columns that change as the work goes on ("mm:ss", "99.9/s"), so the bar does not jump
LEAST_WIDTHS = {"eta": 5, "elapsed": 5, "rate": 6}
TASK_REFRESH = 0.5  # seconds between two redraws of a running task that shows a time column
UNKNOWN_TIME = "--:--"
UNKNOWN_RATE = "--/s"


def _now(now: float | None) -> float:
    return time.monotonic() if now is None else now


def _amount(value: float) -> str:
    """3.0 -> "3", 2.5 -> "2.5": counts are mostly whole."""
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


class Task(Model):
    """One job, measured on the App's clock (the monotonic clock): `done` of `total` units, started at `started`.
    It needs no ticks: the model changes only when work is done, and the rate and ETA come from the clock.

        copy: Task = Task("copy", total=120)                 # in the model
        m.set(copy=m.copy.advance(8))                        # in update (also .start())
        m.copy.ratio() / .rate() / .eta() / .elapsed()       # read at any time (`now=` for tests)
    """

    name: str = ""
    done: float = 0.0
    total: float = 100.0
    started: float | None = None  # clock reading of the start; None: not started

    def __post_init__(self) -> None:
        if self.total <= 0:
            raise ValueError(f"Task: total must be above zero (got {self.total})")
        if self.done < 0:
            raise ValueError(f"Task: done cannot be negative (got {self.done})")

    @property
    def finished(self) -> bool:
        return self.done >= self.total

    def start(self, now: float | None = None) -> Task:
        return self if self.started is not None else self.set(started=_now(now))

    def advance(self, by: float = 1.0, now: float | None = None) -> Task:
        """`by` more units done (never past the total); the first step starts the clock."""
        return self.start(now).set(done=min(self.total, self.done + by))

    def ratio(self) -> float:
        return min(1.0, self.done / self.total)

    def elapsed(self, now: float | None = None) -> float:
        """Seconds since the start (0 before it), to the microsecond: finer digits are the clock's float noise."""
        return 0.0 if self.started is None else round(max(0.0, _now(now) - self.started), CLOCK_DIGITS)

    def rate(self, now: float | None = None) -> float | None:
        """Units per second so far; None until there is something to measure."""
        seconds = self.elapsed(now)
        return self.done / seconds if seconds > 0 and self.done > 0 else None

    def eta(self, now: float | None = None) -> float | None:
        """Seconds left at the rate so far; None while the rate is unknown."""
        if self.finished:
            return 0.0
        rate = self.rate(now)
        return None if rate is None else round((self.total - self.done) / rate, CLOCK_DIGITS)


def _cell(task: Task, column: str, now: float | None) -> str:
    """The text of one column of a task's row."""
    if column == "name":
        return task.name
    if column == "count":
        return f"{_amount(task.done)}/{_amount(task.total)}"
    if column == "percent":
        return f"{task.ratio():4.0%}"
    if column == "rate":
        rate = task.rate(now)
        return UNKNOWN_RATE if rate is None else f"{rate:.1f}/s"
    if column == "eta":
        eta = task.eta(now)
        return UNKNOWN_TIME if eta is None else format_duration(math.ceil(eta))  # seconds left round up
    return format_duration(task.elapsed(now))


class Progress(Node):
    """Progress bar (0.0 to 1.0). `label=True` shows the percentage next to it.
    `gradient=("$primary", "$success")` paints the filled part as a gradient.
    `stack=((0.2, "$warning"),)` adds segments after the filled part (a stacked bar: used, cache, free).
    `look="line"` draws a thin line, `look="segments"` blocks with gaps; left out, the library's (`look.progress`,
    "bar" unless set).

    Given a `Task`, or several, it draws one row per task with `columns` chosen among "name", "bar", "count"
    ("3/10"), "percent", "rate" ("2.5/s"), "eta" and "elapsed"; the columns line up from row to row.

        Progress(0.4, stack=((0.25, "$warning"), (0.1, "$secondary")))
        Progress((m.copy, m.upload), columns=("name", "bar", "count", "rate", "eta"))
    """

    __slots__ = ("columns", "empty", "fill", "gradient", "stack", "tasks")

    def __init__(self, ratio: float | Task | Sequence[Task], *, style: StyleLike = "$primary", label: bool = False,
                 fill: str | None = None, empty: str | None = None, gradient: Sequence[str] | None = None,
                 stack: Sequence[tuple[float, StyleLike]] = (), look: ProgressLook | None = None,
                 columns: Sequence[ProgressColumn] | None = None, **layout) -> None:
        super().__init__(style, **layout)
        look = defaults().progress if look is None else look
        if any(part < 0 for part, _ in stack):
            raise ValueError("Progress: stack parts cannot be negative")
        if look not in LOOKS:
            raise ValueError(f"Progress: unknown look {look!r} (options: {', '.join(LOOKS)})")
        if columns is not None and (wrong := [c for c in columns if c not in COLUMNS]):
            raise ValueError(f"Progress: unknown column {wrong[0]!r} (options: {', '.join(COLUMNS)})")
        self.tasks, default = self._tasks(ratio, label)
        self.columns = tuple(default if columns is None else columns)
        self.stack = tuple((part, as_style(color)) for part, color in stack)
        self.fill = LOOKS[look][0] if fill is None else fill
        self.empty = LOOKS[look][1] if empty is None else empty
        self.gradient = gradient

    @staticmethod
    def _tasks(ratio: float | Task | Sequence[Task], label: bool) -> tuple[tuple[Task, ...], tuple[str, ...]]:
        """The rows to draw and their default columns: a ratio is one task of total 1."""
        if isinstance(ratio, Task):
            return (ratio,), TASK_COLUMNS
        if isinstance(ratio, Sequence):
            return tuple(ratio), TASK_COLUMNS
        return (Task(done=min(1.0, max(0.0, ratio)), total=1.0),), ("bar", "percent") if label else ("bar",)

    def _measure(self, max_w: int) -> tuple[int, int]:
        widths = self._widths(None)
        fixed = sum(widths.values()) + GAP * len(widths)
        return min(max_w, fixed + BAR_WIDTH if "bar" in self.columns else fixed - GAP), len(self.tasks)

    def _widths(self, now: float | None) -> dict[str, int]:
        """The width of every column but the bar, from its widest cell; empty columns are left out."""
        out = {}
        for column in self.columns:
            if column == "bar":
                continue
            cells = [_cell(task, column, now) for task in self.tasks]
            if column == "count":  # as wide as when done, so it does not grow as the count does
                cells += [_cell(task.set(done=task.total), column, now) for task in self.tasks]
            width = max(LEAST_WIDTHS.get(column, 0), max(map(str_width, cells), default=0))
            if width:
                out[column] = width
        return out

    def _render(self, buf: Buffer, rect: Rect) -> None:
        now = clock(buf)
        widths = self._widths(now)
        widths["bar"] = max(0, rect.w - sum(widths.values()) - GAP * len(widths))
        for i, task in enumerate(self.tasks[: rect.h]):
            self._row(buf, Rect(rect.x, rect.y + i, rect.w, 1), task, widths, now)
        if now is not None and self._ticking():
            again(buf, TASK_REFRESH)

    def _ticking(self) -> bool:
        """A running task shows a column that changes with the clock alone."""
        return bool(TIME_COLUMNS & set(self.columns)) and any(t.started is not None and not t.finished
                                                               for t in self.tasks)

    def _row(self, buf: Buffer, rect: Rect, task: Task, widths: dict[str, int], now: float | None) -> None:
        x, muted, plain = rect.x, Style(fg="$muted").cell, Style(fg="$fg").cell
        for column in (c for c in self.columns if c in widths):
            width = widths[column]
            if column == "bar":
                self._bar(buf, Rect(x, rect.y, width, 1), task.ratio(), rect)
            else:
                text = _cell(task, column, now)
                if column == "name":
                    buf.put(x, rect.y, text, plain, rect)
                else:
                    buf.put(x, rect.y, text.rjust(width), muted, rect)
            x += width + GAP

    def _bar(self, buf: Buffer, rect: Rect, ratio: float, clip: Rect) -> None:
        """The bar as runs of cells of one color (None: the empty part)."""
        x, empty = rect.x, Style(fg="$border").cell
        for cell, run in groupby(self._units(rect.w, ratio)):
            count = len(list(run))
            x = buf.put(x, rect.y, (self.empty if cell is None else self.fill) * count, cell or empty, clip)

    def _units(self, w: int, ratio: float) -> list[CellStyle | None]:
        """The color of each cell of a bar `w` wide: the filled part, then each stacked part, rounded on the
        running total so the parts never overflow, then the empty part."""
        n = round(w * ratio)
        if self.gradient:
            out: list[CellStyle | None] = [Style(fg=c).cell for c in make_gradient(self.gradient, max(1, w))[:n]]
        else:
            out = [self.style.cell] * n
        total, end = ratio, n
        for part, style in self.stack:
            total = min(1.0, total + part)
            nxt = round(w * total)
            out.extend([style.cell] * (nxt - end))
            end = nxt
        return out + [None] * (w - end)
