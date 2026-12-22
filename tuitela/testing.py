"""Helpers to test apps without a terminal: drive the whole App and compare snapshots.

    t = Tester(App(Model(), update, view))     # the whole App: focus, widgets, dialogs, toasts, send()
    t.press("ctrl+c", "enter"); t.click("save"); assert "saved" in t.screen()
    t.click("draft")                           # a widget by the field path of its state (or its key=)
    t.tick()                                   # each active @update.every timer fires once
    t.batch(Key("a"), Key("b"))                # messages read together, as from one terminal read
    assert_snapshot(t.app, 60, 12, Path(__file__).parent / "snapshots" / "todo.txt")

To rewrite the snapshots: TUITELA_UPDATE_SNAPSHOTS=1 pytest
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .core.app import App, Resize, _Tick
from .core.keys import Click, Key, MouseMove, Paste, Release, Scroll
from .core.pilot import find_target
from .core.terminal import HeadlessTerminal
from .render.buffer import diff
from .render.export import save_frame
from .render.node import Node, render

POINT_SIZE = 2  # (x, y)


def assert_snapshot(node: Node | App, width: int, height: int, path: str | Path, *, colors: bool = False) -> None:
    """Compare the rendered text with the file. A missing file fails: TUITELA_UPDATE_SNAPSHOTS=1 writes it.

    `node` is a node, or an App (its whole frame: focus, footer, dialogs). `colors=True` writes the frame with
    the ANSI sequences (also catches color and style changes).
    """
    path = Path(path)
    buf = node.frame((width, height)) if isinstance(node, App) else render(node, width, height)
    got = (diff(None, buf) if colors else "\n".join(buf.lines()).rstrip("\n")) + "\n"
    if os.environ.get("TUITELA_UPDATE_SNAPSHOTS"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(got, encoding="utf-8")
        return
    if not path.exists():
        raise AssertionError(f"snapshot missing: {path} (TUITELA_UPDATE_SNAPSHOTS=1 writes it)\n--- got\n{got}")
    expected = path.read_text(encoding="utf-8")
    if got != expected:
        raise AssertionError(f"snapshot differs: {path}\n--- expected\n{expected}--- got\n{got}")


def is_point(target: Any) -> bool:
    return (isinstance(target, tuple) and len(target) == POINT_SIZE
            and all(type(n) is int for n in target))


class Tester:
    """Drive an App without a terminal. Processes effects (dialogs, toasts, send) and the callbacks a frame
    reports (a timer or an animation that ended) right away; async cmds do not run."""

    __test__ = False  # pytest must not treat this class as a test

    def __init__(self, app, size: tuple[int, int] = (100, 30), *, cmds: bool = False) -> None:
        self.app = app
        self.size = size
        self.running = True
        app._sync = True
        app._run_cmds = cmds  # True: function cmds and workers run inline, to the end, and their messages are applied
        app._size = size
        app._spawn(app.init)  # as `run()` starts: the init cmd, then the size, then the first frame
        self.send(Resize(*size))

    @property
    def model(self) -> Any:
        """The model of the screen on top, under any dialog (`dialog` is the dialog's own model)."""
        app = self.app
        if not app._modal:
            return app.model
        return next(s.model for s in reversed(app._screens) if not s.modal)

    @property
    def dialog(self) -> Any:
        """The model of the dialog on top (a modal screen), or None."""
        return self.app.model if self.app._modal else None

    @property
    def toasts(self) -> list[str]:
        return [t.message for t in self.app._toasts]

    @property
    def focus(self) -> Any:
        """The focus key: the path of the focused widget's state, e.g. ("draft",), or None."""
        return self.app._focus

    def tick(self) -> Tester:
        """Fire each `@update.every` timer active now, once (timers do not run on their own in the Tester)."""
        timers = getattr(self.app.update, "timers", None)
        for timer in (timers(self.app.model) if callable(timers) else ()):
            self.send(_Tick(timer, self.app._token))
        return self

    def _queued(self) -> list[Any]:
        out = []
        while not self.app._queue.empty():
            out.append(self.app._queue.get_nowait())
        return out

    def _redraw(self) -> None:
        self.app._last = self.app.frame(self.size)
        self._apply_all(self._queued())  # what the frame reported, as the App does after a frame

    def _apply_all(self, pending: list[Any]) -> None:
        while pending and self.running:
            self.running = self.app._apply(pending.pop(0))
            pending += self._queued()
            self.app._last = self.app.frame(self.size)
            pending += self._queued()

    def send(self, msg: Any) -> Tester:
        self._apply_all([msg])
        return self

    def batch(self, *msgs: Any) -> Tester:
        """Apply messages read together, as the App does with one terminal read (`App._handle_batch`): no frame is
        drawn between them (the routing builds one only when it must), then one frame. What they queued (a pop, a
        dialog's answer) runs after, as in `send`."""
        term = HeadlessTerminal(self.size)
        _, self.running = self.app._handle_batch(term, list(msgs))
        self.size = self.app._size
        if self.running:
            self._redraw()
        return self

    def press(self, *keys: str) -> Tester:
        for k in keys:
            self.send(Key(k))
        return self

    def type(self, text: str) -> Tester:
        return self.press(*text)

    def click(self, target: Any = None, *, text: str | None = None) -> Tester:
        """Click the first point of the node with this `id` or key (it must be on screen); a point `(x, y)` of
        two ints; or `text=`, the first cell of that text on screen (it must appear exactly once)."""
        if text is not None:
            x, y = self._find_text(text)
        elif is_point(target):
            x, y = target
        else:
            rect = find_target(self.app._last, target)
            x, y = rect.x, rect.y
        return self.send(Click(x, y))

    def _find_text(self, text: str) -> tuple[int, int]:
        found = [(line.index(text, i), y) for y, line in enumerate(self.app._last.lines())
                 for i in range(len(line)) if line.startswith(text, i)]
        if not found:
            raise AssertionError(f"text is not on screen: {text!r}")
        if len(found) > 1:
            raise AssertionError(f"text is on screen {len(found)} times, click it by point or id: {text!r}")
        return found[0]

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
        """A new terminal size: the app gets `Resize(width, height)` and the frame is drawn at that size."""
        self.size = self.app._size = (width, height)
        return self.send(Resize(width, height))

    def screenshot(self, path: str | Path) -> Path:
        """Save the current frame: .svg, .ans (ANSI colors) or plain text."""
        return save_frame(self.app._last, path)

    def screen(self) -> str:
        return "\n".join(self.app._last.lines())
