"""Pseudo-terminals: the child process (`PtyProcess`) and the screen it draws on (`TerminalScreen`).

    proc = PtyProcess()
    proc.spawn(["/bin/sh"], env=env, cwd=None, size=(80, 24))
    proc.write(b"ls\\r")
    data = proc.read()            # never blocks: b"" when nothing arrived, None once the child side closed
    proc.resize(100, 30)          # TIOCSWINSZ: the child gets SIGWINCH
    proc.close()                  # SIGHUP, then SIGKILL if it lingers; reaps the child and closes the fd

`PtyProcess` is `PosixPty` here on Linux and macOS, and `WindowsPty` (`tuitela.core.conpty`, a pseudo-console) on
Windows 10 1809+; `SUPPORTED` is False on an older Windows.

It runs whatever it is given with the user's privileges, like any terminal: pass an argv list (never a
shell string built from untrusted input).

    screen = TerminalScreen(80, 24)
    reply = screen.feed(data)     # the child's output; reply: bytes to send back (cursor position reports)
    screen.lines(), screen.cursor, screen.title

The screen is pure (no IO) and understands a basic VT100/xterm subset; the widget lives in
`tuitela.widgets.terminal`.
"""

from __future__ import annotations

import asyncio
import codecs
import contextlib
import itertools
import os
import re
import signal
import struct
import subprocess
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from typing import Union

from ..render.buffer import CONT
from ..render.style import BOLD, DIM, ITALIC, REVERSE, STRIKE, UNDERLINE
from ..render.text import clusters
from .state import clamp

if os.name == "nt":
    from .conpty import SUPPORTED, WindowsPty
else:
    import fcntl
    import termios

    SUPPORTED = os.name == "posix"

READ_SIZE = 65536
HANGUP_GRACE = 0.5  # seconds a child gets to exit after SIGHUP before SIGKILL


def _take_terminal() -> None:
    """In the child, after setsid: make the pty its controlling terminal (job control, SIGWINCH, ctrl+c)."""
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


def _set_size(fd: int, cols: int, rows: int) -> None:
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


class PosixPty:
    """One child process attached to a pseudo-terminal. Mutable: the terminal state holds it."""

    def __init__(self) -> None:
        self.fd: int | None = None  # master side; non-blocking
        self._popen: subprocess.Popen | None = None
        self._out = bytearray()  # input the child did not take yet (its pty buffer was full)
        self._watched: tuple[asyncio.AbstractEventLoop, int] | None = None

    @property
    def pid(self) -> int | None:
        return self._popen.pid if self._popen is not None else None

    @property
    def started(self) -> bool:
        return self._popen is not None

    @property
    def running(self) -> bool:
        return self._popen is not None and self.fd is not None and self._popen.poll() is None

    @property
    def returncode(self) -> int | None:
        """Exit status once the child ended (negative: killed by that signal), else None."""
        return self._popen.poll() if self._popen is not None else None

    @property
    def pending(self) -> bool:
        """Input is waiting for the child to read (call `flush` when the fd is writable)."""
        return bool(self._out)

    def spawn(self, argv: Sequence[str], *, env: Mapping[str, str] | None = None, cwd: str | None = None,
              size: tuple[int, int] = (80, 24)) -> None:
        if not SUPPORTED:
            raise OSError("pseudo-terminals are not supported on this platform")
        if self._popen is not None:
            raise RuntimeError("PtyProcess.spawn: this process was already started")
        if not argv:
            raise ValueError("PtyProcess.spawn: argv is empty")
        master, slave = os.openpty()
        try:
            _set_size(slave, *size)
            # preexec_fn: the child must take the pty as its controlling terminal (no other stdlib way on 3.10)
            self._popen = subprocess.Popen(  # noqa: S603 - argv list from the app, no shell
                list(argv), stdin=slave, stdout=slave, stderr=slave, env=env, cwd=cwd,
                start_new_session=True, preexec_fn=_take_terminal,  # noqa: PLW1509 - one ioctl in the child, before exec
                close_fds=True)
        except BaseException:
            os.close(master)
            raise
        finally:
            os.close(slave)
        os.set_blocking(master, False)
        self.fd = master

    def watch(self, loop: asyncio.AbstractEventLoop, on_readable: Callable[[], object]) -> None:
        """Call `on_readable` on `loop` while there is something to `read` (the end included)."""
        if self.fd is None:
            raise RuntimeError("PtyProcess.watch: the process has no terminal to read")
        self._watched = loop, self.fd
        loop.add_reader(self.fd, on_readable)

    def unwatch(self) -> None:
        if self._watched is not None:
            loop, fd = self._watched
            self._watched = None
            loop.remove_reader(fd)

    def read(self) -> bytes | None:
        """What the child wrote so far, b"" when nothing arrived, None when its side of the pty closed."""
        if self.fd is None:
            return None
        try:
            data = os.read(self.fd, READ_SIZE)
        except BlockingIOError:
            return b""
        except OSError:  # EIO: every copy of the child side was closed (the child exited)
            return None
        return data or None

    def write(self, data: bytes) -> None:
        """Send input to the child. What does not fit in the pty buffer waits for `flush`."""
        if self.fd is None:
            return
        self._out += data
        self.flush()

    def flush(self) -> None:
        while self._out and self.fd is not None:
            try:
                n = os.write(self.fd, self._out)
            except BlockingIOError:
                return
            except OSError:  # the child is gone: drop its input
                self._out.clear()
                return
            del self._out[:n]

    def resize(self, cols: int, rows: int) -> None:
        if self.fd is None:
            return
        _set_size(self.fd, cols, rows)  # the kernel signals SIGWINCH to the foreground job
        self._signal(signal.SIGWINCH)  # and the child itself, in case it has no controlling terminal

    def hangup(self) -> None:
        """Ask the child to end, as a closed terminal window does (SIGHUP to its process group)."""
        self._signal(signal.SIGHUP)

    def _signal(self, sig: int) -> None:
        if self._popen is None or self._popen.poll() is not None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self._popen.pid, sig)

    def close(self) -> None:
        """Stop the child (SIGHUP, then SIGKILL after a grace period), reap it and close the fd."""
        popen = self._popen
        if popen is not None and popen.poll() is None:
            self.hangup()
            try:
                popen.wait(HANGUP_GRACE)
            except subprocess.TimeoutExpired:
                self._signal(signal.SIGKILL)
                popen.wait()
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        self._out.clear()


PtyProcess = WindowsPty if os.name == "nt" else PosixPty


# ---------------------------------------------------------------- screen

Color = Union[int, str, None]  # palette index 0-255, "#rrggbb" or None (default color)
Pen = tuple[Color, Color, int]  # (fg, bg, flags): what the child's SGR set
Row = tuple[list[str], list[Pen]]
Grid = tuple[list[list[str]], list[list[Pen]]]

DEFAULT_PEN: Pen = (None, None, 0)
TAB_WIDTH = 8
SCROLLBACK = 2000  # lines kept above the primary screen
MAX_STRING = 4096  # longest OSC payload kept (a window title); the rest of a longer one is dropped
MAX_ARG = 9999  # numeric CSI parameters are clamped: "\x1b[99999999L" must not loop for ages

_TEXT = re.compile(r"[^\x00-\x1f\x7f-\x9f]+")  # printable run
_CSI = re.compile(r"\x1b\[([0-?]*)([ -/]*)([@-~])")
_CSI_START = re.compile(r"\x1b\[[0-?]*[ -/]*")  # a CSI sequence so far (the final byte may come later)
_STRING_END = re.compile(r"\x07|\x1b")
_STRINGS = "]PX^_"  # OSC, DCS, SOS, PM, APC: skipped up to BEL or ST; OSC 0/2 set the title
# DEC special graphics (ESC ( 0): the line-drawing set ncurses uses for boxes
_DEC_GRAPHICS = str.maketrans("`afgjklmnopqrstuvwxyz{|}~", "◆▒°±┘┐┌└┼⎺⎻─⎼⎽├┤┴┬│≤≥π≠£·")
_SGR_ON = {1: BOLD, 2: DIM, 3: ITALIC, 4: UNDERLINE, 7: REVERSE, 9: STRIKE, 21: UNDERLINE}
_SGR_OFF = {22: BOLD | DIM, 23: ITALIC, 24: UNDERLINE, 27: REVERSE, 29: STRIKE}


def _int(s: str) -> int:
    return min(int(s), MAX_ARG) if s.isdigit() else 0


def _channel(values: list[str]) -> Color:
    """'5;n' or '2;r;g;b' (already split) as a color, or None when malformed (the color stays)."""
    nums = [_int(v) for v in values[1:]]
    if values[:1] == ["5"] and len(nums) == 1 and nums[0] <= 255:
        return nums[0]
    if values[:1] == ["2"] and len(nums) == 3 and max(nums) <= 255:
        return "#{:02x}{:02x}{:02x}".format(*nums)
    return None


def _extended(parts: list[str], i: int) -> tuple[Color, int]:
    """38/48 color starting at parts[i]: colon form ('38:2::r:g:b') or semicolon form ('38;5;n')."""
    sub = parts[i].split(":")
    if len(sub) > 1:
        values = sub[1:]
        if values[:1] == ["2"] and len(values) == 5:  # 38:2:<colorspace>:r:g:b
            values = [values[0], *values[2:]]
        return _channel(values), i + 1
    mode = parts[i + 1] if i + 1 < len(parts) else ""
    count = {"5": 2, "2": 4}.get(mode, 1)
    return _channel(parts[i + 1 : i + 1 + count]), i + 1 + count


def _sgr_simple(code: int, sub: list[str], pen: Pen) -> Pen:
    fg, bg, flags = pen
    if code == 0:
        return DEFAULT_PEN
    if code == 4 and sub[1:2] == ["0"]:  # 4:0 is "no underline"
        return fg, bg, flags & ~UNDERLINE
    if code in _SGR_ON:
        return fg, bg, flags | _SGR_ON[code]
    if code in _SGR_OFF:
        return fg, bg, flags & ~_SGR_OFF[code]
    if 30 <= code <= 37 or 90 <= code <= 97:
        return code % 10 + (8 if code >= 90 else 0), bg, flags
    if 40 <= code <= 47 or 100 <= code <= 107:
        return fg, code % 10 + (8 if code >= 100 else 0), flags
    if code == 39:
        return None, bg, flags
    if code == 49:
        return fg, None, flags
    return pen


class TerminalScreen:
    """The grid a child process draws on: feed it the child's output, read `lines()`, `cursor`, `title`.

        screen = TerminalScreen(80, 24)
        reply = screen.feed(b"\\x1b[1;31mhi\\x1b[6n")     # bytes to send back to the child (here the cursor report)
        screen.lines()[0] == "hi"; screen.cursor == (2, 0)

    Mutable on purpose (a terminal receives a lot of data); `TerminalState` wraps it immutably.
    """

    def __init__(self, cols: int = 80, rows: int = 24, scrollback: int = SCROLLBACK) -> None:
        self.cols, self.rows = max(1, cols), max(1, rows)
        self.scrollback: deque[Row] = deque(maxlen=scrollback)
        self.title = ""
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._rest = ""  # start of a sequence whose end comes in the next feed
        self._string: list[str] | None = None  # inside an OSC/DCS/... string: what arrived of it
        self._string_kind = ""
        self.reset()

    def reset(self) -> None:
        """Back to the power-on state (ESC c). The scrollback and the title stay."""
        self.chars, self.pens = self._grid(self.rows)
        self._other: Grid | None = None  # the primary grid while alt is on
        self.alt = False
        self.x = self.y = 0  # x == cols: the next character wraps first
        self.pen = DEFAULT_PEN
        self.top, self.bottom = 0, self.rows - 1  # scroll region
        self._saved = (0, 0, DEFAULT_PEN)
        self.app_cursor = False  # ?1: arrows send ESC O A
        self.autowrap = True  # ?7
        self.cursor_visible = True  # ?25
        self.bracketed_paste = False  # ?2004
        self.mouse = 0  # 1000 clicks, 1002 + drags, 1003 + any motion; 0 off
        self.sgr_mouse = False  # ?1006
        self.charsets = ["B", "B"]  # G0, G1: "0" is DEC line drawing
        self.shift = 0  # SO/SI: which of G0/G1 is in use

    # ------------------------------------------------------------ reading

    @property
    def cursor(self) -> tuple[int, int]:
        return min(self.x, self.cols - 1), self.y

    def lines(self) -> list[str]:
        """The visible screen as plain text, trailing spaces removed (handy in tests)."""
        return ["".join(row).rstrip() for row in self.chars]

    def visible(self, scroll: int = 0) -> list[Row]:
        """Rows to draw, `scroll` lines back into the scrollback (primary screen only)."""
        rows = list(zip(self.chars, self.pens, strict=True))
        scroll = 0 if self.alt else min(scroll, len(self.scrollback))
        if not scroll:
            return rows
        back = list(itertools.islice(self.scrollback, len(self.scrollback) - scroll, None))
        return (back + rows)[: self.rows]

    # ------------------------------------------------------------ feeding

    def feed(self, data: bytes | str) -> bytes:
        """Apply the child's output. Return the bytes the terminal answers (device reports), often b""."""
        text = self._rest + (self._decoder.decode(data) if isinstance(data, bytes) else data)
        self._rest = ""
        out: list[str] = []
        i, n = 0, len(text)
        while i < n:
            if self._string is not None:
                i = self._in_string(text, i)
                continue
            m = _TEXT.match(text, i)
            if m:
                self._print(m.group())
                i = m.end()
            elif text[i] == "\x1b":
                j = self._escape(text, i, out)
                if j >= 0:
                    i = j
                elif n - i <= MAX_STRING:  # split across reads: wait for the rest
                    self._rest = text[i:]
                    break
                else:  # an endless "sequence": drop its ESC and go on
                    i += 1
            else:
                self._control(text[i])
                i += 1
        return "".join(out).encode()

    def _in_string(self, text: str, i: int) -> int:
        """Inside OSC/DCS/...: keep the payload up to BEL or ESC \\ (an ESC + anything else ends it too)."""
        m = _STRING_END.search(text, i)
        chunk = text[i : m.start() if m else len(text)]
        string = self._string if self._string is not None else []
        if sum(map(len, string)) < MAX_STRING:
            string.append(chunk)
        if m is None:
            return len(text)
        if m.group() == "\x1b" and m.end() == len(text):  # maybe the start of ST: decide on the next feed
            self._rest = "\x1b"
            return len(text)
        self._string = None
        if self._string_kind == "]":
            self._osc("".join(string))
        if m.group() == "\x07" or text[m.end()] == "\\":
            return m.end() + (m.group() == "\x1b")
        return m.start()  # ESC followed by something else: a new sequence starts there

    def _osc(self, payload: str) -> None:
        code, _, value = payload.partition(";")
        if code in ("0", "2"):
            self.title = "".join(ch for ch in value if ch.isprintable())[:MAX_STRING]

    def _escape(self, text: str, i: int, out: list[str]) -> int:
        """Handle the sequence at text[i] (an ESC). Return where the next one starts, or -1 if incomplete."""
        n = len(text)
        if i + 1 >= n:
            return -1
        c = text[i + 1]
        if c == "[":
            m = _CSI.match(text, i)
            if m:
                self._csi(m[1], m[2], m[3], out)
                return m.end()
            part = _CSI_START.match(text, i)
            end = part.end() if part else i + 2
            return -1 if end == n else end  # malformed: drop it and go on from the odd character
        if c in _STRINGS:
            self._string, self._string_kind = [], c
            return i + 2
        if " " <= c <= "/":  # ESC ( 0 and friends: one intermediate, one final
            if i + 2 >= n:
                return -1
            if c in "()":
                self.charsets[c == ")"] = text[i + 2]
            return i + 3
        self._esc(c)
        return i + 2 if c >= " " else i + 1

    def _esc(self, c: str) -> None:
        match c:
            case "7":
                self._saved = (self.x, self.y, self.pen)
            case "8":
                self._restore()
            case "D":
                self._linefeed()
            case "E":
                self.x = 0
                self._linefeed()
            case "M":
                self._reverse_index()
            case "c":
                self.reset()

    def _control(self, c: str) -> None:
        match c:
            case "\r":
                self.x = 0
            case "\n" | "\x0b" | "\x0c":
                self._linefeed()
            case "\b":
                self.x = max(0, min(self.x, self.cols - 1) - 1)
            case "\t":
                self.x = min(self.cols - 1, (min(self.x, self.cols - 1) // TAB_WIDTH + 1) * TAB_WIDTH)
            case "\x0e":
                self.shift = 1
            case "\x0f":
                self.shift = 0

    # ------------------------------------------------------------ text

    def _print(self, s: str) -> None:
        if self.charsets[self.shift] == "0":
            s = s.translate(_DEC_GRAPHICS)
        if s.isascii():
            self._print_ascii(s)
            return
        for ch, w in clusters(s):
            self._put(ch, w)

    def _wrap(self) -> None:
        self.x = 0
        self._linefeed()

    def _print_ascii(self, s: str) -> None:
        i, cols = 0, self.cols
        while i < len(s):
            if self.x >= cols:
                if not self.autowrap:  # without autowrap the last column keeps being overwritten
                    self.x = cols - 1
                    s, i = s[-1], 0
                else:
                    self._wrap()
            n = min(len(s) - i, cols - self.x)
            row, x = self.chars[self.y], self.x
            _unsplit(row, x, x + n)
            row[x : x + n] = s[i : i + n]
            self.pens[self.y][x : x + n] = [self.pen] * n
            self.x += n
            i += n

    def _put(self, ch: str, w: int) -> None:
        if w > self.cols:
            return
        if self.x + w > self.cols:
            if not self.autowrap:
                self.x = self.cols - w
            else:
                if self.x < self.cols:  # a wide character does not fit in the last column: it goes below
                    self._erase(self.y, self.x, self.cols)
                self._wrap()
        row, pens, x = self.chars[self.y], self.pens[self.y], self.x
        _unsplit(row, x, x + w)
        row[x], pens[x] = ch, self.pen
        if w == 2:
            row[x + 1], pens[x + 1] = CONT, self.pen
        self.x += w

    # ------------------------------------------------------------ grid operations

    def _blank_pen(self) -> Pen:
        return (None, self.pen[1], 0) if self.pen[1] is not None else DEFAULT_PEN  # erase keeps the background

    def _grid(self, rows: int) -> Grid:
        return [[" "] * self.cols for _ in range(rows)], [[DEFAULT_PEN] * self.cols for _ in range(rows)]

    def _blank_row(self) -> Row:
        return [" "] * self.cols, [self._blank_pen()] * self.cols

    def _erase(self, y: int, a: int, b: int) -> None:
        a, b = max(0, a), min(self.cols, b)
        if a >= b:
            return
        row = self.chars[y]
        _unsplit(row, a, b)
        row[a:b] = [" "] * (b - a)
        self.pens[y][a:b] = [self._blank_pen()] * (b - a)

    def _linefeed(self) -> None:
        if self.y == self.bottom:
            self._scroll_up(1, self.top)
        elif self.y < self.rows - 1:
            self.y += 1

    def _reverse_index(self) -> None:
        if self.y == self.top:
            self._scroll_down(1, self.top)
        elif self.y > 0:
            self.y -= 1

    def _scroll_up(self, n: int, top: int, save: bool = True) -> None:
        """Lines top..bottom move up n; the ones leaving the top of the screen go to the scrollback."""
        for _ in range(min(n, self.bottom - top + 1)):
            row = self.chars.pop(top), self.pens.pop(top)
            if save and top == 0 and not self.alt:
                self.scrollback.append(row)
            chars, pens = self._blank_row()
            self.chars.insert(self.bottom, chars)
            self.pens.insert(self.bottom, pens)

    def _scroll_down(self, n: int, top: int) -> None:
        for _ in range(min(n, self.bottom - top + 1)):
            self.chars.pop(self.bottom)
            self.pens.pop(self.bottom)
            chars, pens = self._blank_row()
            self.chars.insert(top, chars)
            self.pens.insert(top, pens)

    def _restore(self) -> None:
        x, y, self.pen = self._saved
        self.x, self.y = min(x, self.cols - 1), min(y, self.rows - 1)

    def _set_alt(self, on: bool, save_cursor: bool) -> None:
        if on == self.alt:
            return
        if on:
            if save_cursor:
                self._saved = (self.x, self.y, self.pen)
            self._other = (self.chars, self.pens)
            self.chars, self.pens = self._grid(self.rows)
        elif self._other is not None:
            self.chars, self.pens = self._other
            self._other = None
        self.alt = on
        if not on and save_cursor:
            self._restore()

    def resize(self, cols: int, rows: int) -> None:
        """New size. Lines that no longer fit above the cursor go to the scrollback; no reflow."""
        cols, rows = max(1, cols), max(1, rows)
        if (cols, rows) == (self.cols, self.rows):
            return
        extra = max(0, self.y + 1 - rows)
        for _ in range(extra):
            row = self.chars.pop(0), self.pens.pop(0)
            if not self.alt:
                self.scrollback.append(row)
        self.y -= extra
        self.chars, self.pens = _fit(self.chars, self.pens, cols, rows)
        if self._other is not None:
            self._other = _fit(*self._other, cols, rows)
        self.cols, self.rows = cols, rows
        self.top, self.bottom = 0, rows - 1
        self.x, self.y = min(self.x, cols - 1), min(self.y, rows - 1)

    # ------------------------------------------------------------ control sequences

    def _csi(self, params: str, inter: str, final: str, out: list[str]) -> None:
        private = params[:1] if params[:1] in ("<", "=", ">", "?") else ""
        params = params[len(private) :]
        if inter:  # DECSCUSR (" q"), soft reset ("!p")...: ignored
            return
        args = [_int(p.split(":")[0]) for p in params.split(";")] if params else []
        if private == "?":
            if final in "hl":
                self._modes(args, final == "h")
        elif private:
            if private == ">" and final == "c":
                out.append("\x1b[>0;0;0c")
        elif final == "m":
            self._sgr(params)
        elif final in _CSI_HANDLERS:
            _CSI_HANDLERS[final](self, args, out)

    def _modes(self, args: list[int], on: bool) -> None:
        for a in args:
            if a == 1:
                self.app_cursor = on
            elif a == 7:
                self.autowrap = on
            elif a == 25:
                self.cursor_visible = on
            elif a == 2004:
                self.bracketed_paste = on
            elif a in (1000, 1002, 1003):
                self.mouse = a if on else 0
            elif a == 1006:
                self.sgr_mouse = on
            elif a in (47, 1047, 1049):
                self._set_alt(on, save_cursor=a == 1049)

    def _sgr(self, params: str) -> None:
        parts = params.split(";") if params else ["0"]
        pen, i = self.pen, 0
        while i < len(parts):
            sub = parts[i].split(":")
            code = _int(sub[0])
            if code in (38, 48, 58):
                color, i = _extended(parts, i)
                if color is not None and code != 58:  # 58: underline color, not drawn
                    pen = (color, pen[1], pen[2]) if code == 38 else (pen[0], color, pen[2])
                continue
            pen = _sgr_simple(code, sub, pen)
            i += 1
        self.pen = pen

    # CSI handlers (args: the numeric parameters; `_n` reads one with its default)

    def _up(self, args: list[int], out: list[str]) -> None:
        limit = self.top if self.y >= self.top else 0
        self.y = max(limit, self.y - _n(args))

    def _down(self, args: list[int], out: list[str]) -> None:
        limit = self.bottom if self.y <= self.bottom else self.rows - 1
        self.y = min(limit, self.y + _n(args))

    def _right(self, args: list[int], out: list[str]) -> None:
        self.x = min(self.cols - 1, min(self.x, self.cols - 1) + _n(args))

    def _left(self, args: list[int], out: list[str]) -> None:
        self.x = max(0, min(self.x, self.cols - 1) - _n(args))

    def _next_line(self, args: list[int], out: list[str]) -> None:
        self._down(args, out)
        self.x = 0

    def _prev_line(self, args: list[int], out: list[str]) -> None:
        self._up(args, out)
        self.x = 0

    def _column(self, args: list[int], out: list[str]) -> None:
        self.x = clamp(_n(args) - 1, 0, self.cols - 1)

    def _line(self, args: list[int], out: list[str]) -> None:
        self.y = clamp(_n(args) - 1, 0, self.rows - 1)

    def _goto(self, args: list[int], out: list[str]) -> None:
        self.y = clamp(_n(args) - 1, 0, self.rows - 1)
        self.x = clamp(_n(args, 1) - 1, 0, self.cols - 1)

    def _erase_display(self, args: list[int], out: list[str]) -> None:
        mode = _n(args, 0, 0)
        if mode == 0:
            self._erase(self.y, self.x, self.cols)
            below = range(self.y + 1, self.rows)
        elif mode == 1:
            self._erase(self.y, 0, self.x + 1)
            below = range(self.y)
        else:
            below = range(self.rows)
        for y in below:
            self._erase(y, 0, self.cols)
        if mode == 3:
            self.scrollback.clear()

    def _erase_line(self, args: list[int], out: list[str]) -> None:
        a, b = {0: (self.x, self.cols), 1: (0, self.x + 1)}.get(_n(args, 0, 0), (0, self.cols))
        self._erase(self.y, a, b)

    def _erase_chars(self, args: list[int], out: list[str]) -> None:
        x = min(self.x, self.cols - 1)
        self._erase(self.y, x, x + _n(args))

    def _insert_chars(self, args: list[int], out: list[str]) -> None:
        x, n = min(self.x, self.cols - 1), min(_n(args), self.cols)
        row, pens = self.chars[self.y], self.pens[self.y]
        _unsplit(row, x, x)
        row[x:x] = [" "] * n
        pens[x:x] = [self._blank_pen()] * n
        del row[self.cols :], pens[self.cols :]
        _unsplit(row, self.cols, self.cols)

    def _delete_chars(self, args: list[int], out: list[str]) -> None:
        x, n = min(self.x, self.cols - 1), min(_n(args), self.cols)
        row, pens = self.chars[self.y], self.pens[self.y]
        _unsplit(row, x, x + n)
        del row[x : x + n], pens[x : x + n]
        row.extend([" "] * (self.cols - len(row)))
        pens.extend([self._blank_pen()] * (self.cols - len(pens)))

    def _insert_lines(self, args: list[int], out: list[str]) -> None:
        if self.top <= self.y <= self.bottom:
            self._scroll_down(_n(args), self.y)
            self.x = 0

    def _delete_lines(self, args: list[int], out: list[str]) -> None:
        if self.top <= self.y <= self.bottom:
            self._scroll_up(_n(args), self.y, save=False)
            self.x = 0

    def _scroll_up_cmd(self, args: list[int], out: list[str]) -> None:
        self._scroll_up(_n(args), self.top)

    def _scroll_down_cmd(self, args: list[int], out: list[str]) -> None:
        self._scroll_down(_n(args), self.top)

    def _region(self, args: list[int], out: list[str]) -> None:
        top, bottom = _n(args) - 1, min(_n(args, 1, self.rows), self.rows) - 1
        if top < bottom:
            self.top, self.bottom = top, bottom
            self.x = self.y = 0

    def _save(self, args: list[int], out: list[str]) -> None:
        self._saved = (self.x, self.y, self.pen)

    def _restore_cmd(self, args: list[int], out: list[str]) -> None:
        self._restore()

    def _report(self, args: list[int], out: list[str]) -> None:
        code = _n(args, 0, 0)
        if code == 6:
            out.append(f"\x1b[{self.y + 1};{min(self.x, self.cols - 1) + 1}R")
        elif code == 5:
            out.append("\x1b[0n")

    def _attributes(self, args: list[int], out: list[str]) -> None:
        if _n(args, 0, 0) == 0:
            out.append("\x1b[?1;2c")  # "VT100 with advanced video"


def _n(args: list[int], i: int = 0, default: int = 1) -> int:
    """Parameter i, or `default` when it is missing or 0."""
    return (args[i] if i < len(args) else 0) or default


def _unsplit(row: list[str], a: int, b: int) -> None:
    """Writing over cells a..b-1: blank the other half of a wide character cut at either edge."""
    if 0 < a < len(row) and row[a] == CONT:
        row[a - 1] = " "
    if b < len(row) and row[b] == CONT:
        row[b] = " "


def _fit(chars: list[list[str]], pens: list[list[Pen]], cols: int, rows: int) -> Grid:
    """The grid cut or padded to cols x rows (rows go or come at the bottom)."""
    out_chars: list[list[str]] = []
    out_pens: list[list[Pen]] = []
    for row, pen in zip(chars[:rows], pens[:rows], strict=True):
        cut = row[: cols - 1] + [" "] if len(row) > cols and row[cols] == CONT else row[:cols]
        out_chars.append(cut + [" "] * (cols - len(cut)))
        out_pens.append(pen[:cols] + [DEFAULT_PEN] * (cols - len(pen)))
    for _ in range(rows - len(out_chars)):
        out_chars.append([" "] * cols)
        out_pens.append([DEFAULT_PEN] * cols)
    return out_chars, out_pens


_CSI_HANDLERS = {
    "A": TerminalScreen._up, "B": TerminalScreen._down, "C": TerminalScreen._right, "D": TerminalScreen._left,
    "E": TerminalScreen._next_line, "F": TerminalScreen._prev_line, "G": TerminalScreen._column,
    "`": TerminalScreen._column, "d": TerminalScreen._line, "H": TerminalScreen._goto, "f": TerminalScreen._goto,
    "J": TerminalScreen._erase_display, "K": TerminalScreen._erase_line, "X": TerminalScreen._erase_chars,
    "@": TerminalScreen._insert_chars, "P": TerminalScreen._delete_chars, "L": TerminalScreen._insert_lines,
    "M": TerminalScreen._delete_lines, "S": TerminalScreen._scroll_up_cmd, "T": TerminalScreen._scroll_down_cmd,
    "r": TerminalScreen._region, "s": TerminalScreen._save, "u": TerminalScreen._restore_cmd,
    "n": TerminalScreen._report, "c": TerminalScreen._attributes,
}
