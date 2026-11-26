"""Record a session as an asciicast v2 file (play with `asciinema play`, convert to GIF with `agg`).

    App(model, update, view, record="demo.cast").run()      # the whole session
    App(model, update, view, keys=AppKeys(record="f11")).run()  # f11 starts and stops a recording
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import IO

CAST_VERSION = 2


class Recorder:
    """Writes terminal output with timestamps. One JSON line per write, flushed as it goes."""

    def __init__(self, path: str | Path, size: tuple[int, int]) -> None:
        self.path = Path(path)
        self._start = time.monotonic()
        self._file: IO[str] | None = self.path.open("w", encoding="utf-8")
        header = {"version": CAST_VERSION, "width": size[0], "height": size[1], "timestamp": int(time.time()),
                  "env": {"TERM": "xterm-256color"}}
        self._file.write(json.dumps(header) + "\n")

    def write(self, data: str) -> None:
        if self._file is not None and data:
            self._file.write(json.dumps([round(time.monotonic() - self._start, 4), "o", data]) + "\n")
            self._file.flush()

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None
