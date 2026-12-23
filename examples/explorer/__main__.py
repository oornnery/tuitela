"""Run the explorer: uv run python examples/explorer [folder]"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # makes `explorer` importable from any folder

from explorer.state import start
from explorer.update import previewed, update
from explorer.view import view
from tuitela import App

if __name__ == "__main__":
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    if not root.is_dir():
        sys.exit(f"explorer: {root} is not a folder")
    first, preview = previewed(start(root))
    App(first, update, view, init=preview, border="square").run()
