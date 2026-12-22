"""A child process on a Windows pseudo-console (ConPTY, Windows 10 1809+), through ctypes only.

`WindowsPty` has the surface of the POSIX process in `tuitela.core.pty`, which exports the one of this system as
`PtyProcess`. Windows has no descriptor an event loop can wait on for a pipe, so three daemon threads do the
blocking calls, and each closes the handle it uses:

- the reader reads the output pipe until it breaks, and hands each chunk to `read`;
- the writer sends what `write` queued, so a console that is slow to read never blocks the event loop;
- the waiter waits for the child, keeps its exit code and closes the console. The console outlives the child:
  the output pipe breaks (and `read` returns None) only once the console is closed.

The declarations use fixed-width types, not `ctypes.wintypes` (whose DWORD has 8 bytes on Linux), so the tests check
the layout of the structures on any system.
"""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import os
import queue
import subprocess
import threading
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import Any

from .state import clamp

if os.name == "nt":
    from ctypes import WinDLL, WinError, get_last_error  # type: ignore[attr-defined]  # Windows only

SUPPORTED = os.name == "nt" and hasattr(WinDLL("kernel32"), "CreatePseudoConsole")

READ_SIZE = 4096  # small, as a POSIX pty reads: a flood of output leaves the event loop time for the rest
READ_AHEAD = 4  # chunks read before the app takes them; then the child waits, as with a full POSIX pty
HANGUP_GRACE = 0.5  # seconds a child gets to exit after its console closed before TerminateProcess
KILL_WAIT = 2.0  # seconds to wait for a terminated child: Windows ends it in the background
KILLED = 1  # exit code of a terminated child
MAX_SIDE = 32767  # a COORD holds signed 16-bit numbers

BOOL, WORD, DWORD, HRESULT = ctypes.c_int32, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_int32
HANDLE = LPVOID = ctypes.c_void_p
LPWSTR, SIZE_T = ctypes.c_wchar_p, ctypes.c_size_t

EXTENDED_STARTUPINFO_PRESENT = 0x00080000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
STARTF_USESTDHANDLES = 0x00000100
PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x00020016
WAIT_TIMEOUT = 0x00000102
INFINITE = 0xFFFFFFFF


class Coord(ctypes.Structure):
    """COORD"""

    _fields_ = (("X", ctypes.c_int16), ("Y", ctypes.c_int16))


class StartupInfo(ctypes.Structure):
    """STARTUPINFOW"""

    _fields_ = (
        ("cb", DWORD), ("lpReserved", LPWSTR), ("lpDesktop", LPWSTR), ("lpTitle", LPWSTR),
        ("dwX", DWORD), ("dwY", DWORD), ("dwXSize", DWORD), ("dwYSize", DWORD),
        ("dwXCountChars", DWORD), ("dwYCountChars", DWORD), ("dwFillAttribute", DWORD), ("dwFlags", DWORD),
        ("wShowWindow", WORD), ("cbReserved2", WORD), ("lpReserved2", LPVOID),
        ("hStdInput", HANDLE), ("hStdOutput", HANDLE), ("hStdError", HANDLE),
    )


class StartupInfoEx(ctypes.Structure):
    """STARTUPINFOEXW"""

    _fields_ = (("StartupInfo", StartupInfo), ("lpAttributeList", LPVOID))


class ProcessInformation(ctypes.Structure):
    """PROCESS_INFORMATION"""

    _fields_ = (("hProcess", HANDLE), ("hThread", HANDLE), ("dwProcessId", DWORD), ("dwThreadId", DWORD))


_SIGNATURES: dict[str, tuple[Any, ...]] = {  # name: (restype, *argtypes)
    "CreatePipe": (BOOL, ctypes.POINTER(HANDLE), ctypes.POINTER(HANDLE), LPVOID, DWORD),
    "ReadFile": (BOOL, HANDLE, LPVOID, DWORD, ctypes.POINTER(DWORD), LPVOID),
    "WriteFile": (BOOL, HANDLE, LPVOID, DWORD, ctypes.POINTER(DWORD), LPVOID),
    "CloseHandle": (BOOL, HANDLE),
    "CreatePseudoConsole": (HRESULT, Coord, HANDLE, HANDLE, DWORD, ctypes.POINTER(HANDLE)),
    "ResizePseudoConsole": (HRESULT, HANDLE, Coord),
    "ClosePseudoConsole": (None, HANDLE),
    "InitializeProcThreadAttributeList": (BOOL, LPVOID, DWORD, DWORD, ctypes.POINTER(SIZE_T)),
    "UpdateProcThreadAttribute": (BOOL, LPVOID, DWORD, SIZE_T, LPVOID, SIZE_T, LPVOID, LPVOID),
    "DeleteProcThreadAttributeList": (None, LPVOID),
    "CreateProcessW": (BOOL, LPWSTR, LPWSTR, LPVOID, LPVOID, BOOL, DWORD, LPVOID, LPWSTR,
                       ctypes.POINTER(StartupInfoEx), ctypes.POINTER(ProcessInformation)),
    "WaitForSingleObject": (DWORD, HANDLE, DWORD),
    "GetExitCodeProcess": (BOOL, HANDLE, ctypes.POINTER(DWORD)),
    "TerminateProcess": (BOOL, HANDLE, DWORD),
}


# ---------------------------------------------------------------- what the calls take (pure)


def _text(value: str) -> str:
    """`value`, refused when it has a NUL: Windows would silently stop reading there."""
    if "\0" in value:
        raise ValueError("embedded null character")
    return value


def command_line(argv: Sequence[str]) -> str:
    """The argv list quoted into the one string a Windows program gets."""
    return _text(subprocess.list2cmdline(argv))


def environment_block(env: Mapping[str, str] | None) -> bytes | None:
    """`env` as CreateProcessW takes it: UTF-16 "name=value" strings sorted by name, each ended by a NUL, and one
    more NUL at the end. None inherits ours."""
    if env is None:
        return None
    if any(not name or "=" in name[1:] for name in env):  # "=C:" is a real name: the current folder of a drive
        raise ValueError("illegal environment variable name")
    lines = [_text(f"{name}={env[name]}") + "\0" for name in sorted(env, key=str.upper)]
    return ("".join(lines) or "\0").encode("utf-16-le", "surrogatepass") + b"\0\0"


def coord(cols: int, rows: int) -> Coord:
    return Coord(clamp(cols, 1, MAX_SIDE), clamp(rows, 1, MAX_SIDE))


# ---------------------------------------------------------------- calls


def _kernel32() -> Any:
    """kernel32 with declared types: without them ctypes truncates 64-bit handles to `int`."""
    k = WinDLL("kernel32", use_last_error=True)
    for name, (restype, *argtypes) in _SIGNATURES.items():
        function = getattr(k, name)
        function.restype, function.argtypes = restype, argtypes
    return k


def _check(ok: int) -> None:
    """Raise the OSError of the call that just returned `ok`, when that is FALSE."""
    if not ok:
        raise WinError(get_last_error())


def _check_result(result: int) -> None:
    """The same for the calls that return an HRESULT (negative: the error itself)."""
    if result < 0:
        raise WinError(result)


def _pipe(k: Any) -> tuple[int, int]:
    """A pipe as (read end, write end). No child inherits them: the console gets its own copies."""
    read_end, write_end = HANDLE(), HANDLE()
    _check(k.CreatePipe(ctypes.byref(read_end), ctypes.byref(write_end), None, 0))
    return read_end.value or 0, write_end.value or 0


def _open_console(k: Any, size: tuple[int, int]) -> tuple[int, int, int]:
    """A new pseudo-console as (console, the pipe end that writes its input, the one that reads its output)."""
    ends: list[int] = []
    console = HANDLE()
    try:
        ends += _pipe(k)
        ends += _pipe(k)
        child_in, our_in, our_out, child_out = ends
        _check_result(k.CreatePseudoConsole(coord(*size), child_in, child_out, 0, ctypes.byref(console)))
    except BaseException:
        for end in ends:
            k.CloseHandle(end)
        raise
    # the console has copies of its two ends; ours would keep the output pipe from ever breaking
    _check(k.CloseHandle(child_in))
    _check(k.CloseHandle(child_out))
    return console.value or 0, our_in, our_out


@contextlib.contextmanager
def _attributes(k: Any, console: int):
    """The attribute list that makes CreateProcessW attach the child to `console`."""
    size = SIZE_T()
    k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))  # fails on purpose: it tells the size
    attributes = ctypes.create_string_buffer(size.value)
    _check(k.InitializeProcThreadAttributeList(attributes, 1, 0, ctypes.byref(size)))
    try:
        # the value of this attribute is the console handle itself, not a pointer to it
        _check(k.UpdateProcThreadAttribute(attributes, 0, PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE, console,
                                           ctypes.sizeof(HANDLE), None, None))
        yield attributes
    finally:
        k.DeleteProcThreadAttributeList(attributes)


def _create_process(k: Any, console: int, line: str, env: bytes | None, cwd: str | None) -> tuple[int, int]:
    """Start `line` on `console`; (process handle, pid)."""
    info, child = StartupInfoEx(), ProcessInformation()
    info.StartupInfo.cb = ctypes.sizeof(info)
    # null standard handles, on purpose: without the flag a child of a program whose output is redirected (a test
    # run, a service) would write there instead of to its console
    info.StartupInfo.dwFlags = STARTF_USESTDHANDLES
    with _attributes(k, console) as attributes:
        info.lpAttributeList = ctypes.addressof(attributes)
        _check(k.CreateProcessW(
            None, ctypes.create_unicode_buffer(line),  # a buffer: CreateProcessW writes to it
            None, None, False, EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT, env, cwd,
            ctypes.byref(info), ctypes.byref(child)))
    _check(k.CloseHandle(child.hThread))
    return child.hProcess, child.dwProcessId


# ---------------------------------------------------------------- process


class WindowsPty:
    """One child process attached to a pseudo-console. Mutable: the terminal state holds it."""

    fd: int | None = None  # always: there is no descriptor to wait on, `watch` says when to read
    pending = False  # always: the writer thread sends the input, nothing waits for `flush`

    def __init__(self) -> None:
        self.pid: int | None = None
        self.returncode: int | None = None  # exit code once the child ended (KILLED when `close` had to end it)
        self._k32: Any = None
        self._lock = threading.Lock()  # the two handles below: a thread closes them while the app may use them
        self._console: int | None = None
        self._process: int | None = None
        self._ended = threading.Event()
        self._closed = False
        self._output: queue.Queue[bytes | None] = queue.Queue(READ_AHEAD)  # None: the output pipe broke
        self._eof = False  # `read` got to that None
        self._input: queue.SimpleQueue[bytes | None] = queue.SimpleQueue()  # None: the writer ends
        self._notify: Callable[[], object] | None = None

    def __deepcopy__(self, memo: dict) -> WindowsPty:
        """A `Model` copies its defaults for each instance: a process not started yet copies as a new one (its
        lock and queues cannot be copied)."""
        if self.started:
            raise TypeError("a started PtyProcess cannot be copied")
        return type(self)()

    @property
    def started(self) -> bool:
        return self.pid is not None

    @property
    def running(self) -> bool:
        return self.started and not self._closed and self.returncode is None

    def spawn(self, argv: Sequence[str], *, env: Mapping[str, str] | None = None, cwd: str | None = None,
              size: tuple[int, int] = (80, 24)) -> None:
        if not SUPPORTED:
            raise OSError("pseudo-terminals need Windows 10 1809 or newer")
        if self.started:
            raise RuntimeError("PtyProcess.spawn: this process was already started")
        if not argv:
            raise ValueError("PtyProcess.spawn: argv is empty")
        line, block = command_line(argv), environment_block(env)
        folder = None if cwd is None else _text(cwd)
        k = self._k32 = _kernel32()
        console, our_in, our_out = _open_console(k, size)
        try:
            process, pid = _create_process(k, console, line, block, folder)
        except BaseException:
            k.CloseHandle(our_out)  # first: closing the console may wait for its output to be read
            k.CloseHandle(our_in)
            k.ClosePseudoConsole(console)
            raise
        self._console, self._process, self.pid = console, process, pid
        for target, handle in ((self._read_output, our_out), (self._write_input, our_in), (self._wait, process)):
            threading.Thread(target=target, args=(handle,), daemon=True).start()

    # ------------------------------------------------------------ threads

    def _read_output(self, pipe: int) -> None:
        k, buf, n = self._k32, ctypes.create_string_buffer(READ_SIZE), DWORD()
        while k.ReadFile(pipe, buf, READ_SIZE, ctypes.byref(n), None):  # fails once the console closed its end
            if n.value and not self._closed:  # closed: keep draining, or the console could not end
                self._deliver(ctypes.string_at(buf, n.value))
        self._deliver(None)
        self._input.put(None)  # only now: a console whose input breaks first may drop its last output
        _check(k.CloseHandle(pipe))

    def _deliver(self, data: bytes | None) -> None:
        self._output.put(data)
        notify = self._notify
        if notify is not None:
            with contextlib.suppress(RuntimeError):  # the loop is already closed
                notify()

    def _write_input(self, pipe: int) -> None:
        k, n = self._k32, DWORD()
        while (data := self._input.get()) is not None:
            if not k.WriteFile(pipe, data, len(data), ctypes.byref(n), None):
                break  # the console is gone: drop its input
        _check(k.CloseHandle(pipe))

    def _wait(self, process: int) -> None:
        k, code = self._k32, DWORD()
        k.WaitForSingleObject(process, INFINITE)
        with self._lock:
            self._process = None
            _check(k.GetExitCodeProcess(process, ctypes.byref(code)))
            _check(k.CloseHandle(process))
        self.returncode = code.value
        self._ended.set()
        self._close_console()

    def _close_console(self) -> None:
        """Close the console once. Up to Windows 11 23H2 this waits for the programs on it to end and for its
        output to be read, so it never runs on the event loop's thread."""
        with self._lock:
            console, self._console = self._console, None
        if console is not None:
            self._k32.ClosePseudoConsole(console)

    # ------------------------------------------------------------ what the app calls

    def watch(self, loop: asyncio.AbstractEventLoop, on_readable: Callable[[], object]) -> None:
        """Call `on_readable` on `loop` each time there is something to `read` (the end included)."""
        self._notify = partial(loop.call_soon_threadsafe, on_readable)
        for _ in range(self._output.qsize()):  # what arrived before; one call too many only reads b""
            loop.call_soon(on_readable)

    def unwatch(self) -> None:
        self._notify = None

    def read(self) -> bytes | None:
        """What the child wrote so far, b"" when nothing arrived, None when its console closed."""
        if self._eof or self._closed or not self.started:
            return None
        try:
            data = self._output.get_nowait()
        except queue.Empty:
            return b""
        self._eof = data is None
        return data

    def write(self, data: bytes) -> None:
        """Send input to the child, in the background."""
        if data and self.running:
            self._input.put(data)

    def flush(self) -> None:
        """Nothing to do: see `pending`."""

    def resize(self, cols: int, rows: int) -> None:
        with self._lock:
            if self._console is None:
                return
            result = self._k32.ResizePseudoConsole(self._console, coord(cols, rows))
            if self._process is None or self._k32.WaitForSingleObject(self._process, 0) != WAIT_TIMEOUT:
                return  # the child just ended, and maybe its console with it: no size to change
        _check_result(result)

    def hangup(self) -> None:
        """Ask the child to end, as a closed terminal window does (CTRL_CLOSE_EVENT to the programs on it)."""
        if self._console is not None:
            threading.Thread(target=self._close_console, daemon=True).start()

    def close(self) -> None:
        """Stop the child (hang up, then TerminateProcess after a grace period). The threads close the handles."""
        if not self.started or self._closed:
            return
        self._closed = True
        with contextlib.suppress(queue.Empty):  # make room: the reader may be waiting for it
            while True:
                self._output.get_nowait()
        self.hangup()
        if self._ended.wait(HANGUP_GRACE):
            return
        with self._lock:
            if self._process is not None:
                self._k32.TerminateProcess(self._process, KILLED)  # fails only when the child is already ending
        self._ended.wait(KILL_WAIT)
