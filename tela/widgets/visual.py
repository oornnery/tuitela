"""Visual widgets inspired by Ratatui, Bubble Tea and OpenTUI.

LineChart (braille), BigText (block font), Paginator, Calendar and Diff.
"""

from __future__ import annotations

import calendar
import difflib
import json
from collections.abc import Sequence
from dataclasses import field
from datetime import date, timedelta
from itertools import pairwise
from typing import Any

from ..core.state import Model
from ..render.anim import blend, gradient
from ..render.buffer import Buffer
from ..render.node import Component, Node, Rect, Text
from ..render.style import Style, StyleLike, as_style
from ..render.text import str_width
from .lists import Tree, TreeNode

# ---------------------------------------------------------------- braille

# bit of each dot in a braille character (column, row) -> offset from U+2800
_DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))


class BrailleCanvas:
    """Dot grid with a 2x4 resolution per cell."""

    def __init__(self, cols: int, rows: int) -> None:
        self.cols, self.rows = cols, rows
        self.w, self.h = cols * 2, rows * 4
        self.cells = [[0] * cols for _ in range(rows)]

    def set(self, x: int, y: int) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.cells[y // 4][x // 2] |= _DOTS[y % 4][x % 2]

    def line(self, x0: int, y0: int, x1: int, y1: int) -> None:
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self.set(x0, y0)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def rows_text(self) -> list[str]:
        return ["".join(chr(0x2800 + c) for c in r) for r in self.cells]


class LineChart(Node):
    """Line chart with braille dots. Several series, each with its own color.

        LineChart([cpu, memory], colors=("$primary", "$secondary"), labels=True)
    """

    __slots__ = ("colors", "labels", "maximum", "minimum", "series")

    def __init__(self, series: Sequence[Sequence[float]], *, colors: Sequence[StyleLike] = ("$primary",),
                 minimum: float | None = None, maximum: float | None = None, labels: bool = True,
                 **layout) -> None:
        super().__init__(**layout)
        self.series = [list(s) for s in series]
        self.colors = colors
        self.minimum = minimum
        self.maximum = maximum
        self.labels = labels

    def _range(self) -> tuple[float, float]:
        values = [v for s in self.series for v in s]
        lo = self.minimum if self.minimum is not None else min(values, default=0)
        hi = self.maximum if self.maximum is not None else max(values, default=1)
        return lo, hi if hi > lo else lo + 1

    def _label_w(self) -> int:
        lo, hi = self._range()
        return max(len(f"{lo:g}"), len(f"{hi:g}")) + 1 if self.labels else 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 8

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lo, hi = self._range()
        lw = self._label_w()
        cols = max(1, rect.w - lw)
        if self.labels:
            muted = Style(fg="$muted").cell
            buf.put(rect.x, rect.y, f"{hi:g}".rjust(lw - 1), muted, rect)
            buf.put(rect.x, rect.y + rect.h - 1, f"{lo:g}".rjust(lw - 1), muted, rect)
        for i, s in enumerate(self.series):
            if len(s) < 2:
                continue
            canvas = BrailleCanvas(cols, rect.h)
            pts = [(round(j * (canvas.w - 1) / (len(s) - 1)),
                    round((1 - (v - lo) / (hi - lo)) * (canvas.h - 1))) for j, v in enumerate(s)]
            for (x0, y0), (x1, y1) in pairwise(pts):
                canvas.line(x0, y0, x1, y1)
            cell = as_style(self.colors[i % len(self.colors)]).cell
            for r, line in enumerate(canvas.rows_text()):
                for c, ch in enumerate(line):
                    if ch != "⠀":  # an empty cell does not erase the previous series
                        buf.put(rect.x + lw + c, rect.y + r, ch, cell, rect)


# ---------------------------------------------------------------- big text

_FONT = {
    "0": ("███", "█ █", "█ █", "█ █", "███"), "1": (" █ ", "██ ", " █ ", " █ ", "███"),
    "2": ("███", "  █", "███", "█  ", "███"), "3": ("███", "  █", " ██", "  █", "███"),
    "4": ("█ █", "█ █", "███", "  █", "  █"), "5": ("███", "█  ", "███", "  █", "███"),
    "6": ("███", "█  ", "███", "█ █", "███"), "7": ("███", "  █", " █ ", " █ ", " █ "),
    "8": ("███", "█ █", "███", "█ █", "███"), "9": ("███", "█ █", "███", "  █", "███"),
    ":": ("   ", " █ ", "   ", " █ ", "   "), ".": ("   ", "   ", "   ", "   ", " █ "),
    "-": ("   ", "   ", "███", "   ", "   "), "%": ("█ █", "  █", " █ ", "█  ", "█ █"),
    " ": ("   ", "   ", "   ", "   ", "   "), "A": (" █ ", "█ █", "███", "█ █", "█ █"),
    "B": ("██ ", "█ █", "██ ", "█ █", "██ "), "C": ("███", "█  ", "█  ", "█  ", "███"),
    "D": ("██ ", "█ █", "█ █", "█ █", "██ "), "E": ("███", "█  ", "██ ", "█  ", "███"),
    "F": ("███", "█  ", "██ ", "█  ", "█  "), "G": ("███", "█  ", "█ █", "█ █", "███"),
    "H": ("█ █", "█ █", "███", "█ █", "█ █"), "I": ("███", " █ ", " █ ", " █ ", "███"),
    "K": ("█ █", "██ ", "█  ", "██ ", "█ █"), "L": ("█  ", "█  ", "█  ", "█  ", "███"),
    "M": ("█ █", "███", "█ █", "█ █", "█ █"), "N": ("██ ", "█ █", "█ █", "█ █", "█ █"),
    "O": ("███", "█ █", "█ █", "█ █", "███"), "P": ("███", "█ █", "███", "█  ", "█  "),
    "R": ("██ ", "█ █", "██ ", "█ █", "█ █"), "S": ("███", "█  ", "███", "  █", "███"),
    "T": ("███", " █ ", " █ ", " █ ", " █ "), "U": ("█ █", "█ █", "█ █", "█ █", "███"),
    "V": ("█ █", "█ █", "█ █", "█ █", " █ "), "X": ("█ █", "█ █", " █ ", "█ █", "█ █"),
    "Y": ("█ █", "█ █", " █ ", " █ ", " █ "), "Z": ("███", "  █", " █ ", "█  ", "███"),
}
BIG_HEIGHT = 5
SHIMMER_WIDTH = 4  # half width of the glow, in characters


class BigText(Node):
    """Big block text (digits, unaccented letters, : . - %). With `colors`, a gradient per column."""

    __slots__ = ("colors", "text")

    def __init__(self, text: str, *, style: StyleLike = "$primary", colors: Sequence[str] | None = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        self.text = text.upper()
        self.colors = colors

    def _lines(self) -> list[str]:
        glyphs = [_FONT.get(ch, _FONT[" "]) for ch in self.text]
        return [" ".join(g[r] for g in glyphs) for r in range(BIG_HEIGHT)]

    def _measure(self, max_w: int) -> tuple[int, int]:
        return str_width(self._lines()[0]) if self.text else 0, BIG_HEIGHT

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lines = self._lines()
        width = len(lines[0]) if lines else 0
        colors = gradient(self.colors, width) if self.colors else None
        for r, line in enumerate(lines[: rect.h]):
            if colors is None:
                buf.put(rect.x, rect.y + r, line, self.style.cell, rect)
                continue
            for c, ch in enumerate(line):
                if ch != " ":
                    buf.put(rect.x + c, rect.y + r, ch, Style(fg=colors[c]).cell, rect)


# ---------------------------------------------------------------- paginator, calendar, diff

DOT_STEP = 2  # columns from one paginator dot to the next (the dot and a space)


class Paginator(Node):
    """Page indicator: "● ○ ○" (kind="dots") or "2/5" (kind="numbers").
    With `id`, each dot is a click target `(id, page)`; in "numbers" the whole indicator is `(id, next page)`."""

    __slots__ = ("kind", "page", "total")
    own_targets = True

    def __init__(self, page: int, total: int, *, kind: str = "dots", **layout) -> None:
        super().__init__(**layout)
        self.page, self.total, self.kind = page, total, kind

    def _text(self) -> Text:
        if self.kind == "numbers":
            return Text((f"{self.page + 1}", "bold $primary"), (f"/{self.total}", "$muted"))
        return Text(*((("●" if i == self.page else "○") + (" " if i < self.total - 1 else ""),
                       "$primary" if i == self.page else "$muted") for i in range(self.total)))

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._text().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._text().render(buf, rect)
        if self.id is None or not self.total:
            return
        if self.kind == "numbers":
            buf.regions.append(((self.id, (self.page + 1) % self.total), rect))
            return
        for i in range(min(self.total, (rect.w + 1) // DOT_STEP)):
            buf.regions.append(((self.id, i), Rect(rect.x + i * DOT_STEP, rect.y, 1, 1)))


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


class DateState(Model):
    """Date chosen in a calendar, with navigation by day, week, month and year.

        day: DateState = DateState()                 # in the model (today)
        m.set(day=m.day.handle(key))                 # arrows, pgup/pgdn, [ ], { }, t
        m.set(day=m.day.click(msg.target[1]))        # with Calendar(m.day, id="cal")
    """

    value: date = field(default_factory=date.today)

    def move(self, *, days: int = 0, months: int = 0, years: int = 0) -> DateState:
        value = self.value + timedelta(days=days) if days else self.value
        return self.set(value=add_months(value, months + years * MONTHS_IN_YEAR))

    def handles(self, key) -> bool:
        return getattr(key, "name", None) in _DATE_KEYS or getattr(key, "name", None) == "t"

    def handle(self, key) -> DateState:
        name = getattr(key, "name", None)
        if name == "t":
            return self.set(value=date.today())
        return self.move(**_DATE_KEYS[name]) if name in _DATE_KEYS else self

    def click(self, target) -> DateState:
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


class Calendar(Node):
    """Month as a grid. The chosen day is highlighted and today is underlined.

        Calendar(m.day, id="cal")                   # DateState: title with clickable « ‹ › » arrows
        Calendar(2026, 11, selected=23, id="cal")   # fixed month

    Click targets: (id, day) and, with the arrows, (id, "prev"), (id, "next"), (id, "prev-year"), (id, "next-year").
    """

    __slots__ = ("month", "nav", "selected", "today", "year")

    def __init__(self, year: int | DateState, month: int | None = None, *, selected: int | None = None,
                 today: date | None = None, nav: bool | None = None, **layout) -> None:
        super().__init__(**layout)
        if isinstance(year, DateState):
            value = year.value
            year, month, selected = value.year, value.month, value.day
            nav = True if nav is None else nav
        if month is None:
            raise ValueError("Calendar: pass a DateState or (year, month)")
        self.year, self.month, self.selected = year, month, selected
        self.today = today or date.today()
        self.nav = bool(nav)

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
            if self.id is not None:
                buf.regions.append(((self.id, target), Rect(x, rect.y, 1, 1)))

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
                st = Style(fg="$muted") if c >= WEEKEND_COLUMN else Style()
                if (self.year, self.month, day) == (self.today.year, self.today.month, self.today.day):
                    st = st | Style(underline=True, fg="$primary")
                if day == self.selected:
                    st = Style(fg="$bg", bg="$primary", bold=True)
                buf.put(x, y, f"{day:>3}", st.cell, rect)
                if self.id is not None:
                    buf.regions.append(((self.id, day), Rect(x, y, 3, 1)))


class Diff(Node):
    """Difference between two texts, line by line (+ green, - red)."""

    __slots__ = ("lines",)

    def __init__(self, old: str, new: str, *, context: int = 3, **layout) -> None:
        super().__init__(**layout)
        diff = difflib.unified_diff(old.splitlines(), new.splitlines(), "before", "after", n=context, lineterm="")
        self.lines = list(diff)[2:]  # without the ---/+++ header

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max((str_width(line) for line in self.lines), default=0), len(self.lines)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        for i, line in enumerate(self.lines[: rect.h]):
            if line.startswith("@@"):
                st = Style(fg="$secondary")
            elif line.startswith("+"):
                st = Style(fg="$success", bg=None)
            elif line.startswith("-"):
                st = Style(fg="$error")
            else:
                st = Style(fg="$muted")
            buf.put(rect.x, rect.y + i, line, st.cell, rect)


# ---------------------------------------------------------------- JSON and shimmer


def json_tree(data: Any, path: str = "$") -> tuple[TreeNode, ...]:
    """Tree nodes for a JSON value. Each node's key is its path ("$.users[0].name")."""

    def scalar(value: Any) -> tuple[str, str]:
        if isinstance(value, str):
            return json.dumps(value, ensure_ascii=False), "$success"
        if isinstance(value, bool) or value is None:
            return json.dumps(value), "$secondary"
        return json.dumps(value), "$warning"

    def node(label: str, value: Any, where: str) -> TreeNode:
        key = (label, "$primary") if label else ("", None)
        if isinstance(value, dict):
            kids = tuple(node(str(k), v, f"{where}.{k}") for k, v in value.items())
            return TreeNode(Text(key, (f" {{{len(value)}}}", "$muted")), kids, key=where)
        if isinstance(value, list):
            kids = tuple(node(f"[{i}]", v, f"{where}[{i}]") for i, v in enumerate(value))
            return TreeNode(Text(key, (f" [{len(value)}]", "$muted")), kids, key=where)
        text, color = scalar(value)
        return TreeNode(Text(key, (": " if label else "", "$muted"), (text, color)), key=where)

    root = node("", data, path)
    return root.children if root.children else (root,)


class JsonView(Component):
    """Tree of a JSON value, with colored keys and values.

    Navigate with `flatten_tree(json_tree(data), expanded)`.
    """

    __slots__ = ("data", "expanded", "focused", "selected", "tree_id")

    def __init__(self, data: Any, selected: int = 0, expanded: frozenset | set = frozenset(), *,
                 focused: bool = True, **layout) -> None:
        tree_id = layout.pop("id", None)
        super().__init__(**layout)
        self.data, self.selected, self.expanded, self.focused = data, selected, expanded, focused
        self.tree_id = tree_id

    def build(self) -> Node:
        return Tree(json_tree(self.data), self.selected, self.expanded, focused=self.focused, id=self.tree_id)


class Shimmer(Node):
    """Text with a glow passing through it (good for "loading…"). Pass a growing counter."""

    __slots__ = ("base", "frame", "glow", "text")

    def __init__(self, text: str, frame: int, *, base: str = "$muted", glow: str = "$fg", **layout) -> None:
        super().__init__(**layout)
        self.text, self.frame, self.base, self.glow = text, frame, base, glow

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, str_width(self.text)), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        span = len(self.text) + SHIMMER_WIDTH * 2
        center = self.frame % span - SHIMMER_WIDTH
        for i, ch in enumerate(self.text[: rect.w]):
            near = max(0.0, 1 - abs(i - center) / SHIMMER_WIDTH)
            buf.put(rect.x + i, rect.y, ch, Style(fg=blend(self.base, self.glow, near)).cell, rect)
