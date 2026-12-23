"""Running the app so that no command it left in the background outlives it, however it closes."""

from __future__ import annotations

import os
import signal
import sys

from tuitela import App

from ..agent.background import stop_commands

CLOSED_BY = (signal.SIGTERM,) if os.name == "nt" else (signal.SIGTERM, signal.SIGHUP)  # killed; terminal closed
SIGNALLED = 128  # what a shell adds to the signal in the exit code


def closed(signum: int, _frame: object) -> None:
    """Leave as a normal exit does, so what has to run at the end runs. Once: a second signal must not cut it."""
    for s in CLOSED_BY:
        signal.signal(s, signal.SIG_IGN)
    sys.exit(SIGNALLED + signum)


def run(app: App, **how) -> None:
    for s in CLOSED_BY:
        signal.signal(s, closed)
    try:
        app.run(**how)
    finally:
        stop_commands([(c.root, c.id) for t in app.base_model().talks for c in t.commands])
