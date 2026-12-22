"""The Windows pseudo-console: what its calls take (checked on any system) and real child processes (Windows only)."""

from __future__ import annotations

import copy
import ctypes
import os
import re
import sys
import time
from collections.abc import Callable

import pytest

from tuitela.core import conpty
from tuitela.core.conpty import WindowsPty, command_line, coord, environment_block
from tuitela.core.pty import PtyProcess, TerminalScreen

needs_conpty = pytest.mark.skipif(os.name != "nt", reason="pseudo-consoles exist only on Windows")
needs_64_bits = pytest.mark.skipif(ctypes.sizeof(ctypes.c_void_p) != 8, reason="the sizes are those of 64-bit Windows")
DEADLINE = 30.0  # seconds: a new console may wait a few for an answer from its terminal, and CI is slow
CLOSE_LIMIT = 5.0

# ---------------------------------------------------------------- what the calls take


@needs_64_bits
def test_structures_have_the_layout_of_the_windows_headers():
    sizes = [ctypes.sizeof(s) for s in (conpty.Coord, conpty.StartupInfo, conpty.StartupInfoEx,
                                        conpty.ProcessInformation)]
    assert sizes == [4, 104, 112, 24]
    info = conpty.StartupInfo
    assert (info.lpReserved.offset, info.dwX.offset, info.dwFlags.offset, info.wShowWindow.offset) == (8, 32, 60, 64)
    assert (info.lpReserved2.offset, info.hStdInput.offset, info.hStdError.offset) == (72, 80, 96)
    assert conpty.StartupInfoEx.lpAttributeList.offset == 104
    assert (conpty.ProcessInformation.hThread.offset, conpty.ProcessInformation.dwProcessId.offset) == (8, 16)


def test_coord_packs_columns_first_and_stays_in_16_signed_bits():
    assert bytes(coord(0x102, 0x304)) == b"\x02\x01\x04\x03"
    small, large = coord(0, -5), coord(100_000, 100_000)
    assert (small.X, small.Y, large.X, large.Y) == (1, 1, 32767, 32767)


def test_command_line_quotes_each_argument():
    assert command_line(["cmd.exe", "/c", "echo", "hello"]) == "cmd.exe /c echo hello"
    assert command_line([r"C:\Program Files\x.exe", 'say "hi"', ""]) == r'"C:\Program Files\x.exe" "say \"hi\"" ""'


def test_environment_block_is_sorted_utf16_with_two_nuls_at_the_end():
    block = environment_block({"b": "2", "PATH": "é", "A": "x=y", "=C:": "C:\\"})
    assert block is not None and block.decode("utf-16-le") == "=C:=C:\\\0A=x=y\0b=2\0PATH=é\0\0"
    assert environment_block({}) == b"\0\0\0\0"
    assert environment_block(None) is None  # inherits ours


@pytest.mark.parametrize("env", [{"": "x"}, {"A=B": "x"}, {"A": "x\0y"}, {"A\0B": "x"}])
def test_environment_block_refuses_what_would_change_its_meaning(env):
    with pytest.raises(ValueError):
        environment_block(env)


def test_command_line_refuses_a_nul():
    with pytest.raises(ValueError):
        command_line(["cmd.exe", "a\0b"])


def test_a_process_that_never_started_ignores_everything():
    proc = WindowsPty()
    proc.write(b"x")
    proc.resize(10, 10)
    proc.hangup()
    proc.close()
    assert not proc.started and not proc.running and proc.read() is None and proc.returncode is None


# ---------------------------------------------------------------- real processes


def pump(proc, screen: TerminalScreen, done: Callable[[], bool]) -> None:
    """Feed the child's output to `screen`, and its answers back, until `done()`; fails after DEADLINE."""
    deadline = time.monotonic() + DEADLINE
    while not done():
        assert time.monotonic() < deadline, "\n".join(screen.lines())
        data = proc.read()
        if data:
            proc.write(screen.feed(data))
        else:
            time.sleep(0.01)


def start(*argv: str, cols: int = 80, rows: int = 24):
    proc, screen = PtyProcess(), TerminalScreen(cols, rows)
    proc.spawn(argv, size=(cols, rows))
    return proc, screen


def shows(screen: TerminalScreen, pattern: str) -> Callable[[], bool]:
    return lambda: re.search(pattern, "\n".join(screen.lines())) is not None


@needs_conpty
def test_output_and_exit_code_arrive_and_the_pipe_ends():
    proc, screen = start("cmd.exe", "/c", "echo", "hello")
    try:
        assert proc.pid and proc.started
        pump(proc, screen, shows(screen, "hello"))
        pump(proc, screen, lambda: proc.returncode is not None and proc.read() is None)
        assert proc.returncode == 0 and not proc.running
    finally:
        proc.close()


@needs_conpty
def test_input_reaches_the_child():
    proc, screen = start("cmd.exe")
    try:
        pump(proc, screen, shows(screen, ">"))
        assert proc.running and proc.returncode is None
        proc.write(b"exit 3\r")
        pump(proc, screen, lambda: proc.returncode is not None)
        assert proc.returncode == 3
    finally:
        proc.close()


@needs_conpty
def test_the_child_gets_the_size_and_later_resizes():
    code = "import os; print(*os.get_terminal_size()); input(); print(*os.get_terminal_size())"
    proc, screen = start(sys.executable, "-c", code, cols=83, rows=21)
    try:
        pump(proc, screen, shows(screen, r"\b83 21\b"))
        proc.resize(97, 31)
        screen.resize(97, 31)
        proc.write(b"\r")
        pump(proc, screen, shows(screen, r"\b97 31\b"))
    finally:
        proc.close()


@needs_conpty
def test_close_ends_a_running_child_soon():
    proc, screen = start("cmd.exe")
    pump(proc, screen, shows(screen, ">"))
    began = time.monotonic()
    proc.close()
    assert time.monotonic() - began < CLOSE_LIMIT
    assert proc.returncode is not None and not proc.running and proc.read() is None
    proc.close()  # again: nothing left to do


@needs_conpty
def test_close_does_not_wait_for_output_nobody_reads():
    proc, screen = start(sys.executable, "-c", "while True: print('x' * 70)")
    pump(proc, screen, shows(screen, "xxx"))
    time.sleep(0.5)  # the pipe and the chunks read ahead fill up
    began = time.monotonic()
    proc.close()
    assert time.monotonic() - began < CLOSE_LIMIT and proc.returncode is not None


@needs_conpty
def test_hangup_ends_the_child():
    proc, screen = start("cmd.exe")
    try:
        pump(proc, screen, shows(screen, ">"))
        proc.hangup()
        pump(proc, screen, lambda: proc.returncode is not None)
    finally:
        proc.close()


@needs_conpty
def test_a_program_that_does_not_exist_raises():
    proc = PtyProcess()
    with pytest.raises(FileNotFoundError):
        proc.spawn(["nonexistent-program.exe"])
    assert not proc.started and proc.read() is None


def test_a_process_not_started_copies_as_a_new_one():
    # a Model copies its defaults (a terminal state holds a process): locks and queues cannot be copied
    first = WindowsPty()
    second = copy.deepcopy(first)
    assert second is not first and not second.started
    first.pid = 1
    with pytest.raises(TypeError, match="cannot be copied"):
        copy.deepcopy(first)
