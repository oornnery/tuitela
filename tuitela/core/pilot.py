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

A tour: while the app records, `tour=Tour()` runs the script at a pace a person can follow, draws the pointer
with a ripple on each click and shows the keys pressed in the bottom-left corner. Without a recording the same
script runs at once, so a test and a tour share it.

    App(model, update, view, record="tour.cast").run(autopilot=script, headless=True, tour=Tour())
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
from .cues import EPSILON
from .draw import _Stale
from .keys import Click, Key, MouseMove, Paste, Release, Scroll

SETTLE_ROUNDS = 20  # how many times to wait for follow-up messages before giving up
POLL = 0.02
TYPING = 0.08  # seconds between two typed characters in a tour
STEP = 0.6  # seconds a tour rests after each step (a key, a text, a click)
KEY_LABELS = {" ": "space"}  # captions of keys whose name shows nothing


@dataclass(frozen=True)
class Sync:
    """Marker message: the app resolves `done` after drawing the frame that follows it."""

    done: asyncio.Future


@dataclass(frozen=True)
class Stop:
    """Marker message: the app quits."""


@dataclass(frozen=True)
class Tour:
    """How an autopilot script looks while the app records (`run(autopilot=script, tour=Tour())`): `typing`
    seconds between typed characters, a pause of `step` seconds after each step, the `pointer` drawn with a ripple
    on each click, and `captions` of the keys pressed. The marks go to the terminal and the cast, not to the frame
    the pilot reads (screenshots, `wait_for`)."""

    typing: float = TYPING
    step: float = STEP
    pointer: bool = True
    captions: bool = True

    def __post_init__(self) -> None:
        for name in ("typing", "step"):
            value = getattr(self, name)
            if not (isinstance(value, (int, float)) and value >= 0):
                raise ValueError(f"Tour: {name} takes seconds, 0 or more (got {value!r})")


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

    @property
    def tour(self) -> Tour | None:
        """The tour's options while the app records; None: the script runs at once."""
        cues = self.app._cues
        return cues.tour if cues is not None and self.app._recorder is not None else None

    def screen(self) -> str:
        """The current frame as plain text."""
        return "\n".join(self.app._last.lines()) if self.app._last is not None else ""

    def screenshot(self, path: str | Path) -> Path:
        """Save the current frame: .svg, .ans (ANSI colors) or plain text."""
        return save_frame(self.app._last, path)

    async def pause(self, seconds: float = 0.0) -> None:
        """Wait `seconds`, then until every pending message was handled and drawn."""
        if seconds and self.tour is not None:
            await self._wait(seconds)
        elif seconds:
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
        tour = self.tour
        if tour is None:
            await self.send(*(Key(k) for k in keys))
            return
        for k in keys:
            if tour.captions:
                self.app._cues.caption(KEY_LABELS.get(k, k), self.app._clock.now())
            await self._step((Key(k),), tour.step)

    async def type(self, text: str) -> None:
        tour = self.tour
        if tour is None:
            await self.press(*text)
            return
        for i, ch in enumerate(text):
            if tour.captions:
                self.app._cues.caption(ch, self.app._clock.now(), join=i > 0)
            await self._step((Key(ch),), tour.typing if i < len(text) - 1 else tour.step)

    async def paste(self, text: str) -> None:
        tour = self.tour
        await (self.send(Paste(text)) if tour is None else self._step((Paste(text),), tour.step))

    async def click(self, target: Any) -> None:
        """Press and release the left button on the node with this `id`."""
        rect = find_target(self.app._last, target)
        await self._mouse((Click(rect.x, rect.y), Release(rect.x, rect.y)), rect, click=True)

    async def hover(self, target: Any) -> None:
        rect = find_target(self.app._last, target)
        await self._mouse((MouseMove(rect.x, rect.y),), rect)

    async def drag(self, source: Any, target: Any) -> None:
        """Press on `source`, move to `target` and release there."""
        start, end = find_target(self.app._last, source), find_target(self.app._last, target)
        await self._mouse((Click(start.x, start.y),), start, click=True)
        await self._mouse((MouseMove(end.x, end.y, "left"), Release(end.x, end.y)), end)

    async def scroll(self, delta: int, target: Any = None) -> None:
        rect = find_target(self.app._last, target) if target is not None else None
        at = Rect(0, 0, 1, 1) if rect is None else rect
        await self._mouse((Scroll(at.x, at.y, delta),), rect)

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

    async def _mouse(self, msgs: tuple, at: Rect | None, click: bool = False) -> None:
        """Send mouse events; in a tour the pointer moves to `at` first (None: it stays), with a ripple on a click."""
        tour = self.tour
        if tour is None:
            await self.send(*msgs)
            return
        if tour.pointer and at is not None:
            self.app._cues.point(at.x, at.y, self.app._clock.now() if click else None)
        await self._step(msgs, tour.step)

    async def _step(self, msgs: tuple, seconds: float) -> None:
        """A step of a tour: send `msgs`, draw the frame with the marks, then rest `seconds`."""
        await self.send(*msgs, _Stale())
        await self._wait(seconds)

    async def _wait(self, seconds: float) -> None:
        """Wait `seconds` on the tour's clock, drawing again each time a ripple or a caption fades meanwhile."""
        clock, cues = self.app._clock, self.app._cues
        end = clock.now() + seconds
        while (left := end - clock.now()) > EPSILON:
            fade = cues.next_fade(clock.now())
            nap = left if fade is None else min(left, fade)
            await clock.sleep(nap)
            if fade is not None and fade <= left:
                await self.send(_Stale())
