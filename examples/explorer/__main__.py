"""Run the explorer: uv run python examples/explorer [folder]"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # makes `explorer` importable from any folder

from explorer.state import start
from explorer.update import update
from explorer.view import view
from tuitela import App

if __name__ == "__main__":
    App(start(Path(sys.argv[1] if len(sys.argv) > 1 else ".")), update, view, border="square").run()
