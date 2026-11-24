"""Drive a running app from a script: press keys, click, wait for text. For automated workflows and tests.

    async def script(pilot):
        await pilot.press("a")
        await pilot.type("buy milk")
        await pilot.press("enter")
        await pilot.click(("todos", 0))
        await pilot.wait_for("1/3 done")
        pilot.screenshot("todo.svg")

    App(model, update, view).run(autopilot=script)                    # in the real terminal, as a demo
    final = App(model, update, view).run(autopilot=script, headless=True)   # no terminal: pytest, CI

Unlike `Tester`, the app runs for real: cmds, timers and workers all execute. The app quits when
the script returns; an exception in the script stops the app and is raised by `run()`.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..render.buffer import Buffer
from ..render.export import save_frame
from ..render.geometry import Rect
from ..render.node import key_path
from .keys import Click, Key, MouseMove, Paste, Release, Scroll

SETTLE_ROUNDS = 20  # how many times to wait for follow-up messages before giving up
POLL = 0.02


@dataclass(frozen=True)
class Sync:
    """Marker message: the app resolves `done` after drawing the frame that follows it."""

    done: asyncio.Future


@dataclass(frozen=True)
class Stop:
    """Marker message: the app quits."""


def find_target(buf: Buffer | None, target: Any) -> Rect:
    """Where the node with this `id` was drawn, or else the widget with this focus key: the field path of its
    state ("draft", "page.form") or its `key=`. Raises if it is not on screen."""
    for found, rect in (buf.regions if buf is not None else ()):
        if found == target:
            return rect
    path = key_path(target)
    for key, _, rect, _ in (buf.widgets if buf is not None else ()):
        if key == path:
            return rect
    raise AssertionError(f"target is not on screen: {target!r}")


class Pilot:
    def __init__(self, app: Any) -> None:
        self.app = app

    @property
    def model(self) -> Any:
        return self.app.model

    def screen(self) -> str:
        """The current frame as plain text."""
        return "\n".join(self.app._last.lines()) if self.app._last is not None else ""

    def screenshot(self, path: str | Path) -> Path:
        """Save the current frame: .svg, .ans (ANSI colors) or plain text."""
        return save_frame(self.app._last, path)

    async def pause(self, seconds: float = 0.0) -> None:
        """Wait `seconds`, then until every pending message was handled and drawn."""
        if seconds:
            await asyncio.sleep(seconds)
        for _ in range(SETTLE_ROUNDS):
            done = asyncio.get_running_loop().create_future()
            self.app._queue.put_nowait(Sync(done))
            await done
            if self.app._queue.empty():
                return

    async def send(self, *msgs: Any) -> None:
        for msg in msgs:
            self.app._queue.put_nowait(msg)
        await self.pause()

    async def press(self, *keys: str) -> None:
        await self.send(*(Key(k) for k in keys))

    async def type(self, text: str) -> None:
        await self.press(*text)

    async def paste(self, text: str) -> None:
        await self.send(Paste(text))

    async def click(self, target: Any) -> None:
        """Press and release the left button on the node with this `id`."""
        rect = find_target(self.app._last, target)
        await self.send(Click(rect.x, rect.y), Release(rect.x, rect.y))

    async def hover(self, target: Any) -> None:
        rect = find_target(self.app._last, target)
        await self.send(MouseMove(rect.x, rect.y))

    async def drag(self, source: Any, target: Any) -> None:
        """Press on `source`, move to `target` and release there."""
        start, end = find_target(self.app._last, source), find_target(self.app._last, target)
        await self.send(Click(start.x, start.y))
        await self.send(MouseMove(end.x, end.y, "left"), Release(end.x, end.y))

    async def scroll(self, delta: int, target: Any = None) -> None:
        rect = find_target(self.app._last, target) if target is not None else Rect(0, 0, 1, 1)
        await self.send(Scroll(rect.x, rect.y, delta))

    async def wait_for(self, text: str, timeout: float = 5.0) -> None:
        """Wait until `text` is on screen. Raises TimeoutError with the screen if it never shows up."""
        deadline = time.monotonic() + timeout
        while True:
            await self.pause()
            if text in self.screen():
                return
            if time.monotonic() > deadline:
                raise TimeoutError(f"{text!r} did not appear in {timeout}s. Screen:\n{self.screen()}")
            await asyncio.sleep(POLL)

    async def quit(self) -> None:
        self.app._queue.put_nowait(Stop())
