"""Terminal drivers: raw mode, alternate screen, mouse and input reading.

`open_terminal()` picks the driver for the system. Both deliver bytes in VT format
(the same one KeyParser understands), so the rest of the lib does not change per platform.
"""

from __future__ import annotations

import asyncio
import codecs
import os
import subprocess
import sys
import threading
from collections.abc import Callable

if os.name == "nt":
    import ctypes
    from ctypes import wintypes
else:
    import signal
    import termios
    import tty

OnData = Callable[[bytes], None]
OnResize = Callable[[int, int], None]

NOT_FOUND = 127  # return code of a program that could not start (as in a shell)
_MOUSE_ON = "\x1b[?1000h\x1b[?1002h\x1b[?1006h"
_MOUSE_OFF = "\x1b[?1006l\x1b[?1002l\x1b[?1000l"
_HOVER_ON, _HOVER_OFF = "\x1b[?1003h", "\x1b[?1003l"
FOCUS_ON, FOCUS_OFF = "\x1b[?1004h", "\x1b[?1004l"
# kitty keyboard protocol, "disambiguate escape codes" level; the flag stacks are per screen,
# so it is pushed after entering the alternate screen and popped before leaving it
KITTY_KEYS_ON, KITTY_KEYS_OFF = "\x1b[>1u", "\x1b[<u"


class _Base:
    can_suspend = False  # ctrl+z can stop the process (POSIX job control)

    def __init__(self, alt_screen: bool = True, mouse: bool = False, hover: bool = False, *,
                 inline: bool = False, focus: bool = False, kitty_keys: bool = False) -> None:
        self.fd_out = sys.stdout.fileno()
        self.alt_screen = alt_screen and not inline
        self.mouse = mouse
        self.hover = hover
        self.inline = inline  # draws below the prompt: no alternate screen, the screen is not cleared
        self.focus = focus
        self.kitty_keys = kitty_keys

    def _enter_seq(self) -> str:
        seq = "\x1b[?1049h" if self.alt_screen else ""
        seq += "\x1b[?25l\x1b[?2004h"  # hide the cursor; enable bracketed paste
        if self.mouse:
            seq += _MOUSE_ON + (_HOVER_ON if self.hover else "")
        if self.focus:
            seq += FOCUS_ON
        if self.kitty_keys:
            seq += KITTY_KEYS_ON
        return seq if self.inline else seq + "\x1b[2J"

    def _exit_seq(self) -> str:
        seq = KITTY_KEYS_OFF if self.kitty_keys else ""
        if self.focus:
            seq += FOCUS_OFF
        if self.mouse:
            seq += (_HOVER_OFF if self.hover else "") + _MOUSE_OFF
        seq += "\x1b[?2004l\x1b[0m\x1b[?25h"
        if self.alt_screen:
            seq += "\x1b[?1049l"
        return seq

    def suspend(self) -> None:
        """Give the terminal back and stop the process until it is resumed (ctrl+z); see `can_suspend`."""

    def run_program(self, argv: tuple[str, ...]) -> int:
        """Give the terminal back, run `argv` in the foreground until it ends, take the terminal again. The
        return code; 127 when the program was not found. Blocks the event loop: nothing reads the keys meanwhile.
        shortcut: on Windows the input thread keeps reading while the program runs; stop it if that steals keys."""
        try:
            self.write(self._exit_seq())
        finally:
            self._restore()
        try:
            return subprocess.run(argv, check=False).returncode  # noqa: S603 - argv list from the app, no shell
        except OSError:
            return NOT_FOUND
        finally:
            self._take_back()

    def _restore(self) -> None:
        """Give the terminal its saved modes back."""

    def _take_back(self) -> None:
        """Raw mode and the app's screen again, after `run_program`."""
        self.write(self._enter_seq())

    def size(self) -> tuple[int, int]:
        try:
            s = os.get_terminal_size(self.fd_out)
            return s.columns, s.lines
        except OSError:
            return 80, 24

    def write(self, s: str) -> None:
        data = s.encode("utf-8")
        while data:
            try:
                n = os.write(self.fd_out, data)
            except BlockingIOError:
                continue
            data = data[n:]


class PosixTerminal(_Base):
    """Linux and macOS (termios)."""

    can_suspend = True

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fd_in = sys.stdin.fileno()
        self._saved: list | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def __enter__(self) -> PosixTerminal:
        if not os.isatty(self.fd_in):
            raise RuntimeError("tuitela needs an interactive terminal (stdin is not a TTY)")
        self._saved = termios.tcgetattr(self.fd_in)
        try:
            self._raw()
            self.write(self._enter_seq())
        except BaseException:
            self._restore()  # `with` does not call __exit__ if __enter__ fails
            raise
        return self

    def __exit__(self, *exc: object) -> None:
        try:
            self.write(self._exit_seq())
        finally:
            self._restore()

    def _raw(self) -> None:
        tty.setraw(self.fd_in)
        os.set_blocking(self.fd_in, False)

    def _restore(self) -> None:
        os.set_blocking(self.fd_in, True)
        if self._saved is not None:
            termios.tcsetattr(self.fd_in, termios.TCSADRAIN, self._saved)

    def _take_back(self) -> None:
        self._raw()
        self.write(self._enter_seq())

    def suspend(self) -> None:
        """Restore the terminal, stop with SIGTSTP (like ctrl+z in a cooked terminal), then take it back."""
        try:
            self.write(self._exit_seq())
        finally:
            self._restore()
        os.kill(os.getpid(), signal.SIGTSTP)  # returns once the shell resumes the process (fg sends SIGCONT)
        self._raw()
        self.write(self._enter_seq())

    def attach(self, loop: asyncio.AbstractEventLoop, on_data: OnData, on_resize: OnResize) -> None:
        def read() -> None:
            try:
                data = os.read(self.fd_in, 4096)
            except (BlockingIOError, InterruptedError):
                return
            on_data(data)

        self._loop = loop
        loop.add_reader(self.fd_in, read)
        loop.add_signal_handler(signal.SIGWINCH, lambda: on_resize(*self.size()))

    def detach(self) -> None:
        if self._loop is not None:
            self._loop.remove_reader(self.fd_in)
            self._loop.remove_signal_handler(signal.SIGWINCH)


def _kernel32():
    """kernel32 with declared types: without `restype`/`argtypes` ctypes truncates 64-bit HANDLEs to `int`."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]  # Windows only
    handle, dword = wintypes.HANDLE, wintypes.DWORD
    k.GetStdHandle.restype = handle
    k.GetStdHandle.argtypes = [dword]
    k.GetConsoleMode.argtypes = [handle, ctypes.POINTER(dword)]
    k.SetConsoleMode.argtypes = [handle, dword]
    k.WaitForSingleObject.restype = dword
    k.WaitForSingleObject.argtypes = [handle, dword]
    k.ReadConsoleW.argtypes = [handle, ctypes.c_void_p, dword, ctypes.POINTER(dword), ctypes.c_void_p]
    return k


class WindowsTerminal(_Base):
    """Windows 10+ (console with VT sequences). Reads the input in a thread."""

    _ENABLE_VT_INPUT = 0x0200
    _ENABLE_EXTENDED_FLAGS = 0x0080
    _ENABLE_PROCESSED_OUTPUT = 0x0001
    _ENABLE_VT_PROCESSING = 0x0004
    _DISABLE_NEWLINE_AUTO_RETURN = 0x0008
    _STD_INPUT, _STD_OUTPUT = -10 & 0xFFFFFFFF, -11 & 0xFFFFFFFF  # unsigned DWORD
    _UTF8_CP = 65001
    _WAIT_OBJECT_0, _WAIT_TIMEOUT = 0x0, 0x102
    _READ_WAIT_MS = 100  # how often the reader thread checks whether it should stop
    _READ_CHARS = 1024
    _RESIZE_POLL = 0.2

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._k32 = _kernel32()
        self._in = self._k32.GetStdHandle(self._STD_INPUT)
        self._out = self._k32.GetStdHandle(self._STD_OUTPUT)
        self._saved: tuple[int, int, int, int] | None = None
        self._stop = threading.Event()
        self._resize_task: asyncio.Task | None = None

    def _mode(self, handle) -> int:
        mode = wintypes.DWORD()
        if not self._k32.GetConsoleMode(handle, ctypes.byref(mode)):
            raise RuntimeError("tuitela needs an interactive console (GetConsoleMode failed)")
        return mode.value

    def _set_mode(self, handle, mode: int) -> None:
        if not self._k32.SetConsoleMode(handle, mode):
            code = ctypes.get_last_error()  # type: ignore[attr-defined]  # Windows only
            raise RuntimeError(f"SetConsoleMode failed (error {code}): the console must "
                               "support VT sequences (Windows 10 1809 or newer)")

    def __enter__(self) -> WindowsTerminal:
        k = self._k32
        in_mode, out_mode = self._mode(self._in), self._mode(self._out)
        self._saved = (in_mode, out_mode, k.GetConsoleCP(), k.GetConsoleOutputCP())
        try:
            k.SetConsoleCP(self._UTF8_CP)
            k.SetConsoleOutputCP(self._UTF8_CP)
            # no echo, no line mode, no quick edit, ctrl+c as a key: VT sequences only
            self._set_mode(self._in, self._ENABLE_VT_INPUT | self._ENABLE_EXTENDED_FLAGS)
            self._set_mode(self._out, out_mode | self._ENABLE_PROCESSED_OUTPUT | self._ENABLE_VT_PROCESSING
                           | self._DISABLE_NEWLINE_AUTO_RETURN)
            self.write(self._enter_seq())
        except BaseException:
            self._restore()  # `with` does not call __exit__ if __enter__ fails
            raise
        return self

    def __exit__(self, *exc: object) -> None:
        try:
            self.write(self._exit_seq())
        finally:
            self._restore()

    def _restore(self) -> None:
        if self._saved is None:
            return
        in_mode, out_mode, cp, out_cp = self._saved
        k = self._k32
        k.SetConsoleMode(self._in, in_mode)
        k.SetConsoleMode(self._out, out_mode)
        k.SetConsoleCP(cp)
        k.SetConsoleOutputCP(out_cp)

    def _read_loop(self, loop: asyncio.AbstractEventLoop, on_data: OnData) -> None:
        buf = (ctypes.c_uint16 * self._READ_CHARS)()  # raw UTF-16 units
        n = wintypes.DWORD()
        # ReadConsoleW delivers UTF-16; a surrogate pair (emoji) may arrive split across two reads
        decoder = codecs.getincrementaldecoder("utf-16-le")("replace")
        while not self._stop.is_set():
            waited = self._k32.WaitForSingleObject(self._in, self._READ_WAIT_MS)
            if waited == self._WAIT_TIMEOUT:
                continue
            if waited != self._WAIT_OBJECT_0:
                break
            if not self._k32.ReadConsoleW(self._in, buf, self._READ_CHARS, ctypes.byref(n), None):
                break
            text = decoder.decode(ctypes.string_at(buf, n.value * ctypes.sizeof(ctypes.c_uint16)))
            if not text:
                continue
            try:
                loop.call_soon_threadsafe(on_data, text.encode("utf-8"))
            except RuntimeError:  # the loop is already closed
                break

    async def _watch_size(self, on_resize: OnResize) -> None:
        last = self.size()
        while True:
            await asyncio.sleep(self._RESIZE_POLL)
            now = self.size()
            if now != last:
                last = now
                on_resize(*now)

    def attach(self, loop: asyncio.AbstractEventLoop, on_data: OnData, on_resize: OnResize) -> None:
        self._stop.clear()
        threading.Thread(target=self._read_loop, args=(loop, on_data), daemon=True).start()
        self._resize_task = loop.create_task(self._watch_size(on_resize))

    def detach(self) -> None:
        # the thread waits at most _READ_WAIT_MS and exits; it does not hang in ReadConsoleW stealing the next key
        self._stop.set()
        if self._resize_task is not None:
            self._resize_task.cancel()


class HeadlessTerminal:
    """A terminal that is not there: fixed size, output kept in memory. For automation and tests."""

    can_suspend = True

    def __init__(self, size: tuple[int, int] = (100, 30)) -> None:
        self._size = size
        self.output: list[str] = []
        self.suspended = 0  # times ctrl+z suspended the app (nothing stops: the app just redraws)
        self.programs: list[tuple[str, ...]] = []  # programs `run` asked for (none runs)
        self._on_data: OnData | None = None
        self._on_resize: OnResize | None = None

    def __enter__(self) -> HeadlessTerminal:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def size(self) -> tuple[int, int]:
        return self._size

    def write(self, s: str) -> None:
        self.output.append(s)

    def suspend(self) -> None:
        self.suspended += 1

    def run_program(self, argv: tuple[str, ...]) -> int | None:
        """Nothing runs headless: the program's `on_done` gets None."""
        self.programs.append(argv)
        return None

    def attach(self, loop: asyncio.AbstractEventLoop, on_data: OnData, on_resize: OnResize) -> None:
        self._on_data, self._on_resize = on_data, on_resize

    def detach(self) -> None:
        self._on_data = self._on_resize = None

    def feed(self, data: bytes) -> None:
        """Deliver raw input bytes, as if typed."""
        if self._on_data is not None:
            self._on_data(data)

    def resize(self, width: int, height: int) -> None:
        self._size = (width, height)
        if self._on_resize is not None:
            self._on_resize(width, height)


def open_terminal(alt_screen: bool = True, mouse: bool = False, hover: bool = False,
                  **features: bool) -> PosixTerminal | WindowsTerminal:
    """The terminal driver for this system. `features`: inline, focus, kitty_keys."""
    cls = WindowsTerminal if os.name == "nt" else PosixTerminal
    return cls(alt_screen, mouse, hover, **features)
