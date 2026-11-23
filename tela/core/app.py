"""Elm-style application loop: model -> update(model, msg) -> view(model).

`update` returns the new model, or `(model, cmd)`. A cmd is:
  - an async function: runs on the event loop; its return value becomes a message
  - a plain function: runs in a thread (does not block the screen); its return value becomes a message
  - an async generator: each `yield` becomes a message (streaming)
  - a list of cmds
  - an effect from `tela.effects`: send, toast, confirm, prompt, palette, pick_theme
A cmd that returns None produces no message.

`subscriptions(model)` returns the active subscriptions (e.g. `[every(0.1, Tick())]`); the App starts and
stops the timers as the list changes.
"""

from __future__ import annotations

import asyncio
import base64
import inspect
import os
import runpy
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ..layout.overlay import Overlay, layers
from ..render.buffer import Buffer, diff
from ..render.export import to_svg
from ..render.node import Node, render
from ..render.record import Recorder
from ..render.style import cell_style, color_mode, default_border, set_border
from ..render.theme import SetTheme, Theme, current_theme, set_theme
from ..widgets.lists import Toast, Toasts
from .effects import Copy, Effect, Every, OpenDialog, Send, ShowToast, pick_theme
from .keys import Click, Key, KeyParser, MouseMove, Paste, Press, Release, Scroll
from .pilot import Pilot, Stop, Sync
from .selection import MouseSelection, highlight, select_step
from .terminal import HeadlessTerminal, open_terminal
from .worker import CancelWork, Work, WorkCancelled, WorkDone, WorkFailed, run_job, run_job_now


class Quit(Exception):
    """Raise inside `update` (or use `quit` as a shortcut action) to end the app."""


def quit(*_: Any) -> Any:
    """Shortcut action that ends the app: `keys.bind("q", help="quit")(quit)`."""
    raise Quit


@dataclass(frozen=True, slots=True)
class Resize:
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class _Stale:
    """The frame on screen went out of date by itself (a clock ticked): draw again."""


@dataclass(frozen=True, slots=True)
class _Crash:
    error: BaseException


Cmd = Any


def tick(seconds: float, msg: Any) -> Cmd:
    """Cmd that delivers `msg` after `seconds`."""

    async def _tick() -> Any:
        await asyncio.sleep(seconds)
        return msg

    return _tick


def _run_now(cmd: Any) -> list[Any]:
    """Run a function cmd to the end without the app's event loop (Tester) and return its messages."""
    if inspect.isasyncgenfunction(cmd):
        async def collect() -> list[Any]:
            return [msg async for msg in cmd()]

        return asyncio.run(collect())
    if inspect.iscoroutinefunction(cmd):
        return [asyncio.run(cmd())]
    return [cmd()]


def _is_cmd(x: Any) -> bool:
    return x is None or callable(x) or isinstance(x, (list, Effect))


@dataclass(frozen=True, slots=True)
class _ToastGone:
    id: int


Subscriptions = Callable[[Any], Iterable[Every]]
RELOAD_POLL = 0.5


class App:
    Quit = Quit

    def __init__(
        self,
        model: Any,
        update: Callable[[Any, Any], Any],
        view: Callable[[Any], Node],
        *,
        init: Cmd = None,
        subscriptions: Subscriptions | None = None,
        theme: str | Theme = "tokyo-night",
        border: str | None = None,
        mouse: bool = True,
        hover: bool = False,
        select: bool = False,
        background: bool = True,
        quit_on_ctrl_c: bool = True,
        hot_reload: bool = False,
        screenshot_key: str | None = None,
        theme_key: str | None = None,
        record: str | Path | None = None,
        record_key: str | None = None,
        alt_screen: bool = True,
        fps: int = 60,
    ) -> None:
        self.model = model
        self.update = update
        self.view = view
        self.init = init
        self.subscriptions = subscriptions
        self.theme = set_theme(theme)
        if border is not None:
            set_border(border)  # default for Panel, Modal, dialogs and Box(border=True)
        self.mouse = mouse
        self.hover = hover
        # True: a left drag inside a `selectable` node selects its text and copies it on release
        self.select = select
        self._selection = MouseSelection()
        self.selected_text: str | None = None  # text of the last mouse selection
        self.background = background
        # False: ctrl+c reaches update as Key("ctrl+c") (e.g. to ask for confirmation)
        self.quit_on_ctrl_c = quit_on_ctrl_c
        self.hot_reload = hot_reload
        self.screenshot_key = screenshot_key
        self.theme_key = theme_key  # e.g. "ctrl+t" opens the theme picker with no code in the app
        self.record = record  # path of an asciicast file: records the whole session
        self.record_key = record_key  # e.g. "f11": starts and stops a recording
        self.alt_screen = alt_screen
        self.frame_time = 1 / fps
        self._queue: asyncio.Queue = asyncio.Queue()
        self._tasks: set[asyncio.Task] = set()
        self._subs: dict[Every, asyncio.Task] = {}
        self._last: Buffer | None = None
        self._dialog: Any = None
        self._toasts: tuple[Toast, ...] = ()
        self._toast_seq = 0
        self._sync = False  # True in the Tester: no event loop, only synchronous effects
        self._run_cmds = False  # Tester(cmds=True): run cmds and workers inline, to the end
        self._workers: dict[Any, tuple[asyncio.Task, threading.Event]] = {}
        self._recorder: Recorder | None = None
        self._size = (0, 0)
        self._refresh: asyncio.TimerHandle | None = None  # pending redraw asked by a clock
        self._waiting: list[asyncio.Future] = []  # pilot markers resolved after the next draw
        self._term: Any = None
        self.copied: str | None = None  # last text sent to the clipboard

    def run(self, *, autopilot: Callable[[Pilot], Any] | None = None, headless: bool = False,
            size: tuple[int, int] = (100, 30)) -> Any:
        """Run until Quit or ctrl+c and return the final model.

        `autopilot` is an async function that receives a `Pilot` and drives the app (press, click,
        wait_for...); the app quits when it returns. `headless=True` runs without a terminal, with a
        screen of `size`: for tests and automated workflows.
        """
        if headless and autopilot is None:
            raise ValueError("run: headless=True needs an autopilot script, or the app would never end")
        asyncio.run(self._main(autopilot, HeadlessTerminal(size) if headless else None))
        return self.model

    # ------------------------------------------------------------ commands and effects

    def _spawn(self, cmd: Cmd) -> None:
        if cmd is None:
            return
        if isinstance(cmd, list):
            for c in cmd:
                self._spawn(c)
            return
        if isinstance(cmd, Effect):
            self._effect(cmd)
            return
        if isinstance(cmd, Every):
            raise TypeError("every() is a subscription: return it from App(subscriptions=...), not as a cmd")
        if self._sync:
            if self._run_cmds:
                self._queue_all(m for m in _run_now(cmd) if m is not None)
            return

        async def runner() -> None:
            if inspect.isasyncgenfunction(cmd):
                async for msg in cmd():
                    if msg is not None:
                        self._queue.put_nowait(msg)
                return
            if inspect.iscoroutinefunction(cmd):
                result = await cmd()
            else:
                result = await asyncio.to_thread(cmd)
            if result is not None:
                self._queue.put_nowait(result)

        self._track(asyncio.ensure_future(runner()))

    def _track(self, task: asyncio.Task) -> None:
        self._tasks.add(task)
        task.add_done_callback(self._task_done)

    def _queue_all(self, events: Iterable[Any]) -> None:
        for event in events:
            self._queue.put_nowait(event)

    def _task_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        error = None if task.cancelled() else task.exception()
        if error is not None:
            self._queue.put_nowait(_Crash(error))

    def _effect(self, eff: Effect) -> None:
        match eff:
            case Send(msg=msg):
                self._queue.put_nowait(msg)
            case ShowToast():
                self._toast_seq += 1
                tid = self._toast_seq
                self._toasts = self._toasts + (Toast(eff.message, eff.kind, eff.title, tid),)
                if not self._sync:
                    asyncio.get_running_loop().call_later(eff.seconds, self._queue.put_nowait, _ToastGone(tid))
            case OpenDialog(dialog=dialog):
                self._dialog = dialog
            case Work():
                self._start_work(eff)
            case CancelWork(name=name):
                if name in self._workers:
                    self._workers[name][0].cancel()
            case Copy(text=text):
                self.copied = text
                if self._term is not None:
                    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
                    self._term.write(f"\x1b]52;c;{payload}\x07")

    def _start_work(self, job: Work) -> None:
        if self._sync:
            if self._run_cmds:
                self._queue_all(run_job_now(job))
            return
        loop = asyncio.get_running_loop()
        stop = threading.Event()
        old = self._workers.get(job.name) if job.exclusive else None

        async def runner() -> None:
            try:
                result = await run_job(job, stop, lambda msg: loop.call_soon_threadsafe(self._queue.put_nowait, msg))
            except asyncio.CancelledError:
                stop.set()  # a generator running in a thread stops at its next yield
                if self._workers.get(job.name, (None,))[0] is task:  # replaced jobs end quietly
                    self._queue.put_nowait(WorkCancelled(job.name))
                raise
            except Exception as e:
                self._queue.put_nowait(WorkFailed(job.name, f"{type(e).__name__}: {e}"))
            else:
                self._queue.put_nowait(WorkDone(job.name, result))
            finally:
                if self._workers.get(job.name, (None,))[0] is task:
                    del self._workers[job.name]

        task = asyncio.ensure_future(runner())
        self._workers[job.name] = (task, stop)
        self._track(task)
        if old is not None:
            old[0].cancel()

    def notify(self, message: str, kind: str = "info", title: str | None = None) -> None:
        """Show a toast from outside update (e.g. the App's own errors)."""
        self._effect(ShowToast(message, kind, title))

    def _sync_subscriptions(self) -> None:
        if self.subscriptions is None or self._sync:
            return
        wanted = set(self.subscriptions(self.model))
        for sub in set(self._subs) - wanted:
            self._subs.pop(sub).cancel()
        for sub in wanted - set(self._subs):

            async def loop(sub: Every = sub) -> None:
                while True:
                    await asyncio.sleep(sub.seconds)
                    self._queue.put_nowait(sub.msg)

            self._subs[sub] = asyncio.ensure_future(loop())

    # ------------------------------------------------------------ messages

    def _target(self, msg: Any) -> Any:
        """Fill the `target` of mouse events with the id of the node drawn there."""
        if isinstance(msg, (Click, Release, Scroll, MouseMove)) and self._last is not None:
            return replace(msg, target=self._last.target_at(msg.x, msg.y))
        return msg

    def _apply(self, msg: Any) -> bool:
        """Process one message. Return False to stop."""
        if isinstance(msg, _Crash):
            raise msg.error
        if isinstance(msg, Stop):
            return False
        if isinstance(msg, _Stale):
            return True
        if isinstance(msg, Sync):
            self._waiting.append(msg.done)
            return True
        if isinstance(msg, Key) and self.record_key and msg.name == self.record_key:
            self._toggle_recording()
            return True
        if isinstance(msg, Key) and msg.name == "ctrl+c" and self.quit_on_ctrl_c:
            return False
        if isinstance(msg, _ToastGone):
            self._toasts = tuple(t for t in self._toasts if t.id != msg.id)
            return True
        if isinstance(msg, Key) and self.screenshot_key and msg.name == self.screenshot_key:
            self._screenshot()
            return True
        if isinstance(msg, Key) and self.theme_key and msg.name == self.theme_key and self._dialog is None:
            self._effect(pick_theme(tag="__theme__"))
            return True
        if self.select and self._dialog is None and self._select(msg):
            return True
        msg = self._target(msg)
        if isinstance(msg, Click) and isinstance(msg.target, Press):
            msg = Key(msg.target.key)  # a shortcut shown on screen was clicked
        if self._dialog is not None and isinstance(msg, (Key, Click, Release, Scroll, MouseMove, Paste)):
            self._dialog, out = self._dialog.handle(msg)
            for o in out:
                self._spawn(o) if isinstance(o, Effect) else self._queue.put_nowait(o)
            return True
        if isinstance(msg, SetTheme):
            self.theme = set_theme(msg.theme)
        try:
            result = self.update(self.model, msg)
        except Quit:
            return False
        if isinstance(result, tuple) and len(result) == 2 and _is_cmd(result[1]):
            self.model, cmd = result
            self._spawn(cmd)
        else:
            self.model = result
        return True

    def _select(self, msg: Any) -> bool:
        """Feed the mouse selection; True when it consumed `msg`. Copies the text when a drag ends."""
        self._selection, consumed, text = select_step(self._selection, msg, self._last)
        if text is not None:
            self.selected_text = text
            if text:
                self._effect(Copy(text))
                lines = text.count("\n") + 1
                count = f"{len(text)} characters" + (f" in {lines} lines" if lines > 1 else "")
                self.notify(count, "success", "Copied")
        return consumed

    # ------------------------------------------------------------ development extras

    def _screenshot(self) -> None:
        if self._last is None:
            return
        path = f"tela-{time.strftime('%Y%m%d-%H%M%S')}.svg"
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(to_svg(self._last))
        except OSError as e:
            self.notify(f"could not save: {e}", "error", "Screenshot")
            return
        self.notify(path, "success", "Screenshot saved")

    def _toggle_recording(self) -> None:
        if self._recorder is not None:
            path = self._recorder.path
            self._stop_recording()
            self.notify(str(path), "success", "Recording saved")
            return
        self._start_recording(f"tela-{time.strftime('%Y%m%d-%H%M%S')}.cast")

    def _start_recording(self, path: str | Path) -> None:
        try:
            self._recorder = Recorder(path, self._size)
        except OSError as e:
            self.notify(f"could not record: {e}", "error", "Recording")
            return
        if self._last is not None:
            self._recorder.write("\x1b[2J\x1b[H" + diff(None, self._last))  # start from the full frame

    def _stop_recording(self) -> None:
        if self._recorder is not None:
            self._recorder.close()
            self._recorder = None

    def _reload(self, path: str) -> None:
        """Run the file again and swap view/update for the new versions (the model stays)."""
        old = getattr(self.view, "__globals__", {})
        names = {id(v): k for k, v in old.items()}
        try:
            fresh = runpy.run_path(path, run_name="__tela_reload__")
        except Exception as e:
            self.notify(f"{type(e).__name__}: {e}", "error", "Reload failed")
            return
        for attr in ("view", "update"):
            name = names.get(id(getattr(self, attr)))
            if name and name in fresh:
                setattr(self, attr, fresh[name])
        self.notify(os.path.basename(path), "success", "Reloaded")

    async def _watch(self) -> None:
        try:
            path = inspect.getfile(self.view)
        except TypeError:
            return
        last = os.path.getmtime(path)
        while True:
            await asyncio.sleep(RELOAD_POLL)
            try:
                now = os.path.getmtime(path)
            except OSError:
                continue
            if now != last:
                last = now
                self._reload(path)
                self._queue.put_nowait(_ToastGone(-1))  # forces a redraw

    # ------------------------------------------------------------ drawing and loop

    def frame(self, size: tuple[int, int]) -> Buffer:
        """Draw the current model (with dialog and toasts) into a buffer, without a terminal."""
        base = cell_style("$fg", "$bg", 0) if self.background else None
        node = self.view(self.model)
        if self._dialog is not None or self._toasts:
            node = layers(  # the dialog goes above the toasts
                node,
                Overlay(Toasts(self._toasts), align="right", valign="bottom", margin=2) if self._toasts else None,
                self._dialog.view() if self._dialog is not None else None,
            )
        buf = render(node, *size, base=base)
        if self._selection.range is not None:
            highlight(buf, self._selection.range)
        return buf

    def _screen_state(self) -> tuple:
        """Everything `frame` reads: while it stays equal, the next frame would be identical."""
        return (self.model, self._dialog, self._toasts, self._selection, self.view, current_theme(), default_border(),
                color_mode())

    def _release_waiting(self) -> None:
        for done in self._waiting:  # the pilot was waiting for this frame
            if not done.done():
                done.set_result(None)
        self._waiting.clear()

    def _draw(self, term, prev: Buffer | None, size: tuple[int, int]) -> Buffer:
        buf = self.frame(size)
        out = diff(prev, buf)
        if out:
            # 2026 = synchronized output: the terminal shows the whole frame at once
            term.write("\x1b[?2026h" + out + "\x1b[?2026l")
            if self._recorder is not None:
                self._recorder.write(out)
        self._last = buf
        self._schedule_refresh(buf.refresh)
        self._release_waiting()
        return buf

    def _schedule_refresh(self, seconds: float | None) -> None:
        """A frame with a clock asks to be redrawn when the time on it changes."""
        if self._refresh is not None:
            self._refresh.cancel()
            self._refresh = None
        if seconds:
            delay = seconds - time.time() % seconds  # land on the next second (or minute)
            self._refresh = asyncio.get_running_loop().call_later(delay, self._queue.put_nowait, _Stale())

    async def _autopilot(self, script: Callable[[Pilot], Any]) -> None:
        pilot = Pilot(self)
        await pilot.pause()
        await script(pilot)
        await pilot.quit()

    async def _next_batch(self) -> list[Any]:
        """Wait for a message, then batch what arrived together (repeated keys, ticks) into a single frame."""
        msgs = [await self._queue.get()]
        deadline = time.monotonic() + self.frame_time / 4
        while not self._queue.empty() and time.monotonic() < deadline:
            msgs.append(self._queue.get_nowait())
        return msgs

    async def _main(self, autopilot: Callable[[Pilot], Any] | None = None,
                    terminal: HeadlessTerminal | None = None) -> None:
        loop = asyncio.get_running_loop()
        parser = KeyParser()
        with terminal or open_terminal(self.alt_screen, self.mouse, self.hover) as term:
            self._term = term
            term.attach(
                loop,
                lambda data: self._queue_all(parser.feed(data)),
                lambda w, h: self._queue.put_nowait(Resize(w, h)),
            )
            try:
                size = self._size = term.size()
                if self.record:
                    self._start_recording(self.record)
                if autopilot is not None:
                    self._track(asyncio.ensure_future(self._autopilot(autopilot)))
                self._spawn(self.init)
                self._sync_subscriptions()
                if self.hot_reload:
                    self._track(asyncio.ensure_future(self._watch()))
                prev = self._draw(term, None, size)
                while True:
                    msgs = await self._next_batch()
                    before = self._screen_state()
                    for m in msgs:
                        if isinstance(m, Resize):
                            size = self._size = (m.width, m.height)
                            term.write("\x1b[2J")
                            if self._recorder is not None:
                                self._recorder.write("\x1b[2J")
                            prev = None
                        if isinstance(m, SetTheme):
                            prev = None
                        if not self._apply(m):
                            return
                    self._sync_subscriptions()
                    stale = any(isinstance(m, _Stale) for m in msgs)
                    if prev is not None and not stale and self._screen_state() == before:
                        self._release_waiting()  # nothing on screen would change: skip building the frame
                        continue
                    prev = self._draw(term, prev, size)
            finally:
                term.detach()
                self._stop_recording()
                for t in [*self._tasks, *self._subs.values()]:
                    t.cancel()
