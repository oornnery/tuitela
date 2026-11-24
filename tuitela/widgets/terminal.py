"""Embedded terminal: a child process (a shell, `less`, `top`...) in a pseudo-terminal, drawn as a widget.

    class App_(Model):
        term: TerminalState                                      # TerminalState(argv=("htop",), id="top")

    m = App_(term=TerminalState())
    App(m, update, view, init=m.term.start(), quit_on_ctrl_c=False, suspend=False)

    update.bind("term")                                          # keys, paste, wheel and mouse go to the child
    @update.on((TerminalOutput, TerminalExited))                 # output arrived / the child ended
    def output(m, msg): return m.set(term=m.term.handle(msg))

    Terminal(m.term, focused=True, grow=1)                       # draws the screen; resizes the child

POSIX only (Linux, macOS): elsewhere the widget shows a "not supported" message and `start()` does nothing.
A basic VT100/xterm subset, enough for a shell, CLI tools and simple full-screen programs; not a full xterm.

Design: the screen (`tuitela.core.pty.TerminalScreen`) is mutable and lives in the immutable `TerminalState` through a
`TerminalSession` holder. The reader task feeds the screen as bytes arrive (on the event loop thread, the
same one `update` and `view` run on, so there is no race) and sends one `TerminalOutput` at a time; handling
it bumps `version`, so the model changes and the frame is redrawn. Output is never lost when the app does
not route the message (a hidden page or tab), and a flood of output becomes one redraw per frame.

Size: the widget cannot change state while drawing, so it only records the area it was given on the
session; the reader task applies it (screen resize + TIOCSWINSZ) and asks for a redraw. The app does nothing.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Hashable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..core.keys import ALT, CTRL, PASTE_END, PASTE_START, SHIFT, Click, Key, MouseMove, Paste, Release, Scroll
from ..core.pty import DEFAULT_PEN, SUPPORTED, Pen, PtyProcess, TerminalScreen
from ..core.state import Model, clamp
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node
from ..render.style import Style, StyleLike, cell_style

TERM = "xterm-256color"  # what the child is told it runs in: the subset here covers what it uses most
NOT_SUPPORTED = "embedded terminals are not supported on this platform (Linux and macOS only)"
DEFAULT_ESCAPE = ("ctrl+\\", "ctrl+|")  # ctrl+\ (kitty keyboard protocol / legacy encoding names)
SCROLL_KEYS = ("shift+pgup", "shift+pgdn")
WHEEL_LINES = 3


# ---------------------------------------------------------------- keys

_PLAIN = {"enter": "\r", "tab": "\t", "backspace": "\x7f", "esc": "\x1b", "space": " ", "shift+tab": "\x1b[Z",
          "ctrl+space": "\x00", "ctrl+backspace": "\x08", "alt+backspace": "\x1b\x7f"}
_CURSOR = {"up": "A", "down": "B", "right": "C", "left": "D", "home": "H", "end": "F"}
_FUNCTION = {"f1": "P", "f2": "Q", "f3": "R", "f4": "S"}
_TILDE = {"insert": 2, "delete": 3, "pgup": 5, "pgdn": 6, "f5": 15, "f6": 17, "f7": 18, "f8": 19, "f9": 20,
          "f10": 21, "f11": 23, "f12": 24}
_MODIFIERS = (("ctrl+", CTRL), ("alt+", ALT), ("shift+", SHIFT))


def _split_modifiers(name: str) -> tuple[int, str]:
    bits, changed = 0, True
    while changed:
        changed = False
        for prefix, bit in _MODIFIERS:
            if name.startswith(prefix) and len(name) > len(prefix):
                bits, name, changed = bits | bit, name[len(prefix) :], True
    return bits, name


def _ctrl(ch: str) -> str | None:
    if ch == "?":
        return "\x7f"
    if ch == " ":
        return "\x00"
    return chr(ord(ch) & 0x1F) if ord(ch) >= ord("@") and ord(ch) < 0x80 else None


def key_bytes(name: str, app_cursor: bool = False) -> bytes | None:
    """What a terminal sends for the key named `name` (a `Key.name`), or None if it sends nothing.

        key_bytes("ctrl+c") == b"\\x03"; key_bytes("up", app_cursor=True) == b"\\x1bOA"
    """
    if name in _PLAIN:
        return _PLAIN[name].encode()
    bits, base = _split_modifiers(name)
    param = f"1;{bits + 1}" if bits else ""
    if base in _CURSOR:
        if bits:
            return f"\x1b[{param}{_CURSOR[base]}".encode()
        return (("\x1bO" if app_cursor else "\x1b[") + _CURSOR[base]).encode()
    if base in _FUNCTION:
        return (f"\x1b[{param}{_FUNCTION[base]}" if bits else f"\x1bO{_FUNCTION[base]}").encode()
    if base in _TILDE:
        return (f"\x1b[{_TILDE[base]};{bits + 1}~" if bits else f"\x1b[{_TILDE[base]}~").encode()
    if base in _PLAIN:  # alt+enter, shift+enter...
        return (("\x1b" if bits & ALT else "") + _PLAIN[base]).encode()
    if len(base) != 1:
        return None
    ch = _ctrl(base) if bits & CTRL else base
    if ch is None:
        return None
    return (("\x1b" if bits & ALT else "") + ch).encode()


def _mouse_bytes(screen: TerminalScreen, button: int, x: int, y: int, pressed: bool) -> bytes:
    """A mouse report in the encoding the child asked for (SGR 1006, else the old X10 one)."""
    if screen.sgr_mouse:
        return f"\x1b[<{button};{x + 1};{y + 1}{'M' if pressed else 'm'}".encode()
    code = button if pressed else 3
    return b"\x1b[M" + bytes(min(255, 32 + v) for v in (code, x + 1, y + 1))


# ---------------------------------------------------------------- process and state


@dataclass(frozen=True)
class TerminalOutput:
    """The child of terminal `id` wrote something (already on its screen): draw again."""

    id: Hashable


@dataclass(frozen=True)
class TerminalExited:
    """The child of terminal `id` ended. `status` is its exit code (negative: killed by that signal),
    None when it could not start (`error` says why)."""

    id: Hashable
    status: int | None
    error: str = ""


_OUTPUT, _RESIZE, _EOF = "output", "resize", "eof"
EXIT_POLL = 0.01  # seconds between checks for the exit status once the pty closed


class TerminalSession:
    """Mutable holder shared by the copies of a `TerminalState`: the screen, the process, and what the
    widget saw last frame (`area`, the requested size). Not meant to be used directly."""

    def __init__(self, cols: int = 80, rows: int = 24) -> None:
        self.screen = TerminalScreen(cols, rows)
        self.process = PtyProcess()
        self.area: Rect | None = None  # where the widget drew the screen last frame
        self._wanted: tuple[int, int] | None = None
        self._wake: asyncio.Queue | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queued = False  # an output message is waiting: do not queue another

    def request_size(self, cols: int, rows: int) -> None:
        """Called by the widget while drawing: the reader task applies it, outside the render."""
        if (cols, rows) == self._wanted or cols < 1 or rows < 1:
            return
        self._wanted = (cols, rows)
        if self._wake is not None:
            self._wake.put_nowait(_RESIZE)

    def _apply_size(self) -> None:
        if self._wanted is not None and self._wanted != (self.screen.cols, self.screen.rows):
            self.screen.resize(*self._wanted)
            self.process.resize(*self._wanted)

    def send(self, data: bytes) -> None:
        """Write to the child; what its pty cannot take now goes out when the fd is writable."""
        self.process.write(data)
        if self.process.pending and self._loop is not None and self.process.fd is not None:
            self._loop.add_writer(self.process.fd, self._on_writable)

    def _on_writable(self) -> None:
        self.process.flush()
        if not self.process.pending and self._loop is not None and self.process.fd is not None:
            self._loop.remove_writer(self.process.fd)

    def _on_readable(self) -> None:
        data = self.process.read()
        wake = self._wake
        if wake is None:
            return
        if data == b"":
            return
        if data is None:
            if self._loop is not None and self.process.fd is not None:
                self._loop.remove_reader(self.process.fd)
            wake.put_nowait(_EOF)
            return
        reply = self.screen.feed(data)
        if reply:
            self.send(reply)
        if not self._queued:
            self._queued = True
            wake.put_nowait(_OUTPUT)

    async def run(self, id: Hashable, argv: tuple[str, ...], env: dict[str, str], cwd: str | None):
        """Async generator cmd: spawn the child, then yield TerminalOutput / TerminalExited for it."""
        if self.process.started:
            return
        self._apply_size()
        try:
            self.process.spawn(argv, env=env, cwd=cwd, size=(self.screen.cols, self.screen.rows))
        except OSError as e:
            self.screen.feed(f"tuitela: cannot start {argv[0]}: {e.strerror or e}\r\n")
            yield TerminalExited(id, None, str(e))
            return
        loop, fd = asyncio.get_running_loop(), self.process.fd
        assert fd is not None
        self._loop, self._wake = loop, asyncio.Queue()
        loop.add_reader(fd, self._on_readable)
        try:
            while (item := await self._wake.get()) != _EOF:
                if item == _RESIZE:
                    self._apply_size()
                self._queued = False
                yield TerminalOutput(id)
            while self.process.returncode is None:
                await asyncio.sleep(EXIT_POLL)
            yield TerminalExited(id, self.process.returncode)
        finally:
            loop.remove_reader(fd)
            loop.remove_writer(fd)
            self._wake = self._loop = None
            self.process.close()  # on app exit (task cancelled) this hangs up the child and reaps it


def _child_env(env: Mapping[str, str] | None) -> dict[str, str]:
    """The child's environment: the given one (TERM added if missing) or ours with TERM set for this screen."""
    if env is not None:
        return {"TERM": TERM, **env}
    inherited = {k: v for k, v in os.environ.items() if k not in ("COLUMNS", "LINES")}
    return {**inherited, "TERM": TERM}


class TerminalState(Model):
    """An embedded terminal for `update.bind(...)`: keys, pastes, wheel and mouse go to the child.

        term = TerminalState(argv=("/bin/sh",), id="sh")    # argv None: the user's $SHELL (else /bin/sh)
        return m, m.term.start()                            # spawning is a side effect: a cmd
        @update.on((TerminalOutput, TerminalExited)) def out(m, msg): return m.set(term=m.term.handle(msg))

    `escape` keys never reach the child, so the app keeps a way out (focus another pane, quit...).
    shift+pgup / shift+pgdn and the wheel scroll back on the primary screen. Writing to the child happens
    in `handle` (like any terminal input); the screen is updated by the reader task.
    """

    id: Hashable = "terminal"
    argv: tuple[str, ...] | None = None
    env: Mapping[str, str] | None = None  # None: ours, with TERM set; given: used as is (TERM added if missing)
    cwd: str | None = None
    escape: tuple[str, ...] = DEFAULT_ESCAPE
    session: TerminalSession = field(default_factory=TerminalSession)
    version: int = 0  # bumped on output: the model changes and the frame is redrawn
    scroll: int = 0  # lines scrolled back into the scrollback
    exited: bool = False
    status: int | None = None  # exit status once `exited`
    error: str = ""  # why the child could not start

    @property
    def screen(self) -> TerminalScreen:
        return self.session.screen

    @property
    def running(self) -> bool:
        return self.session.process.running

    @property
    def title(self) -> str:
        return self.screen.title

    def start(self) -> Any:
        """Cmd that spawns the child and streams its messages. None where pseudo-terminals do not exist."""
        if not SUPPORTED:
            return None
        argv = self.argv or (os.environ.get("SHELL") or "/bin/sh",)
        env, session, cwd, id = _child_env(self.env), self.session, self.cwd, self.id

        async def run():
            async for msg in session.run(id, argv, env, cwd):
                yield msg

        return run

    def send(self, data: bytes | str) -> None:
        """Write raw input to the child (e.g. a command the app types for the user)."""
        self.session.send(data.encode() if isinstance(data, str) else data)

    def hangup(self) -> None:
        """Ask the child to end (SIGHUP); TerminalExited follows."""
        self.session.process.hangup()

    def _inside(self, msg: Any) -> bool:
        area = self.session.area
        return area is not None and area.x <= msg.x < area.x + area.w and area.y <= msg.y < area.y + area.h

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, (TerminalOutput, TerminalExited)):
            return msg.id == self.id
        if isinstance(msg, Key):
            if msg.name in self.escape:
                return False
            return (msg.name in SCROLL_KEYS and not self.screen.alt) or self.running
        if isinstance(msg, Paste):
            return self.running
        if isinstance(msg, Scroll):
            return self._inside(msg)
        if isinstance(msg, (Click, Release, MouseMove)):
            return self.running and self.screen.mouse != 0 and self._inside(msg)
        return False

    def handle(self, msg: Any) -> TerminalState:
        match msg:
            case TerminalOutput(id=id) if id == self.id:
                return self.set(version=self.version + 1)
            case TerminalExited(id=id) if id == self.id:
                return self.set(version=self.version + 1, exited=True, status=msg.status, error=msg.error)
            case Key(name=name) if name in SCROLL_KEYS and not self.screen.alt:
                page = max(1, self.screen.rows - 1)
                return self._scrolled(page if name == "shift+pgup" else -page)
            case Key(name=name) if name not in self.escape:
                data = key_bytes(name, self.screen.app_cursor)
                if data is not None:
                    self.send(data)
                return self.set(scroll=0) if self.scroll else self
            case Paste(text=text):
                return self._paste(text)
            case Scroll():
                return self._wheel(msg)
            case Click() | Release() | MouseMove():
                return self._mouse(msg)
        return self

    def _scrolled(self, lines: int) -> TerminalState:
        return self.set(scroll=clamp(self.scroll + lines, 0, len(self.screen.scrollback)))

    def _paste(self, text: str) -> TerminalState:
        text = text.replace("\r\n", "\r").replace("\n", "\r").replace(PASTE_END, "")  # no escaping the bracket
        self.send(PASTE_START + text + PASTE_END if self.screen.bracketed_paste else text)
        return self.set(scroll=0) if self.scroll else self

    def _wheel(self, msg: Scroll) -> TerminalState:
        screen, area = self.screen, self.session.area
        if self.running and screen.mouse and area is not None:
            self.send(_mouse_bytes(screen, 64 + (msg.delta > 0), msg.x - area.x, msg.y - area.y, True))
            return self
        if screen.alt:  # full-screen programs without mouse support scroll with the arrows
            if self.running:
                self.send((key_bytes("down" if msg.delta > 0 else "up", screen.app_cursor) or b"") * WHEEL_LINES)
            return self
        return self._scrolled(-msg.delta * WHEEL_LINES)

    def _mouse(self, msg: Any) -> TerminalState:
        area, screen = self.session.area, self.screen
        if area is None:
            return self
        x, y = msg.x - area.x, msg.y - area.y
        buttons = {"left": 0, "middle": 1, "right": 2}
        if isinstance(msg, Click):
            self.send(_mouse_bytes(screen, buttons.get(msg.button, 0), x, y, True))
        elif isinstance(msg, Release):
            self.send(_mouse_bytes(screen, buttons.get(msg.button or "left", 0), x, y, False))
        elif (msg.button is not None and screen.mouse >= 1002) or screen.mouse == 1003:
            self.send(_mouse_bytes(screen, 32 + buttons.get(msg.button or "", 3), x, y, True))
        return self


# ---------------------------------------------------------------- widget


class Terminal(Node):
    """Draws a `TerminalState`: the screen with the child's colors (default colors come from the theme),
    the cursor while `focused`, and a marker while scrolled back. It asks the child to take its size.

        Terminal(m.term, focused=m.focus == "term", grow=1)
    """

    __slots__ = ("focused", "state")

    def __init__(self, state: TerminalState, *, focused: bool = False, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.state, self.focused = state, focused

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, self.state.screen.rows

    def _render(self, buf: Buffer, rect: Rect) -> None:
        buf.fill(rect, " ", self.style.cell)
        if not SUPPORTED:
            text = NOT_SUPPORTED[: rect.w]
            buf.put(rect.x + max(0, (rect.w - len(text)) // 2), rect.y + rect.h // 2, text,
                    (self.style | Style(fg="$muted")).cell, rect)
            return
        session = self.state.session
        session.area = rect
        session.request_size(rect.w, rect.h)
        screen, scroll = self.state.screen, self.state.scroll
        for y, (chars, pens) in enumerate(screen.visible(scroll)[: rect.h]):
            _draw_row(buf, rect, rect.y + y, chars, pens)
        if scroll and not screen.alt:
            mark = f" ↑ {min(scroll, len(screen.scrollback))} lines "
            buf.put(rect.x + max(0, rect.w - len(mark)), rect.y, mark,
                    (self.style | Style(fg="$bg", bg="$primary", bold=True)).cell, rect)
        elif self.focused and screen.cursor_visible:
            x, y = screen.cursor
            if x < rect.w and y < rect.h:
                buf.cursor = (rect.x + x, rect.y + y)


def _draw_row(buf: Buffer, rect: Rect, y: int, chars: list[str], pens: list[Pen]) -> None:
    """One screen row as runs of cells sharing a pen (one `put` per run)."""
    n = min(len(chars), rect.w)
    x = 0
    while x < n:
        pen, j = pens[x], x + 1
        while j < n and pens[j] == pen:
            j += 1
        text = "".join(chars[x:j])
        if pen != DEFAULT_PEN or text.strip():
            fg, bg, flags = pen
            buf.put(rect.x + x, y, text, cell_style(fg, bg, flags), rect)
        x = j
