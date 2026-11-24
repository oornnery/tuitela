"""Built-in frame meter: `TUITELA_PROFILE=1` makes the App time each frame and print a summary on exit.

Phases: view (the app's view function), render (layout and drawing into the buffer), diff (the ANSI
output), write (to the terminal), plus how many messages each frame handled. Unset, the App keeps no
meter and pays one `is None` check per phase.
"""

from __future__ import annotations

import os
import time
from collections.abc import Mapping

PROFILE_ENV = "TUITELA_PROFILE"
PHASES = ("view", "render", "diff", "write")
PERCENTILES = (50, 95)
MS = 1000


def profiling(env: Mapping[str, str] = os.environ) -> bool:
    """True when `TUITELA_PROFILE` is set to anything but empty or "0"."""
    return env.get(PROFILE_ENV, "") not in ("", "0")


def _percentile(values: list[float], pct: int) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, len(ordered) * pct // 100)]


class Meter:
    """Per-frame times by phase. `start()` marks the clock; `lap(phase)` adds the time since the last mark to
    the frame being drawn; `frame(messages)` closes it."""

    __slots__ = ("_current", "_mark", "frames", "messages")

    def __init__(self) -> None:
        self.frames: list[dict[str, float]] = []
        self.messages: list[int] = []
        self._current: dict[str, float] = dict.fromkeys(PHASES, 0.0)
        self._mark = 0.0

    def start(self) -> None:
        self._mark = time.perf_counter()

    def lap(self, phase: str) -> None:
        now = time.perf_counter()
        self._current[phase] += now - self._mark
        self._mark = now

    def frame(self, messages: int) -> None:
        self.frames.append(self._current)
        self.messages.append(messages)
        self._current = dict.fromkeys(PHASES, 0.0)

    def report(self) -> str:
        """The summary: count, mean, percentiles and max of each phase in ms per frame."""
        n = len(self.frames)
        lines = [f"tuitela profile: {n} frames, {sum(self.messages)} messages"]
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
