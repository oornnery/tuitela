"""Terminal driver: POSIX-only names stay isolated, and the Windows reader joins split UTF-16 pairs."""

import ast
import ctypes
import ctypes.wintypes
from pathlib import Path

import pytest

from tuitela.core import terminal

SOURCE = Path(terminal.__file__)
POSIX_MODULES = {"termios", "tty"}


def _is_os_name_guard(node: ast.AST) -> bool:
    """`if os.name == "nt":` (its `else` is the POSIX branch)."""
    if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
        return False
    left = node.test.left
    return isinstance(left, ast.Attribute) and left.attr == "name" and ast.unparse(left) == "os.name"


def _posix_uses(tree: ast.Module) -> list[tuple[int, str]]:
    """(line, name) of each use of termios, tty or signal.SIGWINCH."""
    uses = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in POSIX_MODULES:
            uses.append((node.lineno, node.id))
        elif isinstance(node, ast.Attribute) and ast.unparse(node) == "signal.SIGWINCH":
            uses.append((node.lineno, "signal.SIGWINCH"))
        elif isinstance(node, ast.Import):
            uses += [(node.lineno, a.name) for a in node.names if a.name in POSIX_MODULES | {"signal"}]
    return uses


def _allowed_lines(tree: ast.Module) -> set[int]:
    """Lines inside `class PosixTerminal` or the `else` of the `os.name` guard."""
    lines: set[int] = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "PosixTerminal":
            lines |= set(range(node.lineno, (node.end_lineno or node.lineno) + 1))
        if isinstance(node, ast.If) and _is_os_name_guard(node):
            for stmt in node.orelse:
                lines |= set(range(stmt.lineno, (stmt.end_lineno or stmt.lineno) + 1))
    return lines


def test_posix_only_names_stay_in_posix_terminal_or_guard():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    uses = _posix_uses(tree)
    assert uses, "the test must find the uses of termios/tty/SIGWINCH"
    allowed = _allowed_lines(tree)
    leaks = [(line, name) for line, name in uses if line not in allowed]
    assert leaks == []


@pytest.mark.parametrize(("os_name", "expected"), [("nt", "WindowsTerminal"), ("posix", "PosixTerminal")])
def test_open_terminal_picks_driver_by_os_name(monkeypatch, os_name, expected):
    def fake(name):
        return lambda *args: (name, args)

    monkeypatch.setattr(terminal, "WindowsTerminal", fake("WindowsTerminal"))
    monkeypatch.setattr(terminal, "PosixTerminal", fake("PosixTerminal"))
    monkeypatch.setattr(terminal.os, "name", os_name)
    assert terminal.open_terminal(False, True, True) == (expected, (False, True, True))


class _FakeKernel32:
    """Fake ReadConsoleW: hands out the given UTF-16 byte chunks, one per call."""

    def __init__(self, chunks: list[bytes], stop) -> None:
        self.chunks = list(chunks)
        self.stop = stop

    def WaitForSingleObject(self, handle, ms):  # noqa: N802 - the Windows API name
        return 0

    def ReadConsoleW(self, handle, buf, size, n_ref, reserved):  # noqa: N802 - the Windows API name
        if not self.chunks:
            self.stop.set()
            return 0
        data = self.chunks.pop(0)
        ctypes.memmove(buf, data, len(data))
        n_ref._obj.value = len(data) // 2
        return 1


class _FakeLoop:
    def call_soon_threadsafe(self, fn, data):
        fn(data)


def test_windows_read_loop_joins_split_surrogate_pair(monkeypatch):
    monkeypatch.setattr(terminal, "ctypes", ctypes, raising=False)
    monkeypatch.setattr(terminal, "wintypes", ctypes.wintypes, raising=False)
    term = object.__new__(terminal.WindowsTerminal)
    term._stop = terminal.threading.Event()
    term._in = None
    raw = "a😀b".encode("utf-16-le")  # the emoji takes two units (4 bytes)
    term._k32 = _FakeKernel32([raw[:4], raw[4:]], term._stop)  # splits the pair in the middle
    got: list[bytes] = []
    term._read_loop(_FakeLoop(), got.append)  # ty: ignore[invalid-argument-type]
    assert b"".join(got).decode("utf-8") == "a😀b"
