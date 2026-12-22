"""Record a session as an asciicast v2 file (play with `asciinema play`, convert to GIF with `agg`).

    App(model, update, view, record="demo.cast").run()      # the whole session
    App(model, update, view, keys=AppKeys(record="f11")).run()  # f11 starts and stops a recording
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO

CAST_VERSION = 2


class Recorder:
    """Writes terminal output with timestamps. One JSON line per write, flushed as it goes. `clock` gives the
    seconds the timestamps count (the App's: a recorded tour's pace)."""

    def __init__(self, path: str | Path, size: tuple[int, int],
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.path = Path(path)
        self._clock = clock
        self._start = clock()
        self._file: IO[str] | None = self.path.open("w", encoding="utf-8")
        header = {"version": CAST_VERSION, "width": size[0], "height": size[1], "timestamp": int(time.time()),
                  "env": {"TERM": "xterm-256color"}}
        self._file.write(json.dumps(header) + "\n")

    def write(self, data: str) -> None:
        if self._file is not None and data:
            self._file.write(json.dumps([round(self._clock() - self._start, 4), "o", data]) + "\n")
            self._file.flush()

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None
