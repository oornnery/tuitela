"""Run the monitor: uv run python examples/monitor"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # makes `monitor` importable from any folder

from monitor.probe import sample
from monitor.state import Monitor
from monitor.update import update
from monitor.view import view
from tuitela import App

if __name__ == "__main__":
    App(Monitor(), update, view, init=sample, border="square").run()
