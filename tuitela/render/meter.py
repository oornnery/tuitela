"""Built-in frame meter: `TUITELA_PROFILE=1` makes the App time each frame and print a summary on exit;
`App(meter=True)` keeps it without the summary, for a `FrameMeter` on screen.

Phases: view (the app's view function), render (layout and drawing into the buffer), diff (the ANSI
output), write (to the terminal), plus how many messages each frame handled and the bytes it wrote. Without
either, the App keeps no meter and pays one `is None` check per phase.
"""

from __future__ import annotations

import os
import time
from collections import deque
from collections.abc import Mapping
from typing import NamedTuple

PROFILE_ENV = "TUITELA_PROFILE"
PHASES = ("view", "render", "diff", "write")
PERCENTILES = (50, 95)
MS = 1000
KEPT_FRAMES = 10_000  # frames kept for the summary (the last ones): a long session does not grow without end


def profiling(env: Mapping[str, str] = os.environ) -> bool:
    """True when `TUITELA_PROFILE` is set to anything but empty or "0"."""
    return env.get(PROFILE_ENV, "") not in ("", "0")


def _percentile(values: list[float], pct: int) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, len(ordered) * pct // 100)]


class MeterStats(NamedTuple):
    """The last second (or so) of frames: what a `FrameMeter` shows."""

    fps: float
    frame_ms: float  # mean time to build and write a frame
    frame_ms_max: float
    messages_per_s: float
    bytes_per_s: float


class Meter:
    """Per-frame times by phase. `start()` marks the clock; `lap(phase)` adds the time since the last mark to
    the frame being drawn; `frame(messages, written)` closes it."""

    __slots__ = ("_current", "_mark", "count", "frames", "messages", "sizes", "times", "total_messages")

    def __init__(self) -> None:
        self.frames: deque[dict[str, float]] = deque(maxlen=KEPT_FRAMES)
        self.messages: deque[int] = deque(maxlen=KEPT_FRAMES)
        self.times: deque[float] = deque(maxlen=KEPT_FRAMES)  # when each frame ended (perf_counter)
        self.sizes: deque[int] = deque(maxlen=KEPT_FRAMES)  # bytes each frame wrote
        self.count = self.total_messages = 0
        self._current: dict[str, float] = dict.fromkeys(PHASES, 0.0)
        self._mark = 0.0

    def start(self) -> None:
        self._mark = time.perf_counter()

    def lap(self, phase: str) -> None:
        now = time.perf_counter()
        self._current[phase] += now - self._mark
        self._mark = now

    def frame(self, messages: int, written: int = 0) -> None:
        self.frames.append(self._current)
        self.messages.append(messages)
        self.times.append(time.perf_counter())
        self.sizes.append(written)
        self.count += 1
        self.total_messages += messages
        self._current = dict.fromkeys(PHASES, 0.0)

    def recent(self, seconds: float = 1.0) -> MeterStats:
        """Frames per second, frame time, messages and bytes per second over the last `seconds`."""
        since = time.perf_counter() - seconds
        totals: list[float] = []
        messages = written = 0
        for i in range(len(self.times) - 1, -1, -1):
            if self.times[i] < since:
                break
            totals.append(sum(self.frames[i].values()) * MS)
            messages += self.messages[i]
            written += self.sizes[i]
        if not totals:
            return MeterStats(0.0, 0.0, 0.0, 0.0, 0.0)
        n = len(totals)
        return MeterStats(n / seconds, sum(totals) / n, max(totals), messages / seconds, written / seconds)

    def report(self) -> str:
        """The summary: count, mean, percentiles and max of each phase in ms per frame."""
        n = len(self.frames)
        lines = [f"tuitela profile: {self.count} frames, {self.total_messages} messages"]
        if not n:
            return lines[0] + "\n"
        heads = "".join(f"{f'p{p}':>8}" for p in PERCENTILES)
        lines.append(f"{'ms/frame':<10}{'mean':>8}{heads}{'max':>8}")
        rows = {phase: [f[phase] * MS for f in self.frames] for phase in PHASES}
        rows["total"] = [sum(f.values()) * MS for f in self.frames]
        rows["messages"] = [float(m) for m in self.messages]
        for name, values in rows.items():
            cols = "".join(f"{_percentile(values, p):8.2f}" for p in PERCENTILES)
            lines.append(f"{name:<10}{sum(values) / n:8.2f}{cols}{max(values):8.2f}")
        return "\n".join(lines) + "\n"
