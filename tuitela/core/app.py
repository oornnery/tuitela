"""Elm-style application loop: model -> update(model, msg) -> view(model).

`update` returns the new model, or `(model, cmd)`. A cmd is:
  - an async function: runs on the event loop; its return value becomes a message
  - a plain function: runs in a thread (does not block the screen); its return value becomes a message
  - an async generator: each `yield` becomes a message (streaming)
  - a list of cmds
  - an effect from `tuitela.effects`: send, toast, confirm, prompt, palette, pick_theme
A cmd that returns None produces no message.

`subscriptions(model)` returns the active subscriptions (e.g. `[every(0.1, Tick())]`); the App starts and
stops the timers as the list changes.
"""

from __future__ import annotations

import asyncio
import base64
import inspect
import os
import re
import runpy
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..layout.overlay import Layers, Overlay, layers
from ..render.buffer import Buffer, diff
from ..render.export import to_svg
from ..render.node import Node, render
from ..render.record import Recorder
from ..render.style import BOLD, CellStyle, cell_style, color_mode, default_border, set_border
from ..render.theme import SetTheme, Theme, current_theme, set_theme
from ..widgets.lists import Toast, Toasts
from .effects import Copy, Effect, Every, OpenDialog, Send, ShowToast, pick_theme
from .keys import Click, Copies, Key, KeyParser, MouseMove, Paste, Press, Release, Scroll
from .pilot import Pilot, Stop, Sync
from .selection import CLICK_SERIES_SECONDS, SERIES_LENGTH, MouseSelection, highlight, select_step
from .terminal import HeadlessTerminal, open_terminal
from .worker import CancelWork, Work, WorkCancelled, WorkDone, WorkFailed, run_job, run_job_now


class Quit(Exception):
    """Raise inside `update` (or use `quit` as a shortcut action) to end the app.

    `raise Quit(model)` ends it with that model as the final one (e.g. the choice the user just made).
    """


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


def _draw_tip(buf: Buffer, text: str, x: int, y: int) -> None:
    """The button under the pointer lights up (bold, `$primary`), and a one-line tooltip shows under the pointer
    (above it on the last row), kept inside the screen. The same look as hovered icons drawn by apps."""
    target = buf.target_at(x, y)
    for found, rect in buf.regions:
        if found == target and rect.x <= x < rect.x + rect.w and rect.y <= y < rect.y + rect.h:
            buf.recolor(rect, _lit)
            break
    label = f" {text} "[: buf.w]
    row = y + 1 if y + 1 < buf.h else y - 1
    if row >= 0:
        buf.put(max(0, min(x, buf.w - len(label))), row, label, cell_style("$fg", "$surface", 0))


@lru_cache(maxsize=256)
def _lit(cs: CellStyle) -> CellStyle:
    return cell_style("$primary", None, BOLD)[0], cs[1], cs[2] | BOLD, cs[3]


def _is_cmd(x: Any) -> bool:
    return x is None or callable(x) or isinstance(x, (list, Effect))


@dataclass(frozen=True, slots=True)
class _ToastGone:
    id: int


Subscriptions = Callable[[Any], Iterable[Every]]
RELOAD_POLL = 0.5
CURSOR_SHAPES = {"block": 2, "underline": 4, "bar": 6}  # DECSCUSR, steady
SHOW_CURSOR, HIDE_CURSOR, RESET_CURSOR_SHAPE = "\x1b[?25h", "\x1b[?25l", "\x1b[0 q"
KITTY_CLEAR = "\x1b_Ga=d,q=2\x1b\\"  # deletes every kitty image placement
SUSPEND_KEY = "ctrl+z"
_CUP = re.compile(r"\x1b\[(\d+);(\d+)H")


def _down(n: int) -> str:
    return f"\x1b[{n}B" if n > 0 else ""


def _up(n: int) -> str:
    return f"\x1b[{n}A" if n > 0 else ""


def _cursor_seq(cursor: tuple) -> str:
    """Move the terminal cursor to `cursor` ((x, y) or (x, y, shape)) and show it."""
    x, y, *shape = cursor
    if not shape:
        return f"\x1b[{y + 1};{x + 1}H{SHOW_CURSOR}"
    if shape[0] not in CURSOR_SHAPES:
        raise ValueError(f"cursor shape must be one of {', '.join(CURSOR_SHAPES)} (got {shape[0]!r})")
    return f"\x1b[{y + 1};{x + 1}H\x1b[{CURSOR_SHAPES[shape[0]]} q{SHOW_CURSOR}"


def _height_of(node: Node, w: int) -> int:
    """Rows `node` needs at width `w`; an Overlay (dialog, toasts) needs its child plus margins and shadow."""
    if isinstance(node, Overlay):
        top, right, bottom, left = node.margin
        return node.child.measure(max(1, w - left - right))[1] + top + bottom + int(node.shadow)
    if isinstance(node, Layers):
        return max((_height_of(c, w) for c in node.children if c is not None), default=0)
    return node.measure(w)[1]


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
        mouse: bool | None = None,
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
        inline: bool | int = False,
        suspend: bool = True,
        focus_events: bool = False,
        kitty_keys: bool = True,
    ) -> None:
        self.model = model
        self.update = update
        self.view = view
        self.init = init
        self.subscriptions = subscriptions
        self.theme = set_theme(theme)
        if border is not None:
            set_border(border)  # default for Panel, Modal, dialogs and Box(border=True)
        if not isinstance(inline, int) or (type(inline) is int and inline < 1):
            raise ValueError(f"inline: use True (as tall as the view) or a number of rows >= 1 (got {inline!r})")
        if inline and mouse:
            raise ValueError("inline mode does not support the mouse: it would take over the terminal's scrolling")
        # True: drawn below the prompt, in the scrollback, as tall as the view (or `inline` rows); no mouse
        self.inline = inline
        self.mouse = not inline if mouse is None else mouse
        self.hover = hover
        self.suspend = suspend  # ctrl+z stops the app and gives the shell back (POSIX); fg resumes it
        self.focus_events = focus_events  # FocusIn / FocusOut reach update when the window gains or loses focus
        self.kitty_keys = kitty_keys  # kitty keyboard protocol where supported: ctrl+i != tab, shift+enter...
        # True: a left drag inside a `selectable` node selects its text and copies it on release
        self.select = select
        self._selection = MouseSelection()
        self._click: tuple[float, int, int, int] = (0.0, -1, -1, 0)  # last left press: (time, x, y, place in series)
        self._tip: tuple[str, int, int] | None = None  # tooltip of the target under the mouse: (text, x, y)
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
        self._cursor: tuple | None = None  # terminal cursor shown after the last frame (None: hidden)
        self._shaped = False  # a cursor shape was set: reset it on exit
        self._overlays: tuple = ()  # raw payloads written after the last frame (kitty images)
        self._rows = 0  # inline: rows the area takes on screen
        self._row = 0  # inline: row of the area the terminal cursor is on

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
        if isinstance(msg, MouseMove):  # a target that carries a `tip` gets its tooltip with no code in the app
            tip = getattr(msg.target, "tip", None)
            self._tip = (tip, msg.x, msg.y) if isinstance(tip, str) and tip else None
        elif isinstance(msg, (Click, Key)):
            self._tip = None
        if isinstance(msg, Click) and isinstance(msg.target, Press):
            msg = Key(msg.target.key)  # a shortcut shown on screen was clicked
        if isinstance(msg, Click) and isinstance(msg.target, Copies):
            self._effect(Copy(msg.target.text))
            self.notify(msg.target.label, "success")
            return True
        if self._dialog is not None and isinstance(msg, (Key, Click, Release, Scroll, MouseMove, Paste)):
            self._dialog, out = self._dialog.handle(msg)
            for o in out:
                self._spawn(o) if isinstance(o, Effect) else self._queue.put_nowait(o)
            return True
        if isinstance(msg, SetTheme):
            self.theme = set_theme(msg.theme)
        try:
            result = self.update(self.model, msg)
        except Quit as q:
            if q.args:
                self.model = q.args[0]
            return False
        if isinstance(result, tuple) and len(result) == 2 and _is_cmd(result[1]):
            self.model, cmd = result
            self._spawn(cmd)
        else:
            self.model = result
        return True

    def _select(self, msg: Any) -> bool:
        """Feed the mouse selection; True when it consumed `msg`. Copies the text when a drag ends."""
        clicks = self._count_click(msg) if isinstance(msg, Click) and msg.button == "left" else 1
        self._selection, consumed, text = select_step(self._selection, msg, self._last, clicks)
        if text is not None:
            self.selected_text = text
            if text:
                self._effect(Copy(text))
                lines = text.count("\n") + 1
                count = f"{len(text)} characters" + (f" in {lines} lines" if lines > 1 else "")
                self.notify(count, "success", "Copied")
        return consumed

    def _count_click(self, msg: Click) -> int:
        """Place of this left press in a series of presses on the same cell (1, 2 or 3)."""
        now = time.monotonic()
        last, x, y, count = self._click
        series = (x, y) == (msg.x, msg.y) and now - last <= CLICK_SERIES_SECONDS
        count = count % SERIES_LENGTH + 1 if series else 1
        self._click = (now, msg.x, msg.y, count)
        return count

    # ------------------------------------------------------------ development extras

    def _screenshot(self) -> None:
        if self._last is None:
            return
        path = f"tuitela-{time.strftime('%Y%m%d-%H%M%S')}.svg"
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
        self._start_recording(f"tuitela-{time.strftime('%Y%m%d-%H%M%S')}.cast")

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
        if self.inline:
            rows = _height_of(node, size[0]) if self.inline is True else self.inline
            size = (size[0], max(1, min(rows, size[1])))
        buf = render(node, *size, base=base)
        if self._tip is not None:
            _draw_tip(buf, *self._tip)
        if self._selection.range is not None:
            highlight(buf, self._selection.range)
        return buf

    def _screen_state(self) -> tuple:
        """Everything `frame` reads: while it stays equal, the next frame would be identical."""
        return (self.model, self._dialog, self._toasts, self._selection, self._tip, self.view, current_theme(),
                default_border(), color_mode())

    def _release_waiting(self) -> None:
        for done in self._waiting:  # the pilot was waiting for this frame
            if not done.done():
                done.set_result(None)
        self._waiting.clear()

    def _draw(self, term, prev: Buffer | None, size: tuple[int, int]) -> Buffer:
        buf = self.frame(size)
        full = prev is None or (prev.w, prev.h) != (buf.w, buf.h)
        out = diff(prev, buf)
        if out and self._recorder is not None:
            self._recorder.write(out)
        out += self._after_frame(buf, full, bool(out))
        if self.inline:
            out = self._inline(out, buf.h, full)
        if out:
            # 2026 = synchronized output: the terminal shows the whole frame at once
            term.write("\x1b[?2026h" + out + "\x1b[?2026l")
        self._last = buf
        self._schedule_refresh(buf.refresh)
        self._release_waiting()
        return buf

    def _after_frame(self, buf: Buffer, full: bool, moved: bool) -> str:
        """Overlays (sent again only when they change or after a full redraw) and the terminal cursor."""
        out = []
        overlays = tuple(buf.overlays)
        if overlays != self._overlays or (full and overlays):
            if overlays or self._overlays:
                out.append(KITTY_CLEAR)  # shortcut: overlays are only kitty images today; clear them all
            out += [f"\x1b[{y + 1};{x + 1}H{payload}" for x, y, payload in overlays]
            self._overlays = overlays
        cursor = buf.cursor
        if cursor is not None and (cursor != self._cursor or moved or out):
            out.append(_cursor_seq(cursor))
            self._shaped = self._shaped or len(cursor) > 2
        elif cursor is None and self._cursor is not None:
            out.append(HIDE_CURSOR)
        self._cursor = cursor
        return "".join(out)

    def _inline(self, out: str, rows: int, full: bool) -> str:
        """Turn the absolute moves of `out` into moves relative to the inline area, which starts at the
        line the cursor was on. A full frame clears the old area and makes room for `rows` lines."""
        pre = ""
        if full:
            # back to the first row, clear it and everything below, then create the rows (scrolling if needed)
            pre = _up(self._row) + "\r\x1b[J" + "\n" * (rows - 1) + _up(rows - 1)
            self._row, self._rows = 0, rows

        def move(m: re.Match) -> str:
            row = int(m[1]) - 1
            step = _down(row - self._row) or _up(self._row - row)
            self._row = row
            return f"{step}\x1b[{m[2]}G"

        return pre + _CUP.sub(move, out)

    def _leave_screen(self, term) -> None:
        """Before the terminal is given back: reset the cursor shape and, inline, leave the last frame in the
        scrollback with the cursor on the line after it."""
        out = RESET_CURSOR_SHAPE if self._shaped else ""
        if self.inline and self._rows:
            out += _down(self._rows - 1 - self._row) + "\r\n"
        if out:
            term.write(out)
        self._shaped, self._cursor, self._overlays, self._rows, self._row = False, None, (), 0, 0

    def _suspended(self, term, msg: Any) -> bool:
        """ctrl+z: hand the terminal to the shell until the process is resumed. True when it happened."""
        if not (self.suspend and isinstance(msg, Key) and msg.name == SUSPEND_KEY):
            return False
        if not getattr(term, "can_suspend", False):
            return False
        self._leave_screen(term)
        term.suspend()
        self._size = term.size()
        return True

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

    def _handle_batch(self, term, msgs: list[Any]) -> tuple[bool, bool]:
        """Apply the messages. Return (the whole frame must be drawn again, the app keeps running)."""
        full = False
        for m in msgs:
            if isinstance(m, Resize):
                self._size = (m.width, m.height)
                if not self.inline:  # inline, the scrollback above stays; the frame redraws in place
                    term.write("\x1b[2J")
                    if self._recorder is not None:
                        self._recorder.write("\x1b[2J")
                full = True
            if isinstance(m, SetTheme):
                full = True
            if self._suspended(term, m):
                full = True
                continue
            if not self._apply(m):
                return full, False
        return full, True

    async def _main(self, autopilot: Callable[[Pilot], Any] | None = None,
                    terminal: HeadlessTerminal | None = None) -> None:
        loop = asyncio.get_running_loop()
        parser = KeyParser()
        features = {"inline": bool(self.inline), "focus": self.focus_events, "kitty_keys": self.kitty_keys}
        with terminal or open_terminal(self.alt_screen, self.mouse, self.hover, **features) as term:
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
                    full, running = self._handle_batch(term, msgs)
                    if not running:
                        if self.inline:  # the frame left in the scrollback shows the final model
                            self._draw(term, None if full else prev, self._size)
                        return
                    self._sync_subscriptions()
                    stale = any(isinstance(m, _Stale) for m in msgs)
                    if not full and not stale and self._screen_state() == before:
                        self._release_waiting()  # nothing on screen would change: skip building the frame
                        continue
                    prev = self._draw(term, None if full else prev, self._size)
            finally:
                term.detach()
                self._leave_screen(term)
                self._stop_recording()
                for t in [*self._tasks, *self._subs.values()]:
                    t.cancel()


def run_inline(model: Any, update: Callable[[Any, Any], Any], view: Callable[[Any], Node], *,
               height: bool | int = True, **options: Any) -> Any:
    """Run a small app right below the prompt, in the scrollback, and return the final model.

    For a prompt, a picker or a progress bar in the middle of a script; the last frame stays on screen.
    `height`: True takes as many rows as the view needs, a number fixes it. `options` go to `App`.

        choice = run_inline(Pick(), update, view).choice
    """
    options.setdefault("background", False)
    return App(model, update, view, inline=height, **options).run()
