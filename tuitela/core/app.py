"""Elm-style application loop: model -> update(model, msg) -> view(model).

`update` returns the new model, or `(model, cmd)`. A cmd is:
  - an async function: runs on the event loop; its return value becomes a message
  - a plain function: runs in a thread (does not block the screen); its return value becomes a message
  - an async generator: each `yield` becomes a message (streaming)
  - a list of cmds
  - an effect from `tuitela.effects`: send, toast, confirm, prompt, palette, pick_theme, focus, push, pop
A cmd that returns None produces no message.

Widgets receive their state (`Input(m.draft)`) and callbacks (`on_submit=save`); the App keeps the focus and
routes keys and clicks to them (see `routing.py`). `App(model, view, keys={"+": inc})` runs a small app with no
update; `App(model, update, view)` the usual one.

`@update.every(seconds, when=...)` timers start and stop on their own as the model changes.
"""

from __future__ import annotations

import asyncio
import base64
import inspect
import re
import sys
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..layout.overlay import Layers, Overlay, layers
from ..render.buffer import Buffer, diff, scroll_diff
from ..render.meter import Meter, profiling
from ..render.node import Node, render
from ..render.record import Recorder
from ..render.style import BOLD, CellStyle, cell_style, color_mode, default_border, set_border
from ..render.theme import SetTheme, Theme, current_theme, set_theme
from ..widgets.feedback.toast import Toast, Toasts
from .dev import Dev
from .effects import (
    Blur,
    Call,
    Copy,
    Effect,
    FocusOn,
    OpenDialog,
    Pop,
    Push,
    RunProgram,
    Send,
    ShowToast,
    pick_theme,
)
from .keys import Click, Copies, Key, KeyParser, MouseMove, Paste, Press, Release, Scroll
from .pilot import Pilot, Stop, Sync
from .routing import Behind, Quit, Router, Unwired
from .selection import CLICK_SERIES_SECONDS, SERIES_LENGTH, MouseSelection, highlight, select_step
from .terminal import HeadlessTerminal, open_terminal
from .update import Timer, Update
from .worker import CancelWork, Work, callback, failure, run_job, run_job_now


def quit(*_: Any) -> Any:
    """Shortcut action that ends the app: `update.key("q", help="quit")(quit)`."""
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
        if found == target and rect.contains(x, y):
            buf.recolor(rect, _lit)
            break
    label = f" {text} "[: buf.w]
    row = y + 1 if y + 1 < buf.h else y - 1
    if row >= 0:
        buf.put(max(0, min(x, buf.w - len(label))), row, label, cell_style("$fg", "$surface", 0))


@lru_cache(maxsize=256)
def _lit(cs: CellStyle) -> CellStyle:
    return cell_style("$primary", None, BOLD)[0], cs[1], cs[2] | BOLD, cs[3]


@dataclass(frozen=True, slots=True)
class _ToastGone:
    id: int


@dataclass(frozen=True, slots=True)
class _Popped:
    """The current screen asked to close (`pop(value)`): handled after the message that asked."""

    value: Any


# messages whose changes are drawn at once even in a flood: input, a resize, a clock, a pilot waiting for the frame
_URGENT = (Key, Click, Release, Scroll, MouseMove, Paste, Resize, _Stale, Sync)
CLOCK_SLACK = 0.005  # seconds: a timer can fire a little early; the clock must show the new second
_ROUTED = (Key, Paste, Click, Release, Scroll, MouseMove)  # messages the widgets get
CURSOR_SHAPES = {"block": 1, "underline": 3, "bar": 5}  # DECSCUSR, blinking: the terminal blinks it
CURSOR_BLINK = 0.5  # seconds a drawn cursor stays on, then off (headless); a key shows it again
BLINK_SLACK = 0.01  # the blink timer fires this late, so the frame lands past the change
SHOW_CURSOR, HIDE_CURSOR, RESET_CURSOR_SHAPE = "\x1b[?25h", "\x1b[?25l", "\x1b[0 q"
KITTY_CLEAR = "\x1b_Ga=d,q=2\x1b\\"  # deletes every kitty image placement
SUSPEND_KEY = "ctrl+z"
FLOOD_FPS = 30  # frames a second at most while messages keep arriving that are not input
FLOOD_MESSAGES = 8  # messages handled while a frame is owed that make a flood (a 60 fps animation sends 1)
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


def _summed_wheel(msgs: list[Any]) -> list[Any]:
    """Wheel events in a row over the same cell become one with the deltas summed: a burst of the wheel (a fast
    flick, a touchpad) scrolls in one step and is drawn once, instead of building a frame per event."""
    out: list[Any] = []
    for m in msgs:
        last = out[-1] if out else None
        if isinstance(m, Scroll) and isinstance(last, Scroll) and (m.x, m.y) == (last.x, last.y):
            out[-1] = replace(last, delta=last.delta + m.delta)
            if not out[-1].delta:  # up and down cancelled out
                out.pop()
        else:
            out.append(m)
    return out


def _height_of(node: Node, w: int) -> int:
    """Rows `node` needs at width `w`; an Overlay (dialog, toasts) needs its child plus margins and shadow."""
    if isinstance(node, Overlay):
        top, right, bottom, left = node.margin
        return node.child.measure(max(1, w - left - right))[1] + top + bottom + int(node.shadow)
    if isinstance(node, (Unwired, Behind)):
        return _height_of(node.child, w)
    if isinstance(node, Layers):
        return max((_height_of(c, w) for c in node.children if c is not None), default=0)
    return node.measure(w)[1]


class App(Router, Dev):
    """`App(model, update, view)`, or `App(model, view, keys={"+": inc})` for a small app with no update.

    Defaults that can be turned off: `theme_key="ctrl+t"` opens the theme picker, `quit_key="q"` quits when no
    widget takes the key, `confirm_quit=True` asks before quitting (q and ctrl+c).
    """

    Quit = Quit

    def __init__(
        self,
        model: Any,
        update: Callable[..., Any],
        view: Callable[[Any], Node] | None = None,
        *,
        keys: dict[str, Callable] | None = None,
        init: Cmd = None,
        theme: str | Theme = "tokyo-night",
        border: str | None = None,
        mouse: bool | None = None,
        hover: bool = False,
        select: bool = False,
        background: bool = True,
        quit_on_ctrl_c: bool = True,
        hot_reload: bool = False,
        screenshot_key: str | None = None,
        theme_key: str | None = "ctrl+t",
        quit_key: str | None = "q",
        confirm_quit: bool = False,
        record: str | Path | None = None,
        record_key: str | None = None,
        alt_screen: bool = True,
        fps: int = 60,
        inline: bool | int = False,
        suspend: bool = True,
        focus_events: bool = False,
        kitty_keys: bool = True,
        meter: bool = False,
    ) -> None:
        if view is not None and keys is not None:
            raise ValueError("App: keys= is for App(model, view, keys=...); with an update, use update.key(...)")
        self.model = model
        # App(model, view, keys=...): the second argument is the view
        self.update: Callable[[Any, Any], Any] = update if view is not None else Update.from_keys(keys or {})
        self.view: Callable[[Any], Node] = view if view is not None else update
        self.quit_key = quit_key
        self.confirm_quit = confirm_quit
        self._init_router()
        self.init = init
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
        self._subs: dict[Timer, asyncio.Task] = {}  # the running `@update.every` timers
        self._last: Buffer | None = None
        self._drawn: Any = None  # the model the last frame was drawn from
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
        self._real_cursor = False  # a real terminal shows its own (blinking) cursor: fields draw none
        self._typed = 0.0  # clock of the last key, paste or click: a drawn cursor blinks from it
        self._blink: asyncio.TimerHandle | None = None  # next half-blink of a drawn cursor
        self._overlays: tuple = ()  # raw payloads written after the last frame (kitty images)
        self._rows = 0  # inline: rows the area takes on screen
        self._row = 0  # inline: row of the area the terminal cursor is on
        # TUITELA_PROFILE=1 (a summary on exit) or meter=True (a `FrameMeter` on screen): per-frame times
        self._meter: Meter | None = Meter() if meter or profiling() else None
        self._handled = 0  # messages handled since the last frame drawn (for the meter)

    def run(self, *, autopilot: Callable[[Pilot], Any] | None = None, headless: bool = False,
            size: tuple[int, int] = (100, 30)) -> Any:
        """Run until Quit or ctrl+c and return the final model.

        `autopilot` is an async function that receives a `Pilot` and drives the app (press, click,
        wait_for...); the app quits when it returns. `headless=True` runs without a terminal, with a
        screen of `size`: for tests and automated workflows.
        """
        if headless and autopilot is None:
            raise ValueError("run: headless=True needs an autopilot script, or the app would never end")
        try:
            asyncio.run(self._main(autopilot, HeadlessTerminal(size) if headless else None))
        finally:
            if self._meter is not None and profiling():
                sys.stderr.write(self._meter.report())
        return self.base_model()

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
            case FocusOn(path=path):
                self._focus_on(path)
            case Blur():
                self._focus_on(None)
            case Push():
                self._push(eff.model, eff.view, eff.update, eff.on_close)
            case Pop(value=value):
                self._queue.put_nowait(_Popped(value))
            case Work():
                self._start_work(eff)
            case CancelWork(name=name):
                if name in self._workers:
                    self._workers[name][0].cancel()
            case RunProgram():
                self._run_program(eff)
            case Copy(text=text):
                self.copied = text
                if self._term is not None:
                    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
                    self._term.write(f"\x1b]52;c;{payload}\x07")

    def _run_program(self, eff: RunProgram) -> None:
        """Hand the terminal to a program until it ends, then draw the whole frame again and report its code
        (None when nothing ran: the Tester or a headless run)."""
        code = None
        term = None if self._sync else self._term
        if term is not None:
            self._leave_screen(term)
            code = term.run_program(eff.argv)
            if code is not None:  # the screen was given away: draw it whole
                self._queue.put_nowait(Resize(*term.size()))
        self._queue_all(callback(eff.on_done, code))

    def _start_work(self, job: Work) -> None:
        if self._sync:
            if self._run_cmds:
                self._queue_all(run_job_now(job))
            return
        self._start_job(job)

    def _start_job(self, job: Work) -> None:
        loop = asyncio.get_running_loop()
        stop = threading.Event()
        old = self._workers.get(job.name) if job.exclusive else None

        def progress(value: Any) -> None:
            loop.call_soon_threadsafe(self._queue_all, callback(job.on_progress, value))

        async def runner() -> None:
            try:
                result = await run_job(job, stop, progress)
            except asyncio.CancelledError:
                stop.set()  # a generator running in a thread stops at its next yield
                if self._workers.get(job.name, (None,))[0] is task:  # replaced jobs end quietly
                    self._queue_all(callback(job.on_cancel))
                raise
            except Exception as e:
                self._queue_all(callback(job.on_error, failure(e)))
            else:
                self._queue_all(callback(job.on_done, result))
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

    def _sync_timers(self) -> None:
        """Start the `@update.every` timers that became active and stop the ones that did not stay so."""
        if self._sync:
            return
        timers = getattr(self.update, "timers", None)
        wanted = set(timers(self.model)) if callable(timers) else set()
        if not wanted and not self._subs:
            return
        for timer in set(self._subs) - wanted:
            self._subs.pop(timer).cancel()
        for timer in wanted - set(self._subs):

            async def loop(timer: Timer = timer) -> None:
                while True:
                    await asyncio.sleep(timer.seconds)
                    self._queue.put_nowait(Call(timer.fn))

            self._subs[timer] = asyncio.ensure_future(loop())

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
        if isinstance(msg, (Key, Paste, Click)):
            self._typed = time.monotonic()  # the cursor shows again at once
        if isinstance(msg, _Stale):
            return True
        if isinstance(msg, Sync):
            self._waiting.append(msg.done)
            return True
        if isinstance(msg, Call):
            return self._run_callback(msg.fn, msg.value)
        if isinstance(msg, _Popped):
            return self._pop(msg.value)
        if isinstance(msg, Key) and self.record_key and msg.name == self.record_key:
            self._toggle_recording()
            return True
        if isinstance(msg, Key) and msg.name == "ctrl+c" and self.quit_on_ctrl_c and self._dialog is None:
            return self._ask_quit()
        if isinstance(msg, _ToastGone):
            self._toasts = tuple(t for t in self._toasts if t.id != msg.id)
            return True
        if isinstance(msg, Key) and self.screenshot_key and msg.name == self.screenshot_key:
            self._screenshot()
            return True
        if isinstance(msg, Key) and self.theme_key and msg.name == self.theme_key and self._dialog is None:
            self._effect(pick_theme())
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
            if self._dialog is None and self.theme_key and msg.name == self.theme_key:
                self._effect(pick_theme())
                return True
            if self._dialog is None:
                return self._press(msg)
        if isinstance(msg, Click) and isinstance(msg.target, Copies):
            self._effect(Copy(msg.target.text))
            self.notify(msg.target.label, "success")
            return True
        if self._dialog is not None and isinstance(msg, (Key, Click, Release, Scroll, MouseMove, Paste)):
            self._dialog, out = self._dialog.handle(msg)
            for o in out:  # callback calls (and the theme a picker previews)
                self._spawn(o) if isinstance(o, Effect) else self._queue.put_nowait(o)
            return True
        if isinstance(msg, SetTheme):
            self.theme = set_theme(msg.theme)
        if self._last is not None and self.model is not self._drawn and isinstance(msg, _ROUTED):
            # messages read together (a burst of keys): widgets drawn with the old model hold old values
            self._last = self.frame((self._last.w, self._last.h))
        routed = self._route(msg)
        if routed is not None:
            return routed
        return self._run(self._update, self.model, msg)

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

    def _wake(self) -> None:
        """Draw again soon (after a hot reload)."""
        self._queue.put_nowait(_Stale())

    # ------------------------------------------------------------ drawing and loop

    def frame(self, size: tuple[int, int]) -> Buffer:
        """Draw the current model (with screens below, dialog and toasts) into a buffer, without a terminal."""
        now = time.monotonic()
        self._drawn = self.model
        buf = self._frame(size, now)
        calls = buf.ctx.calls
        if self._settle_focus(buf):  # first frame, or the focused widget went away: draw with the new focus
            buf = self._frame(size, now)
            calls += buf.ctx.calls
        for fn, value in calls:  # reported while drawing (a timer ran out): run as messages, after the frame
            self._queue.put_nowait(Call(fn, value))
        return buf

    def _frame(self, size: tuple[int, int], now: float) -> Buffer:
        base = cell_style("$fg", "$bg", 0) if self.background else None
        meter = self._meter
        if meter is not None:
            meter.start()
        node = self.view(self.model)
        if self._screens:
            node = layers(*self._behind(), node)
        if self._dialog is not None or self._toasts:
            node = layers(  # the dialog goes above the toasts
                node,
                Overlay(Toasts(self._toasts), align="right", valign="bottom", margin=2) if self._toasts else None,
                Unwired(self._dialog.view()) if self._dialog is not None else None,
            )
        if self.inline:
            rows = _height_of(node, size[0]) if self.inline is True else self.inline
            size = (size[0], max(1, min(rows, size[1])))
        if meter is not None:
            meter.lap("view")
        ctx = self._context(now)
        ctx.real_cursor = self._real_cursor
        ctx.meter = self._meter
        ctx.cursor_on = self._sync or int((now - self._typed) / CURSOR_BLINK) % 2 == 0  # the Tester: always on
        buf = render(node, *size, base=base, ctx=ctx)
        if self._tip is not None:
            _draw_tip(buf, *self._tip)
        if self._selection.range is not None:
            highlight(buf, self._selection.range)
        if meter is not None:
            meter.lap("render")
        return buf

    def _screen_state(self) -> tuple:
        """Everything `frame` reads: while it stays equal, the next frame would be identical."""
        return (self.model, self._dialog, self._toasts, self._selection, self._tip, self.view, current_theme(),
                default_border(), color_mode(), self._focus, self._views, len(self._screens), self._pointer)

    def _release_waiting(self) -> None:
        for done in self._waiting:  # the pilot was waiting for this frame
            if not done.done():
                done.set_result(None)
        self._waiting.clear()

    def _draw(self, term, prev: Buffer | None, size: tuple[int, int]) -> Buffer:
        buf = self.frame(size)
        full = prev is None or (prev.w, prev.h) != (buf.w, buf.h)
        # inline, the frame's rows are relative to the prompt: a scroll region would land elsewhere
        out = diff(prev, buf) if self.inline else scroll_diff(prev, buf)
        out += self._after_frame(buf, full, bool(out))
        if out and self._recorder is not None:  # with the cursor: a real terminal draws no cursor cell
            self._recorder.write(out)
        if self.inline:
            out = self._inline(out, buf.h, full)
        meter = self._meter
        if meter is not None:
            meter.lap("diff")
        if out:
            # 2026 = synchronized output: the terminal shows the whole frame at once
            term.write("\x1b[?2026h" + out + "\x1b[?2026l")
        if meter is not None:
            meter.lap("write")
            meter.frame(self._handled, len(out.encode()) if out else 0)
        self._handled = 0
        self._last = buf
        self._schedule_refresh(buf.refresh)
        self._schedule_blink(buf.cursor is not None)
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
            delay = seconds - time.time() % seconds + CLOCK_SLACK  # just after the next second (or minute)
            self._refresh = asyncio.get_running_loop().call_later(delay, self._queue.put_nowait, _Stale())

    def _schedule_blink(self, cursor: bool) -> None:
        """A drawn cursor (no real terminal) is drawn again when it turns on or off."""
        if self._blink is not None:
            self._blink.cancel()
            self._blink = None
        if cursor and not self._real_cursor:
            delay = CURSOR_BLINK - (time.monotonic() - self._typed) % CURSOR_BLINK + BLINK_SLACK
            self._blink = asyncio.get_running_loop().call_later(delay, self._queue.put_nowait, _Stale())

    async def _autopilot(self, script: Callable[[Pilot], Any]) -> None:
        pilot = Pilot(self)
        await pilot.pause()
        await script(pilot)
        await pilot.quit()

    async def _next_batch(self, timeout: float | None = None) -> list[Any]:
        """Wait for a message, then batch what arrived together (repeated keys, ticks) into a single frame.
        Empty when `timeout` seconds pass with no message."""
        if timeout is None:
            msgs = [await self._queue.get()]
        else:
            try:
                msgs = [await asyncio.wait_for(self._queue.get(), timeout)]
            except asyncio.TimeoutError:
                return []
        deadline = time.monotonic() + self.frame_time / 4
        while not self._queue.empty() and time.monotonic() < deadline:
            msgs.append(self._queue.get_nowait())
        return msgs

    def _handle_batch(self, term, msgs: list[Any]) -> tuple[bool, bool]:
        """Apply the messages. Return (the whole frame must be drawn again, the app keeps running)."""
        full = False
        self._handled += len(msgs)
        for m in _summed_wheel(msgs):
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

    async def _loop(self, term, prev: Buffer) -> None:
        """Apply messages and draw. Under a flood of messages (a worker or a process writing thousands a
        second) frames are drawn at most FLOOD_FPS times a second; input and clocks are drawn at once."""
        drawn_at = time.monotonic()
        owed = full = False  # a change not drawn yet; the next frame must be drawn whole
        pending = 0  # messages handled since a change was owed
        while True:
            # a frame held back by a flood is drawn when its time comes, even if nothing else arrives
            msgs = await self._next_batch(max(0.0, drawn_at + 1 / FLOOD_FPS - time.monotonic()) if owed else None)
            before = self._screen_state()
            redraw, running = self._handle_batch(term, msgs)
            full = full or redraw
            if not running:
                if self.inline:  # the frame left in the scrollback shows the final model
                    self._draw(term, None if full else prev, self._size)
                return
            self._sync_timers()
            stale = any(isinstance(m, _Stale) for m in msgs)
            owed = owed or full or stale or self._screen_state() != before
            if not owed:
                self._release_waiting()  # nothing on screen would change: skip building the frame
                continue
            pending += len(msgs)
            flood = pending >= FLOOD_MESSAGES or not self._queue.empty()
            urgent = full or any(isinstance(m, _URGENT) for m in msgs)
            if not urgent and flood and time.monotonic() - drawn_at < 1 / FLOOD_FPS:
                continue  # draw what keeps arriving together, at most FLOOD_FPS times a second
            prev = self._draw(term, None if full else prev, self._size)
            drawn_at, owed, full, pending = time.monotonic(), False, False, 0

    async def _main(self, autopilot: Callable[[Pilot], Any] | None = None,
                    terminal: HeadlessTerminal | None = None) -> None:
        loop = asyncio.get_running_loop()
        parser = KeyParser()
        features = {"inline": bool(self.inline), "focus": self.focus_events, "kitty_keys": self.kitty_keys}
        with terminal or open_terminal(self.alt_screen, self.mouse, self.hover, **features) as term:
            self._term = term
            self._real_cursor = terminal is None  # a real terminal blinks its own cursor
            self._typed = time.monotonic()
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
                self._sync_timers()
                if self.hot_reload:
                    self._track(asyncio.ensure_future(self._watch()))
                await self._loop(term, self._draw(term, None, size))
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
