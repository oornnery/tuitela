"""Run the editor: `uv run python -m examples.editor [file]` (the project is the current folder)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # makes `editor` importable from any folder

from editor.commands import quit_question, start
from editor.keys import update
from editor.view import view
from tuitela import App, AppKeys


def main() -> None:
    model, init = start(Path.cwd(), sys.argv[1] if len(sys.argv) > 1 else None)
    # ctrl+q and ctrl+c are the editor's own keys; both ask through `quit_question`
    App(model, update, view, init=init, keys=AppKeys(quit=()), confirm_quit=quit_question).run()


if __name__ == "__main__":
    main()
