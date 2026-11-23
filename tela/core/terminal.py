"""Drivers de terminal: modo raw, tela alternativa, mouse e leitura da entrada.

`open_terminal()` escolhe o driver do sistema. Os dois entregam bytes no formato VT
(o mesmo que o KeyParser entende), então o resto da lib não muda por plataforma.
"""

from __future__ import annotations

import asyncio
import codecs
import os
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

_MOUSE_ON = "\x1b[?1000h\x1b[?1002h\x1b[?1006h"
_MOUSE_OFF = "\x1b[?1006l\x1b[?1002l\x1b[?1000l"
_HOVER_ON, _HOVER_OFF = "\x1b[?1003h", "\x1b[?1003l"


class _Base:
    def __init__(self, alt_screen: bool = True, mouse: bool = False, hover: bool = False) -> None:
        self.fd_out = sys.stdout.fileno()
        self.alt_screen = alt_screen
        self.mouse = mouse
        self.hover = hover

    def _enter_seq(self) -> str:
        seq = "\x1b[?1049h" if self.alt_screen else ""
        seq += "\x1b[?25l\x1b[?2004h"  # esconde o cursor; liga bracketed paste
        if self.mouse:
            seq += _MOUSE_ON + (_HOVER_ON if self.hover else "")
        return seq + "\x1b[2J"

    def _exit_seq(self) -> str:
        seq = ""
        if self.mouse:
            seq += (_HOVER_OFF if self.hover else "") + _MOUSE_OFF
        seq += "\x1b[?2004l\x1b[0m\x1b[?25h"
        if self.alt_screen:
            seq += "\x1b[?1049l"
        return seq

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
    """Linux e macOS (termios)."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fd_in = sys.stdin.fileno()
        self._saved: list | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def __enter__(self) -> PosixTerminal:
        if not os.isatty(self.fd_in):
            raise RuntimeError("tela precisa de um terminal interativo (stdin não é um TTY)")
        self._saved = termios.tcgetattr(self.fd_in)
        try:
            tty.setraw(self.fd_in)
            os.set_blocking(self.fd_in, False)
            self.write(self._enter_seq())
        except BaseException:
            self._restore()  # o `with` não chama __exit__ se o __enter__ falhar
            raise
        return self

    def __exit__(self, *exc: object) -> None:
        try:
            self.write(self._exit_seq())
        finally:
            self._restore()

    def _restore(self) -> None:
        os.set_blocking(self.fd_in, True)
        if self._saved is not None:
            termios.tcsetattr(self.fd_in, termios.TCSADRAIN, self._saved)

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
    """kernel32 com tipos declarados: sem `restype`/`argtypes` o ctypes corta HANDLEs de 64 bits para `int`."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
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
    """Windows 10+ (console com sequências VT). Lê a entrada numa thread."""

    _ENABLE_VT_INPUT = 0x0200
    _ENABLE_EXTENDED_FLAGS = 0x0080
    _ENABLE_PROCESSED_OUTPUT = 0x0001
    _ENABLE_VT_PROCESSING = 0x0004
    _DISABLE_NEWLINE_AUTO_RETURN = 0x0008
    _STD_INPUT, _STD_OUTPUT = -10 & 0xFFFFFFFF, -11 & 0xFFFFFFFF  # DWORD sem sinal
    _UTF8_CP = 65001
    _WAIT_OBJECT_0, _WAIT_TIMEOUT = 0x0, 0x102
    _READ_WAIT_MS = 100  # de quanto em quanto tempo a thread de leitura confere se deve parar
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
            raise RuntimeError("tela precisa de um console interativo (GetConsoleMode falhou)")
        return mode.value

    def _set_mode(self, handle, mode: int) -> None:
        if not self._k32.SetConsoleMode(handle, mode):
            raise RuntimeError(f"SetConsoleMode falhou (erro {ctypes.get_last_error()}): o console precisa "
                               "aceitar sequências VT (Windows 10 1809 ou mais novo)")

    def __enter__(self) -> WindowsTerminal:
        k = self._k32
        in_mode, out_mode = self._mode(self._in), self._mode(self._out)
        self._saved = (in_mode, out_mode, k.GetConsoleCP(), k.GetConsoleOutputCP())
        try:
            k.SetConsoleCP(self._UTF8_CP)
            k.SetConsoleOutputCP(self._UTF8_CP)
            # sem eco, sem modo linha, sem quick edit, ctrl+c como tecla: só sequências VT
            self._set_mode(self._in, self._ENABLE_VT_INPUT | self._ENABLE_EXTENDED_FLAGS)
            self._set_mode(self._out, out_mode | self._ENABLE_PROCESSED_OUTPUT | self._ENABLE_VT_PROCESSING
                           | self._DISABLE_NEWLINE_AUTO_RETURN)
            self.write(self._enter_seq())
        except BaseException:
            self._restore()  # o `with` não chama __exit__ se o __enter__ falhar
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
        buf = (ctypes.c_uint16 * self._READ_CHARS)()  # unidades UTF-16 cruas
        n = wintypes.DWORD()
        # ReadConsoleW entrega UTF-16; um par substituto (emoji) pode chegar partido entre duas leituras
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
            except RuntimeError:  # o loop já fechou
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
        # a thread espera no máximo _READ_WAIT_MS e sai; não fica presa no ReadConsoleW roubando a próxima tecla
        self._stop.set()
        if self._resize_task is not None:
            self._resize_task.cancel()


def open_terminal(alt_screen: bool = True, mouse: bool = False,
                  hover: bool = False) -> PosixTerminal | WindowsTerminal:
    """O driver de terminal deste sistema."""
    cls = WindowsTerminal if os.name == "nt" else PosixTerminal
    return cls(alt_screen, mouse, hover)
