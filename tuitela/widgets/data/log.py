"""Log and LogState: append-only lines that keep the view at the end, with levels, colors and timestamps.

    log: LogState = LogState(max_lines=500)                 # in the model
    m.set(log=m.log.write("connected", level="success"))   # anywhere in update: a new state
    Log(m.log, timestamps=True, grow=1)                     # in the view
"""

from __future__ import annotations

import time
from collections.abc import Collection, Hashable
from dataclasses import dataclass
from typing import Any

from ...core.keys import WHEEL_LINES, Click, Scroll
from ...core.state import Model, clamp
from ...render.buffer import Buffer
from ...render.node import Rect, Text, Widget
from ...render.options import LogLevel
from ...render.style import Style, StyleLike, as_style

LEVELS = {"debug": "$muted", "info": "$fg", "success": "$success", "warning": "$warning", "error": "$error"}
LOG_STEPS = {"up": 1, "k": 1, "down": -1, "j": -1, "pgup": 10, "pgdn": -10}  # lines up from the end
LOG_ENDS = ("home", "end")
TIME_FORMAT = "%H:%M:%S "
MAX_LINES = 1000
HINT = Style(fg="$bg", bg="$primary", bold=True)
FILTER_CACHE = 8  # (lines, levels) whose filtered lines are kept


@dataclass(frozen=True, slots=True)
class LogLine:
    text: str
    level: LogLevel = "info"
    time: float = 0.0  # seconds since the epoch, when it was written


class LogState(Model):
    """The lines of a log (the last `max_lines`), how far the view is scrolled up from the end (`offset`; 0
    follows the end) and how many lines arrived while it was scrolled up (`unseen`).

        m.log.write("disk almost full", level="warning")     # debug, info, success, warning, error

    Keys (routed by the App to the focused `Log`): ↑/↓ (k/j), pgup/pgdn and the wheel scroll; end (or a click on
    the "new lines" hint) goes back to following the end, home to the first line.
    """

    lines: tuple[LogLine, ...] = ()
    max_lines: int = MAX_LINES
    offset: int = 0
    unseen: int = 0

    hints = (("↑/↓", "scroll"), ("end", "follow"))

    def __len__(self) -> int:
        return len(self.lines)

    def write(self, text: str, level: LogLevel = "info") -> LogState:
        """Add `text` (one line per "\\n") at the end; the oldest lines go past `max_lines`. While the view is
        scrolled up it stays where it is and the new lines are counted in `unseen`."""
        if level not in LEVELS:
            raise ValueError(f"LogState.write: level must be one of {', '.join(LEVELS)} (got {level!r})")
        now = time.time()
        added = tuple(LogLine(part, level, now) for part in str(text).split("\n"))
        lines = (*self.lines, *added)[-self.max_lines :]
        if self.offset == 0:
            return self.set(lines=lines)
        offset = min(self.offset + len(added), max(0, len(lines) - 1))
        return self.set(lines=lines, offset=offset, unseen=self.unseen + len(added))

    def clear(self) -> LogState:
        return self.set(lines=(), offset=0, unseen=0)

    def scroll(self, lines: int) -> LogState:
        """Scroll `lines` up (negative: down); at the end it follows new lines again."""
        offset = clamp(self.offset + lines, 0, max(0, len(self.lines) - 1))
        return self.set(offset=offset, unseen=self.unseen if offset else 0)

    def handles(self, msg: Any) -> bool:
        name = getattr(msg, "name", None)
        return name in LOG_STEPS or name in LOG_ENDS or isinstance(msg, Scroll)

    def handle(self, msg: Any) -> LogState:
        if isinstance(msg, Scroll):
            return self.scroll(-msg.delta * WHEEL_LINES)
        name = getattr(msg, "name", "")
        if name == "end":
            return self.scroll(-self.offset)
        if name == "home":
            return self.scroll(len(self.lines))
        return self.scroll(LOG_STEPS.get(name, 0))


class Log(Widget):
    """The last lines of a `LogState` that fit, colored by level; the newest at the bottom.

        Log(m.log)                         # follows the end; scrolled up, a hint counts the new lines below
        Log(m.log, timestamps=True)        # "12:03:04 connected"
        Log(m.log, levels={"warning", "error"})   # only the lines of these levels (the state keeps them all)
    """

    __slots__ = ("levels", "timestamps")
    own_targets = True

    def __init__(self, state: LogState, *, timestamps: bool = False, levels: Collection[str] | None = None,
                 key: Hashable | None = None, style: StyleLike = None,
                 **layout) -> None:
        super().__init__(style, state=state, key=key, **layout)
        self.timestamps = timestamps
        self.levels = None if levels is None else frozenset(levels)

    def wired(self) -> bool:
        return self.pinned is None

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return msg.target == (self._tag(), "end")
        return self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        if isinstance(msg, Click):
            return self.state.scroll(-self.state.offset), ()
        return self.state.handle(msg), ()

    def _line(self, line: LogLine) -> Text:
        stamp = (time.strftime(TIME_FORMAT, time.localtime(line.time)), "$muted") if self.timestamps else ""
        return Text(stamp, (line.text, LEVELS.get(line.level, "$fg")), style=self.style, wrap=False)

    def _shown(self) -> tuple[LogLine, ...]:
        lines = self.state.lines
        return lines if self.levels is None else _filtered(lines, self.levels)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, len(self._shown())

    def _render(self, buf: Buffer, rect: Rect) -> None:
        state = self.state
        lines = self._shown()
        offset = min(state.offset, max(0, len(lines) - rect.h))
        end = len(lines) - offset
        start = max(0, end - rect.h)
        for row, line in enumerate(lines[start:end]):
            self._line(line).render(buf, Rect(rect.x, rect.y + row, rect.w, 1))
        if offset and state.unseen:
            self._hint(buf, rect, state.unseen)

    def _hint(self, buf: Buffer, rect: Rect, unseen: int) -> None:
        """"↓ 3 new lines" on the last row, a button that goes back to the end."""
        label = f" ↓ {unseen} new line{'s' if unseen > 1 else ''} "
        width = min(rect.w, len(label))
        hint = Rect(rect.x + max(0, rect.w - width), rect.y + rect.h - 1, width, 1)
        buf.put(hint.x, hint.y, label, as_style(HINT).cell, hint)
        buf.regions.append(((self._tag(), "end"), hint))


# (id(lines), levels) -> (lines, the lines of those levels): a long log is filtered once per change, not per frame
_FILTERED: dict[tuple[int, frozenset], tuple[tuple[LogLine, ...], tuple[LogLine, ...]]] = {}


def _filtered(lines: tuple[LogLine, ...], levels: frozenset) -> tuple[LogLine, ...]:
    key = (id(lines), levels)
    found = _FILTERED.get(key)
    if found is not None and found[0] is lines:
        return found[1]
    shown = tuple(line for line in lines if line.level in levels)
    if len(_FILTERED) >= FILTER_CACHE:
        del _FILTERED[next(iter(_FILTERED))]
    _FILTERED[key] = (lines, shown)
    return shown
