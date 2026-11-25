"""Elm-style application loop: model -> update(model, msg) -> view(model).

`update` returns the new model, or `(model, cmd)`. A cmd is:
  - an async function: runs on the event loop; its return value becomes a message
  - a plain function: runs in a thread (does not block the screen); its return value becomes a message
  - an async generator: each `yield` becomes a message (streaming)
  - a list of cmds
  - an effect: send, toast, confirm, prompt, find, pick_theme, focus, push, pop
A cmd that returns None produces no message.

Widgets receive their state (`Input(m.draft)`) and callbacks (`on_submit=save`); the App keeps the focus and
routes keys and clicks to them (see `routing.py`). `App(model, update, view)`; `update` may be a dict of shortcuts,
`App(model, {"+": inc}, view)`, and an app whose widgets do everything needs none: `App(model, view)`.

`@update.every(seconds, when=...)` timers start and stop on their own as the model changes.
"""

from __future__ import annotations

import asyncio
import base64
import inspect
import re
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..layout.overlay import Layers
from ..layout.scope import anchored
from ..layout.stack import Align
from ..render.buffer import Buffer, diff, scroll_diff
from ..render.meter import Meter, profiling
from ..render.node import Child, Node, as_node, render
from ..render.record import Recorder
from ..render.style import BOLD, CellStyle, cell_style, color_mode, default_border, default_solid, set_border, themed
from ..render.theme import SetTheme, Theme, current_theme, set_theme
from ..widgets.dialogs.theme import pick_theme
from ..widgets.feedback.toast import Toasts
from .dev import Dev
from .effects import (
    Call,
    Copy,
    Effect,
    FocusOn,
    Pop,
    Push,
    Reply,
    RunProgram,
    Send,
    Toast,
)
from .keys import ESC_DELAY, Click, Copies, Key, KeyParser, MouseMove, Paste, Press, Release, Scroll
from .pilot import Pilot, Stop, Sync
from .routing import Behind, Quit, Router, quit
from .selection import CLICK_SERIES_SECONDS, SERIES_LENGTH, MouseSelection, highlight, select_step
from .terminal import HeadlessTerminal, open_terminal
from .update import Timer, Update
from .worker import CancelWork, Jobs, Work, callback, run_job_now, start_job


@dataclass(frozen=True, slots=True)
class Resize:
    """The terminal size: sent once before the first frame, and on each change."""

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


def _bound(msg: Any, screen: object) -> Any:
    """A callback a cmd answers with runs on the screen that started the cmd."""
    return replace(msg, screen=screen) if isinstance(msg, Call) and msg.screen is None else msg


def _timers(update: Callable, model: Any) -> list[Timer]:
    timers = getattr(update, "timers", None)
    return timers(model) if callable(timers) else []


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


@themed
@lru_cache(maxsize=256)
def _lit(cs: CellStyle) -> CellStyle:
    return cell_style("$primary", None, BOLD)[0], cs[1], cs[2] | BOLD, cs[3]


@dataclass(frozen=True, slots=True)
class _ToastGone:
    id: int


@dataclass(frozen=True, slots=True)
class _Popped:
    """A screen asked to close (`pop(value)`): handled after the message that asked, if it is still on top."""

    value: Any
    screen: object


@dataclass(frozen=True, slots=True)
class _Tick:
    """An `@update.every` timer of a screen fired: it runs if the screen is open and the timer still active."""

    timer: Timer
    screen: object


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
    """Rows `node` needs at width `w`: the tallest of the layers (screens, dialogs and toasts)."""
    if isinstance(node, Behind):
        return _height_of(node.child, w)
    if isinstance(node, Layers):
        return max((_height_of(c, w) for c in node.children if c is not None), default=0)
    return node.measure(w)[1]


class App(Router, Dev):
    """`App(model, update, view)`; `update` is an `Update`, a function `(model, msg)`, or a dict of shortcuts
    `{"+": inc}` (the footer label comes from each docstring). `App(model, view)`: no update.

    `quit_keys=("q", "ctrl+c")` quit when neither the focused widget nor an active `update.key(...)` shortcut takes
    them (`()`: none). `confirm_quit=fn(model)` returns a question to ask first, or None to quit at once; it also
    applies to `quit` and `raise Quit`. `theme_key="ctrl+t"` opens the theme picker (None: off).
    """

    Quit = Quit

    def __init__(
        self,
        model: Any,
        update: Callable[..., Any] | dict[str, Callable],
        view: Callable[[Any], Child] | None = None,
        *,
        init: Cmd = None,
        theme: str | Theme = "tokyo-night",
        border: str | None = None,
        mouse: bool | None = None,
        hover: bool = False,
        select: bool = False,
        background: bool = True,
        hot_reload: bool = False,
        screenshot_key: str | None = None,
        theme_key: str | None = "ctrl+t",
        quit_keys: tuple[str, ...] = ("q", "ctrl+c"),
        confirm_quit: Callable[[Any], str | None] | None = None,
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
        self.model = model
        if view is None:  # App(model, view): no update
            if isinstance(update, dict):
                raise TypeError("App: with a dict of shortcuts, pass the view too: App(model, {...}, view)")
            self.update, self.view = Update(), update
        else:
            self.update = Update.from_keys(update) if isinstance(update, dict) else update
            self.view = view
        self.quit_keys = tuple(quit_keys)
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
        self.hot_reload = hot_reload
        self.screenshot_key = screenshot_key
        self.theme_key = theme_key  # e.g. "ctrl+t" opens the theme picker with no code in the app
        self.record = record  # path of an asciicast file: records the whole session
        self.record_key = record_key  # e.g. "f11": starts and stops a recording
        self.alt_screen = alt_screen
        self.frame_time = 1 / fps
        self._queue: asyncio.Queue = asyncio.Queue()
        self._tasks: set[asyncio.Task] = set()
        self._subs: dict[tuple[object, Timer], asyncio.Task] = {}  # running `@update.every` timers, per screen
        self._last: Buffer | None = None
        self._drawn: Any = None  # the model the last frame was drawn from
        self._pointer_read = False  # the last frame read where the mouse is: a mouse move must draw again
        self._toasts: tuple[Toast, ...] = ()
        self._toast_seq = 0
        self._sync = False  # True in the Tester: no event loop, only synchronous effects
        self._run_cmds = False  # Tester(cmds=True): run cmds and workers inline, to the end
        self._workers: Jobs = {}  # running jobs by name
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
        self._flush_timer: asyncio.TimerHandle | None = None  # reads a cut-short sequence (a lone ESC) as is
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
        if cmd is quit:  # `return m, quit`: the caller (`_run`) asks first or ends the app
            raise Quit
        if isinstance(cmd, list):
            for c in cmd:
                self._spawn(c)
        elif isinstance(cmd, Effect):
            self._effect(cmd)
        elif not self._sync:
            self._track(asyncio.ensure_future(self._run_cmd(cmd, self._owner())))
        elif self._run_cmds:
            owner = self._owner()
            self._queue_all(_bound(m, owner) for m in _run_now(cmd) if m is not None)

    async def _run_cmd(self, cmd: Any, owner: Any) -> None:
        """A cmd on the event loop: an async generator sends each message it yields; a coroutine, or a plain
        function run in a thread, sends its result."""
        if inspect.isasyncgenfunction(cmd):
            async for msg in cmd():
                if msg is not None:
                    self._queue.put_nowait(_bound(msg, owner))
            return
        result = await cmd() if inspect.iscoroutinefunction(cmd) else await asyncio.to_thread(cmd)
        if result is not None:
            self._queue.put_nowait(_bound(result, owner))

    def _track(self, task: asyncio.Task) -> None:
        self._tasks.add(task)
        task.add_done_callback(self._task_done)

    def _read(self, loop: asyncio.AbstractEventLoop, parser: KeyParser, data: bytes) -> None:
        """Queue the events in `data`; a sequence the read cut short is read as is if nothing follows it soon."""
        if self._flush_timer is not None:
            self._flush_timer.cancel()
        self._queue_all(parser.feed(data))
        self._flush_timer = loop.call_later(ESC_DELAY, self._flush, parser) if parser.pending else None

    def _flush(self, parser: KeyParser) -> None:
        self._flush_timer = None
        self._queue_all(parser.flush())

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
            case Toast():
                self._toast_seq += 1
                tid = self._toast_seq
                self._toasts = self._toasts + (replace(eff, id=tid),)
                if not self._sync:
                    asyncio.get_running_loop().call_later(eff.seconds, self._queue.put_nowait, _ToastGone(tid))
            case FocusOn(path=path):
                self._focus_on(path)
            case Push():
                self._push(eff)
            case Pop(value=value):
                self._queue.put_nowait(_Popped(value, self._owner()))
            case Reply(value=value):
                self._reply(value)
            case Work():
                self._start_work(eff)
            case CancelWork(name=name):
                for task, _ in self._workers.get(name, ()):
                    task.cancel()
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
        self._queue_all(callback(eff.on_done, code, self._owner()))

    def _start_work(self, job: Work) -> None:
        if self._sync:
            if self._run_cmds:
                self._queue_all(run_job_now(job, self._owner()))
            return
        self._track(start_job(job, self._workers, self._queue_all, self._owner()))

    def notify(self, message: str, kind: str = "info", title: str | None = None) -> None:
        """Show a toast from outside update (e.g. the App's own errors)."""
        self._effect(Toast(message, kind, title))

    def _sync_timers(self) -> None:
        """Start the `@update.every` timers that became active and stop the ones that did not stay so. Each screen
        keeps its own timers: the clocks of the screens below a pushed one keep running."""
        if self._sync:
            return
        wanted = {(token, timer) for token, update, model in self._stack()
                  for timer in _timers(update, model)}
        if not wanted and not self._subs:
            return
        for sub in set(self._subs) - wanted:
            self._subs.pop(sub).cancel()
        for sub in wanted - set(self._subs):

            async def loop(timer: Timer = sub[1], screen: object = sub[0]) -> None:
                while True:
                    await asyncio.sleep(timer.seconds)
                    self._queue.put_nowait(_Tick(timer, screen))

            self._subs[sub] = asyncio.ensure_future(loop())

    def _tick(self, tick: _Tick) -> bool:
        """Run a timer on its screen, unless that screen was closed or the timer stopped since it fired."""
        model = self._model_of(tick.screen)
        when = tick.timer.when
        if model is None or (when is not None and not when(model)):
            return True
        return self._deliver(tick.screen, tick.timer.fn)

    # ------------------------------------------------------------ messages

    def _target(self, msg: Any) -> Any:
        """Fill the `target` of mouse events with the id of the node drawn there."""
        if isinstance(msg, (Click, Release, Scroll, MouseMove)) and self._last is not None:
            return replace(msg, target=self._last.target_at(msg.x, msg.y))
        return msg

    def _apply(self, msg: Any) -> bool:
        """Process one message. Return False to stop."""
        if isinstance(msg, (Key, Paste, Click)):
            self._typed = time.monotonic()  # the cursor shows again at once
        done = self._internal(msg)
        if done is None:
            done = self._own_key(msg)
        if done is not None:
            return done
        if self.select and not self._modal and self._select(msg):
            return True
        msg = self._target(msg)
        self._track_tip(msg)
        if isinstance(msg, Click) and isinstance(msg.target, Press):
            msg = Key(msg.target.key)  # a shortcut shown on screen was clicked
            if not self._modal:
                return self._theme_pressed(msg) or self._press(msg)
        if isinstance(msg, Click) and isinstance(msg.target, Copies):
            self._effect(Copy(msg.target.text))
            self.notify(msg.target.label, "success")
            return True
        if isinstance(msg, SetTheme):
            self.theme = set_theme(msg.theme)
        self._redraw_before(msg)
        routed = self._route(msg)
        return routed if routed is not None else self._run(self._update, self.model, msg)

    def _internal(self, msg: Any) -> bool | None:
        """The App's own messages (what `_apply` returns for them); None when `msg` is not one of them."""
        match msg:
            case _Crash():
                raise msg.error
            case Stop():
                return False
            case _Stale():
                return True
            case Sync():
                self._waiting.append(msg.done)
                return True
            case Call():
                return self._deliver(msg.screen, msg.fn, msg.value)
            case _Tick():
                return self._tick(msg)
            case _Popped():  # a second pop from a screen already closed (two esc read together) is dropped
                return self._pop(msg.value) if msg.screen is self._token else True
            case _ToastGone():
                self._toasts = tuple(t for t in self._toasts if t.id != msg.id)
                return True
        return None

    def _own_key(self, msg: Any) -> bool | None:
        """The App's own keys: recording, ctrl+c on a dialog, the screenshot and the theme picker. None for
        any other message."""
        if not isinstance(msg, Key):
            return None
        name = msg.name
        if self.record_key and name == self.record_key:
            self._toggle_recording()
        elif name == "ctrl+c" and "ctrl+c" in self.quit_keys and self._modal and not self._keeps_ctrl_c(msg):
            return self._close_dialog()  # a quit confirm takes ctrl+c as its yes
        elif self.screenshot_key and name == self.screenshot_key:
            self._screenshot()
        elif not self._theme_pressed(msg):
            return None
        return True

    def _theme_pressed(self, key: Key) -> bool:
        """Open the theme picker when `key` is its key (never over a dialog)."""
        if self._modal or not self.theme_key or key.name != self.theme_key:
            return False
        self._effect(pick_theme())
        return True

    def _track_tip(self, msg: Any) -> None:
        """A target that carries a `tip` gets its tooltip with no code in the app; a click or a key hides it."""
        if isinstance(msg, MouseMove):
            tip = getattr(msg.target, "tip", None)
            self._tip = (tip, msg.x, msg.y) if isinstance(tip, str) and tip else None
        elif isinstance(msg, (Click, Key)):
            self._tip = None

    def _redraw_before(self, msg: Any) -> None:
        """Messages read together (a burst of keys): widgets drawn with the old model hold old values, so the
        frame is built again before a message that is routed to them."""
        if self._last is not None and self.model is not self._drawn and isinstance(msg, _ROUTED) \
                and not self._own_turn(msg):
            self._last = self.frame(self._size)

    def _keeps_ctrl_c(self, key: Key) -> bool:
        """A dialog whose own shortcut is ctrl+c (the quit question takes it as its yes)."""
        return self._modal and isinstance(self.update, Update) and self.update.has_shortcut(self.model, key)

    def _close_dialog(self) -> bool:
        """ctrl+c with a dialog open: the dialog cancels as on esc; one that stays open is closed anyway, so
        ctrl+c never traps the user. The next ctrl+c quits."""
        running = self._apply(Key("esc"))
        self._effect(Pop())  # dropped when esc already closed it
        return running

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
        self._pointer_read = buf.ctx.pointer_read
        for fn, value in calls:  # reported while drawing (a timer ran out): run as messages, after the frame
            self._queue.put_nowait(Call(anchored(fn, self.model), value, self._token))
        return buf

    def _frame(self, size: tuple[int, int], now: float) -> Buffer:
        base = cell_style("$fg", "$bg", 0) if self.background else None
        meter = self._meter
        if meter is not None:
            meter.start()
        node = as_node(self.view(self.model))
        if self._screens:
            node = Layers(*self._behind(), node)
        if self._toasts:
            node = Layers(node, Align(Toasts(self._toasts), "right", "bottom", margin=2))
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
        """Everything `frame` reads: while it stays equal, the next frame would be identical. The pointer counts only
        when the last frame read it (a `Tooltip`): over a view that does not, a mouse move draws nothing."""
        return (self.model, self._toasts, self._selection, self._tip, self.view, current_theme(),
                default_border(), default_solid(), color_mode(), self._focus, self._views, len(self._screens),
                self._pointer if self._pointer_read else None)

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
                self._resized(term, m)
            full = full or isinstance(m, (Resize, SetTheme))
            if self._suspended(term, m):
                full = True
            elif not self._apply(m):
                return full, False
        return full, True

    def _resized(self, term, m: Resize) -> None:
        self._size = (m.width, m.height)
        if self.inline:  # the scrollback above stays; the frame redraws in place
            return
        term.write("\x1b[2J")
        if self._recorder is not None:
            self._recorder.write("\x1b[2J")

    def _changed(self, msgs: list[Any], before: tuple, full: bool) -> bool:
        """Something on screen may differ from the last frame: the whole frame is due, a clock went stale, or
        what `frame` reads moved."""
        return full or any(isinstance(m, _Stale) for m in msgs) or self._screen_state() != before

    @staticmethod
    def _flood_wait(owed: bool, drawn_at: float) -> float | None:
        """How long to wait for messages: a frame held back by a flood is drawn when its time comes, even if
        nothing else arrives. None: until one does."""
        return max(0.0, drawn_at + 1 / FLOOD_FPS - time.monotonic()) if owed else None

    def _held(self, msgs: list[Any], pending: int, full: bool, drawn_at: float) -> bool:
        """Under a flood of messages a frame that is not urgent waits: what keeps arriving is drawn together,
        at most FLOOD_FPS times a second."""
        if full or any(isinstance(m, _URGENT) for m in msgs):
            return False
        flood = pending >= FLOOD_MESSAGES or not self._queue.empty()
        return flood and time.monotonic() - drawn_at < 1 / FLOOD_FPS

    async def _loop(self, term, prev: Buffer) -> None:
        """Apply messages and draw. Under a flood of messages (a worker or a process writing thousands a
        second) frames are drawn at most FLOOD_FPS times a second; input and clocks are drawn at once."""
        drawn_at = time.monotonic()
        owed = full = False  # a change not drawn yet; the next frame must be drawn whole
        pending = 0  # messages handled since a change was owed
        while True:
            msgs = await self._next_batch(self._flood_wait(owed, drawn_at))
            before = self._screen_state()
            redraw, running = self._handle_batch(term, msgs)
            full = full or redraw
            if not running:
                break
            self._sync_timers()
            owed = owed or self._changed(msgs, before, full)
            if not owed:
                self._release_waiting()  # nothing on screen would change: skip building the frame
                continue
            pending += len(msgs)
            if self._held(msgs, pending, full, drawn_at):
                continue
            prev = self._draw(term, None if full else prev, self._size)
            drawn_at, owed, full, pending = time.monotonic(), False, False, 0
        if self.inline:  # the frame left in the scrollback shows the final model
            self._draw(term, None if full else prev, self._size)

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
                lambda data: self._read(loop, parser, data),
                lambda w, h: self._queue.put_nowait(Resize(w, h)),
            )
            try:
                size = self._size = term.size()
                if self.record:
                    self._start_recording(self.record)
                if autopilot is not None:
                    self._track(asyncio.ensure_future(self._autopilot(autopilot)))
                self._spawn(self.init)
                if not self._apply(Resize(*size)):  # the app learns its size before the first frame
                    return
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


def run_inline(model: Any, update: Callable[[Any, Any], Any], view: Callable[[Any], Child], *,
               height: bool | int = True, **options: Any) -> Any:
    """Run a small app right below the prompt, in the scrollback, and return the final model.

    For a prompt, a picker or a progress bar in the middle of a script; the last frame stays on screen.
    `height`: True takes as many rows as the view needs, a number fixes it. `options` go to `App`.

        choice = run_inline(Pick(), update, view).choice
    """
    options.setdefault("background", False)
    return App(model, update, view, inline=height, **options).run()
