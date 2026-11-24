"""Helpers to test apps without a terminal: press keys and compare snapshots.

    m = press(update, Model(), "a", "m", "i", "l", "k", "enter")
    assert_snapshot(view(m), 60, 12, Path(__file__).parent / "snapshots" / "todo.txt")

    t = Tester(App(Model(), update, view))     # the whole App: dialogs, toasts, send()
    t.press("ctrl+c", "enter"); t.click("save"); assert "saved" in t.screen()

To rewrite the snapshots: TUITELA_UPDATE_SNAPSHOTS=1 pytest
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .core.app import Quit, _is_cmd
from .core.keys import Click, Key, MouseMove, Paste, Release, Scroll
from .core.pilot import find_target
from .render.buffer import diff
from .render.export import save_frame
from .render.node import Node, render, render_to_string


def press(update: Callable[[Any, Any], Any], model: Any, *keys: str | Any) -> Any:
    """Apply keys (str) or messages in sequence. Cmds are ignored; Quit stops."""
    for k in keys:
        msg = Key(k) if isinstance(k, str) else k
        try:
            result = update(model, msg)
        except Quit:
            return model
        if isinstance(result, tuple) and len(result) == 2 and _is_cmd(result[1]):
            result = result[0]
        model = result
    return model


def assert_snapshot(node: Node, width: int, height: int, path: str | Path, *, colors: bool = False) -> None:
    """Compare the rendered text with the file. Create the file if it does not exist.

    `colors=True` writes the frame with the ANSI sequences (also catches color and style changes).
    """
    path = Path(path)
    got = (diff(None, render(node, width, height)) if colors else render_to_string(node, width, height)) + "\n"
    if os.environ.get("TUITELA_UPDATE_SNAPSHOTS") or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(got, encoding="utf-8")
        return
    expected = path.read_text(encoding="utf-8")
    if got != expected:
        raise AssertionError(f"snapshot differs: {path}\n--- expected\n{expected}--- got\n{got}")


class Tester:
    """Drive an App without a terminal. Processes effects (dialogs, toasts, send) right away;
    async cmds (tick, functions) do not run."""

    __test__ = False  # pytest must not treat this class as a test

    def __init__(self, app, size: tuple[int, int] = (100, 30), *, cmds: bool = False) -> None:
        self.app = app
        self.size = size
        self.running = True
        app._sync = True
        app._run_cmds = cmds  # True: function cmds and workers run inline, to the end, and their messages are applied
        self._redraw()

    @property
    def model(self) -> Any:
        return self.app.model

    @property
    def dialog(self) -> Any:
        return self.app._dialog

    @property
    def toasts(self) -> list[str]:
        return [t.message for t in self.app._toasts]

    def _redraw(self) -> None:
        self.app._last = self.app.frame(self.size)

    def send(self, msg: Any) -> Tester:
        pending = [msg]
        while pending and self.running:
            self.running = self.app._apply(pending.pop(0))
            while not self.app._queue.empty():
                pending.append(self.app._queue.get_nowait())
            self._redraw()
        return self

    def press(self, *keys: str) -> Tester:
        for k in keys:
            self.send(Key(k))
        return self

    def type(self, text: str) -> Tester:
        return self.press(*text)

    def click(self, target: Any) -> Tester:
        """Click the first point of the node with this `id` (it must be on screen)."""
        rect = find_target(self.app._last, target)
        return self.send(Click(rect.x, rect.y))

    def hover(self, target: Any) -> Tester:
        rect = find_target(self.app._last, target)
        return self.send(MouseMove(rect.x, rect.y))

    def drag(self, source: Any, target: Any) -> Tester:
        """Press on `source`, move to `target` and release there."""
        self.click(source)
        end = find_target(self.app._last, target)
        return self.send(MouseMove(end.x, end.y, "left")).send(Release(end.x, end.y))

    def scroll(self, delta: int, target: Any = None) -> Tester:
        rect = find_target(self.app._last, target) if target is not None else None
        return self.send(Scroll(rect.x if rect else 0, rect.y if rect else 0, delta))

    def paste(self, text: str) -> Tester:
        return self.send(Paste(text))

    def resize(self, width: int, height: int) -> Tester:
        self.size = (width, height)
        self._redraw()
        return self

    def screenshot(self, path: str | Path) -> Path:
        """Save the current frame: .svg, .ans (ANSI colors) or plain text."""
        return save_frame(self.app._last, path)

    def screen(self) -> str:
        return "\n".join(self.app._last.lines())
