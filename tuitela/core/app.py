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
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ..render.buffer import Buffer
from ..render.look import SetLook, look
from ..render.meter import profiling
from ..render.node import Child
from ..render.options import Border, ToastKind, ToastPlace
from ..render.record import Recorder
from ..render.settings import load as load_settings
from ..render.settings import path as settings_path
from ..render.settings import save as save_settings
from ..render.theme import Theme
from ..widgets.dialogs.theme import pick_theme
from ..widgets.feedback.toast import PLACES
from .accessible import Linear, wanted
from .commands import Commands
from .cues import Clock, Cues
from .dev import Dev
from .draw import Drawing, _Stale
from .effects import (
    Call,
    Copy,
    Effect,
    FocusOn,
    Pop,
    Push,
    Reply,
    RunProgram,
    Screenshot,
    Send,
    Toast,
)
from .keys import ESC_DELAY, Click, Copies, Key, KeyParser, MouseMove, Paste, Press, Release, Scroll
from .pilot import Pilot, Stop, Sync, Tour
from .routing import AppKeys, Quit, quit
from .selection import CLICK_SERIES_SECONDS, SERIES_LENGTH, MouseSelection, select_step
from .terminal import HeadlessTerminal, open_terminal
from .update import Timer, Update
from .worker import CancelWork, Jobs, Work, callback, end_jobs, run_job_now, start_job


@dataclass(frozen=True, slots=True)
class Resize:
    """The terminal size: sent once before the first frame, and on each change."""

    width: int
    height: int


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
_ROUTED = (Key, Paste, Click, Release, Scroll, MouseMove)  # messages the widgets get
FLOOD_FPS = 30  # frames a second at most while messages keep arriving that are not input
FLOOD_MESSAGES = 8  # messages handled while a frame is owed that make a flood (a 60 fps animation sends 1)
def _same_wheel(a: Scroll, b: Scroll) -> bool:
    return (a.x, a.y, a.sideways) == (b.x, b.y, b.sideways)


def _coalesced(msgs: list[Any]) -> list[Any]:
    """A burst of the mouse read together becomes one message, drawn once instead of building a frame per event
    (which made a drag fall further behind the pointer with every read). Wheel events in a row over the same
    cell are summed (a fast flick, a touchpad); pointer moves in a row with the same button keep the last one.
    shortcut: a widget that draws the pointer's path (freehand) gets only the last point of a burst; keep every
    move for it if one is ever added."""
    out: list[Any] = []
    for m in msgs:
        last = out[-1] if out else None
        if isinstance(m, Scroll) and isinstance(last, Scroll) and _same_wheel(m, last):
            out[-1] = replace(last, delta=last.delta + m.delta)
            if not out[-1].delta:  # up and down cancelled out
                out.pop()
        elif isinstance(m, MouseMove) and isinstance(last, MouseMove) and m.button == last.button:
            out[-1] = m  # a drag places things from where it started, so the moves in between change nothing
        else:
            out.append(m)
    return out


class App(Commands, Dev, Drawing):
    """`App(model, update, view)`; `update` is an `Update`, a function `(model, msg)`, or a dict of shortcuts
    `{"+": inc}` (the footer label comes from each docstring). `App(model, view)`: no update.

    `keys=AppKeys(...)` sets the App's own keys: quit (`q` and `ctrl+c` unless a widget or a shortcut takes them),
    the theme picker (`ctrl+t`), the help panel (`?`), the command palette (`ctrl+p`), a screenshot and a recording
    (off). `confirm_quit=fn(model)` returns a question to ask first (a text, or a dialog such as `fx.choose` that
    quits with `raise Quit(model)`), or None to quit at once; it also applies to `fx.quit` and `raise Quit`.
    `toasts` places the toasts ("bottom-right", "top-right", "top-left", "bottom-left", "top" or "bottom");
    `toast_bar=True` gives each one a line that runs down with the time it has left.
    `settings="myapp"` (an app name: the user's config folder) or a `Path` keeps the look between runs: loaded at
    start, saved on each `fx.look` or theme pick; nothing is written without it.
    `accessible=True` (or TUITELA_ACCESSIBLE=1) writes plain lines a screen reader follows instead of the
    full-screen frame.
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
        border: Border | None = None,
        mouse: bool | None = None,
        hover: bool = False,
        select: bool = False,
        background: bool = True,
        hot_reload: bool = False,
        keys: AppKeys = AppKeys(),  # noqa: B008  # frozen: one shared default is safe
        confirm_quit: Callable[[Any], str | Push | None] | None = None,
        record: str | Path | None = None,
        alt_screen: bool = True,
        fps: int = 60,
        inline: bool | int = False,
        suspend: bool = True,
        focus_events: bool = False,
        kitty_keys: bool = True,
        meter: bool = False,
        toasts: ToastPlace = "bottom-right",
        toast_bar: bool = False,
        accessible: bool | None = None,
        settings: str | Path | None = None,
    ) -> None:
        self.model = model
        self._set_update(update, view)
        self.keys, self.confirm_quit = keys, confirm_quit
        self._init_router()
        self._init_commands()
        self._set_toasts(toasts, toast_bar)
        self._init_drawing(meter)
        self._init_state()
        self.init = init
        look.set(theme=theme, border=border)  # a shortcut: the look is the library's, not this App's
        self._settings = settings_path(settings) if settings is not None else None
        if self._settings:
            load_settings(self._settings)  # what the user kept wins over `theme` and `border`
        self._set_inline(inline, mouse)
        self.hover = hover
        self.suspend = suspend  # ctrl+z stops the app and gives the shell back (POSIX); fg resumes it
        self.focus_events = focus_events  # FocusIn / FocusOut reach update when the window gains or loses focus
        self.kitty_keys = kitty_keys  # kitty keyboard protocol where supported: ctrl+i != tab, shift+enter...
        self.select = select  # a left drag inside a `selectable` node selects its text and copies it on release
        self.background, self.hot_reload, self.alt_screen = background, hot_reload, alt_screen
        self.record = record  # the path of an asciicast of the whole session (`keys.record` records a part)
        self.frame_time = 1 / fps
        if wanted(accessible):  # plain lines for screen readers (`accessible.py`): no alternate screen, no mouse
            self._linear, self.alt_screen, self.mouse = Linear(), False, False

    def _set_update(self, update: Callable[..., Any] | dict[str, Callable], view: Callable | None) -> None:
        """`App(model, update, view)`, with `update` also as a dict of shortcuts, or `App(model, view)`."""
        if view is None:  # App(model, view): no update
            if isinstance(update, dict):
                raise TypeError("App: with a dict of shortcuts, pass the view too: App(model, {...}, view)")
            self.update, self.view = Update(), update
        else:
            self.update = Update.from_keys(update) if isinstance(update, dict) else update
            self.view = view

    def _set_toasts(self, place: ToastPlace, bar: bool) -> None:
        if place not in PLACES:
            raise ValueError(f"toasts: use one of {', '.join(PLACES)} (got {place!r})")
        self.toast_place, self.toast_bar = place, bar

    def _set_inline(self, inline: bool | int, mouse: bool | None) -> None:
        """`inline`: drawn below the prompt, in the scrollback, as tall as the view (True) or that many rows; it
        has no mouse, which would take over the terminal's scrolling."""
        if not isinstance(inline, int) or (type(inline) is int and inline < 1):
            raise ValueError(f"inline: use True (as tall as the view) or a number of rows >= 1 (got {inline!r})")
        if inline and mouse:
            raise ValueError("inline mode does not support the mouse: it would take over the terminal's scrolling")
        self.inline = inline
        self.mouse = not inline if mouse is None else mouse

    def _init_state(self) -> None:
        """What the App keeps while it runs."""
        self._selection = MouseSelection()
        self._click: tuple[float, int, int, int] = (0.0, -1, -1, 0)  # last left press: (time, x, y, place in series)
        self._tip: tuple[str, int, int] | None = None  # tooltip of the target under the mouse: (text, x, y)
        self.selected_text: str | None = None  # text of the last mouse selection
        self._queue: asyncio.Queue = asyncio.Queue()
        self._tasks: set[asyncio.Task] = set()
        self._subs: dict[tuple[object, Timer], asyncio.Task] = {}  # running `@update.every` timers, per screen
        self._toasts: tuple[Toast, ...] = ()
        self._toast_seq = 0
        self._sync = False  # True in the Tester: no event loop, only synchronous effects
        self._run_cmds = False  # Tester(cmds=True): run cmds and workers inline, to the end
        self._workers: Jobs = {}  # running jobs by name
        self._recorder: Recorder | None = None
        self._cues: Cues | None = None  # a tour's pointer and captions (`run(tour=...)`)
        self._clock = Clock()  # the time a tour and its recording follow
        self._size = (0, 0)
        self._waiting: list[asyncio.Future] = []  # pilot markers resolved after the next draw
        self._term: Any = None
        self.copied: str | None = None  # last text sent to the clipboard
        self._flush_timer: asyncio.TimerHandle | None = None  # reads a cut-short sequence (a lone ESC) as is

    def run(self, *, autopilot: Callable[[Pilot], Any] | None = None, headless: bool = False,
            size: tuple[int, int] = (100, 30), tour: Tour | None = None) -> Any:
        """Run until Quit or ctrl+c and return the final model.

        `autopilot` is an async function that receives a `Pilot` and drives the app (press, click,
        wait_for...); the app quits when it returns. `headless=True` runs without a terminal, with a
        screen of `size`: for tests and automated workflows. `tour=Tour()`: while the app records, the
        script runs at a human pace, with the pointer and the keys pressed drawn in the recording.
        """
        if headless and autopilot is None:
            raise ValueError("run: headless=True needs an autopilot script, or the app would never end")
        if tour is not None and autopilot is None:
            raise ValueError("run: tour= sets the pace of an autopilot script: pass autopilot= too")
        self._cues = Cues(tour) if tour is not None else None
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
                self._toasts = self._toasts + (replace(eff, id=tid, shown=time.monotonic()),)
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
            case Screenshot(path=path):
                self._screenshot(path)
            case Copy(text=text):
                self._copy(text)

    def _copy(self, text: str) -> None:
        """Keep `text` as `copied` and send it to the terminal clipboard (OSC 52)."""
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

    def notify(self, message: str, kind: ToastKind = "info", title: str | None = None) -> None:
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
        if isinstance(msg, SetLook):
            msg.apply()
            self._save_settings()
        self._redraw_before(msg)
        routed = self._route(msg)
        return routed if routed is not None else self._run(self._update, self.model, msg)

    def _save_settings(self) -> None:
        if not self._settings:
            return
        try:
            save_settings(self._settings)
        except OSError as e:
            self.notify(f"Could not save the settings: {e.strerror or e}", "error")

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
        if self.keys.record and name == self.keys.record:
            self._toggle_recording()
        elif name == "ctrl+c" and "ctrl+c" in self.keys.quit and self._modal and not self._keeps_ctrl_c(msg):
            return self._close_dialog()  # a quit confirm takes ctrl+c as its yes
        elif self.keys.screenshot and name == self.keys.screenshot:
            self._screenshot()
        elif not self._theme_pressed(msg):
            return None
        return True

    def _theme_pressed(self, key: Key) -> bool:
        """Open the theme picker when `key` is its key (never over a dialog)."""
        if self._modal or not self.keys.theme or key.name != self.keys.theme:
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
        for m in _coalesced(msgs):
            if isinstance(m, Resize):
                self._resized(term, m)
            full = full or isinstance(m, (Resize, SetLook))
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
                end_jobs(self._workers)  # after the screen is given back: the wait is not a frozen frame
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
