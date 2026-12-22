"""Embedded terminal: the VT screen model, key encoding, the state, the widget, real child processes,
the demo page and the two examples."""

from __future__ import annotations

import importlib.util
import os
import random
import sys
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from tuitela import AppKeys
from tuitela.core.app import App
from tuitela.core.effects import Call
from tuitela.core.keys import Click, Key, Paste, Scroll
from tuitela.core.pty import DEFAULT_PEN, PtyProcess, TerminalScreen
from tuitela.core.state import Model
from tuitela.core.update import Update
from tuitela.demo.pages.app import terminal as page
from tuitela.render.node import render, render_to_string
from tuitela.render.style import BOLD, ITALIC, REVERSE, STRIKE, UNDERLINE
from tuitela.testing import Tester
from tuitela.widgets import terminal as widget
from tuitela.widgets.terminal import DEFAULT_ESCAPE, Terminal, TerminalState, _deliver, _Exited, _Output, key_bytes

POSIX = os.name == "posix"
needs_pty = pytest.mark.skipif(not POSIX, reason="the test runs POSIX programs (/bin/sh, cat, sleep)")
needs_conpty = pytest.mark.skipif(POSIX, reason="the test runs Windows programs (cmd.exe)")
CONSOLE_START = 20.0  # seconds: a new Windows console is slow to show its first prompt on CI
CLEAN_ENV = {"PATH": "/usr/bin:/bin", "PS1": "$ ", "HOME": "/tmp", "LANG": "C"}


def output(session) -> Call:
    """What the reader task of `session` sends when the child wrote something."""
    return Call(partial(_deliver, session), _Output())


def exited(session, status: int | None) -> Call:
    """What the reader task of `session` sends when the child ended."""
    return Call(partial(_deliver, session), _Exited(status))
EXAMPLES = Path(__file__).parents[2] / "examples"


def screen_after(data: bytes | str, cols: int = 10, rows: int = 4) -> TerminalScreen:
    screen = TerminalScreen(cols, rows)
    screen.feed(data)
    return screen


# ---------------------------------------------------------------- screen model

SEQUENCES = [  # (input, expected visible lines, expected cursor)
    (b"abc", ["abc", "", "", ""], (3, 0)),
    (b"ab\r\ncd", ["ab", "cd", "", ""], (2, 1)),
    (b"abc\bX", ["abX", "", "", ""], (3, 0)),
    (b"a\tb", ["a       b", "", "", ""], (9, 0)),
    (b"a\x07b", ["ab", "", "", ""], (2, 0)),
    (b"0123456789ab", ["0123456789", "ab", "", ""], (2, 1)),
    (b"\x1b[?7l0123456789ab", ["012345678b", "", "", ""], (9, 0)),
    (b"\x1b[3;4Hx", ["", "", "   x", ""], (4, 2)),
    (b"\x1b[2;5fx", ["", "    x", "", ""], (5, 1)),
    (b"\x1b[3;3H\x1b[2Aa\x1b[1Bb\x1b[2Cc\x1b[5Dd", ["  a", "  db  c", "", ""], (3, 1)),
    (b"\x1b[3;5H\x1b[Ea\x1b[2Fb", ["", "b", "", "a"], (1, 1)),
    (b"abc\x1b[2GX\x1b[3dY", ["aXc", "", "  Y", ""], (3, 2)),
    (b"abcdef\x1b[3G\x1b[K", ["ab", "", "", ""], (2, 0)),
    (b"abcdef\x1b[3G\x1b[1K", ["   def", "", "", ""], (2, 0)),
    (b"abcdef\x1b[2K", ["", "", "", ""], (6, 0)),
    (b"ab\r\ncdef\x1b[1;2H\x1b[J", ["a", "", "", ""], (1, 0)),
    (b"ab\r\ncdef\x1b[2;2H\x1b[1J", ["", "  ef", "", ""], (1, 1)),
    (b"ab\r\ncd\x1b[2J", ["", "", "", ""], (2, 1)),
    (b"abcdef\x1b[2G\x1b[2X", ["a  def", "", "", ""], (1, 0)),
    (b"abcdef\x1b[2G\x1b[2@", ["a  bcdef", "", "", ""], (1, 0)),
    (b"abcdef\x1b[2G\x1b[2P", ["adef", "", "", ""], (1, 0)),
    (b"1\r\n2\r\n3\x1b[2;1H\x1b[L", ["1", "", "2", "3"], (0, 1)),
    (b"1\r\n2\r\n3\x1b[1;1H\x1b[2M", ["3", "", "", ""], (0, 0)),
    (b"1\r\n2\r\n3\r\n4\x1b[2S", ["3", "4", "", ""], (1, 3)),
    (b"1\r\n2\x1b[T", ["", "1", "2", ""], (1, 1)),
    (b"ab\x1b[s\x1b[3;3Hx\x1b[uc", ["abc", "", "  x", ""], (3, 0)),
    (b"ab\x1b7\x1b[3;3Hx\x1b8c", ["abc", "", "  x", ""], (3, 0)),
    (b"1\r\n2\r\n3\r\n4\x1b[2;3r\x1b[3;1H\nx", ["1", "3", "x", "4"], (1, 2)),  # scroll region
    (b"1\r\n2\x1b[1;1H\x1bMx", ["x", "1", "2", ""], (1, 0)),  # reverse index at the top scrolls down
    (b"a\x1bDb\x1bEc", ["a", " b", "c", ""], (1, 2)),
    (b"\x1b(0lqk\x1b(Bq", ["┌─┐q", "", "", ""], (4, 0)),  # DEC line drawing
    (b"\x0e\x1b)0q\x0fq", ["─q", "", "", ""], (2, 0)),
    (b"ab\x1bcx", ["x", "", "", ""], (1, 0)),  # full reset
    ("世界!", ["世界!", "", "", ""], (5, 0)),
    ("abcdefghi世", ["abcdefghi", "世", "", ""], (2, 1)),  # a wide character never splits at the edge
    ("世界\x1b[1;2Hx", [" x界", "", "", ""], (2, 0)),  # overwriting half of a wide character
    (b"x\x1b]0;title\x07y\x1b]8;;http://x\x1b\\z\x1bP1$r\x1b\\w", ["xyzw", "", "", ""], (4, 0)),
    (b"\x1b[?1049h", ["", "", "", ""], (0, 0)),
    (b"\x1b[1q\x1b[!pok\x1b[>c\x1b[?12$p", ["ok", "", "", ""], (2, 0)),  # ignored sequences
    (b"\x1b[99999999La\x1b[99999;99999Hb", ["a", "", "", "         b"], (9, 3)),
]


@pytest.mark.parametrize(("data", "lines", "cursor"), SEQUENCES)
def test_screen_sequences(data, lines, cursor):
    screen = screen_after(data)
    assert (screen.lines(), screen.cursor) == (lines, cursor)


@pytest.mark.parametrize(("data", "lines", "cursor"), SEQUENCES)
def test_sequences_split_byte_by_byte_give_the_same_screen(data, lines, cursor):
    screen = TerminalScreen(10, 4)
    raw = data.encode() if isinstance(data, str) else data
    for i in range(len(raw)):
        screen.feed(raw[i : i + 1])
    assert (screen.lines(), screen.cursor) == (lines, cursor)


def test_sgr_colors_and_attributes():
    screen = screen_after(b"\x1b[1;3;4;7;9;31;42ma\x1b[22;23;24;27;29;39;49mb\x1b[38;5;200;48;2;1;2;3mc"
                          b"\x1b[38:2::10:20:30md\x1b[0;95;104me\x1b[2mf\x1b[mg\x1b[38;5;999mh\x1b[4:0mi")
    pens = screen.pens[0]
    assert pens[0] == (1, 2, BOLD | ITALIC | UNDERLINE | REVERSE | STRIKE)
    assert pens[1] == DEFAULT_PEN
    assert pens[2] == (200, "#010203", 0)
    assert pens[3] == ("#0a141e", "#010203", 0)
    assert pens[4] == (13, 12, 0)
    assert pens[5][2] & 2  # dim
    assert pens[6] == DEFAULT_PEN
    assert pens[7] == DEFAULT_PEN  # an invalid color keeps the current one
    assert pens[8] == DEFAULT_PEN


def test_erase_keeps_the_background_color():
    screen = screen_after(b"\x1b[44m\x1b[2J")
    assert screen.pens[2][5] == (None, 4, 0)


def test_device_reports_are_returned_for_the_child():
    screen = TerminalScreen(10, 4)
    assert screen.feed(b"ab\r\nc\x1b[6n") == b"\x1b[2;2R"
    assert screen.feed(b"\x1b[5n\x1b[c") == b"\x1b[0n\x1b[?1;2c"
    assert screen.feed(b"plain") == b""


def test_title_from_osc_even_split_across_reads():
    screen = TerminalScreen(10, 4)
    for part in (b"\x1b]2;my ", b"sh", b"ell\x1b", b"\\after"):
        screen.feed(part)
    assert screen.title == "my shell" and screen.lines()[0] == "after"
    screen.feed(b"\x1b]0;other\x07\x1b]7;file://host/tmp\x07")
    assert screen.title == "other"


def test_utf8_split_across_reads():
    screen = TerminalScreen(10, 4)
    data = "é世".encode()
    for i in range(len(data)):
        screen.feed(data[i : i + 1])
    assert screen.lines()[0] == "é世"


def test_modes():
    screen = screen_after(b"\x1b[?1h\x1b[?25l\x1b[?2004h\x1b[?1002h\x1b[?1006h")
    assert screen.app_cursor and not screen.cursor_visible and screen.bracketed_paste
    assert screen.mouse == 1002 and screen.sgr_mouse
    screen.feed(b"\x1b[?1l\x1b[?25h\x1b[?2004l\x1b[?1002l\x1b[?1006l")
    assert not screen.app_cursor and screen.cursor_visible and not screen.bracketed_paste
    assert screen.mouse == 0 and not screen.sgr_mouse


def test_scrollback_keeps_lines_that_leave_the_top():
    screen = TerminalScreen(10, 3, scrollback=5)
    screen.feed("".join(f"line{i}\r\n" for i in range(10)))
    assert screen.lines() == ["line8", "line9", ""]
    assert ["".join(chars).rstrip() for chars, _ in screen.scrollback] == [f"line{i}" for i in range(3, 8)]
    assert ["".join(c).rstrip() for c, _ in screen.visible(2)] == ["line6", "line7", "line8"]
    assert ["".join(c).rstrip() for c, _ in screen.visible(99)] == ["line3", "line4", "line5"]
    screen.feed(b"\x1b[3J")
    assert not screen.scrollback


def test_alternate_screen_switches_and_restores():
    screen = screen_after(b"shell$ \x1b[?1049h\x1b[2;2Hfull\x1b[?1049l")
    assert screen.lines()[0] == "shell$" and screen.cursor == (7, 0) and not screen.alt
    screen.feed(b"\x1b[?1049h" + b"x\r\n" * 10)
    assert screen.alt and not screen.scrollback  # the alternate screen has no scrollback
    screen.feed(b"\x1b[?47l")
    assert screen.lines()[0] == "shell$"
    screen.feed(b"\x1b[?1047hy\x1b[?1047l")
    assert screen.lines()[0] == "shell$y"[:7] or screen.lines()[0].startswith("shell$")


def test_resize_keeps_the_cursor_line_and_cuts_wide_characters():
    screen = screen_after("".join(f"row{i}\r\n" for i in range(3)) + "abcdefgh世", cols=12, rows=4)
    screen.resize(9, 2)
    assert screen.lines() == ["row2", "abcdefgh"] and (screen.cols, screen.rows) == (9, 2)
    assert ["".join(c).rstrip() for c, _ in screen.scrollback] == ["row0", "row1"]
    screen.resize(20, 5)
    assert screen.lines() == ["row2", "abcdefgh", "", "", ""] and screen.cursor == (8, 1)
    screen.feed(b"\x1b[5;1Hend")
    assert screen.lines()[4] == "end"


def test_resize_while_on_the_alternate_screen_keeps_both():
    screen = screen_after(b"main\x1b[?1049hfull", cols=10, rows=4)
    screen.resize(6, 3)
    screen.feed(b"\x1b[?1049l")
    assert screen.lines() == ["main", "", ""]


def test_garbage_never_raises():
    rng = random.Random(1234)
    pieces = [b"\x1b", b"[", b"]", b"?", b";", b"1049", b"h", b"m", b"\x07", b"\x1b\\", b"38;2;", b"P", "世".encode()]
    screen = TerminalScreen(7, 5)
    for _ in range(3000):
        if rng.random() < 0.5:
            data = bytes(rng.randrange(256) for _ in range(rng.randrange(40)))
        else:
            data = b"".join(rng.choice(pieces) for _ in range(rng.randrange(20)))
        screen.feed(data)
        if rng.random() < 0.01:
            screen.resize(rng.randrange(1, 12), rng.randrange(1, 8))
    assert len(screen.chars) == screen.rows and all(len(r) == screen.cols for r in screen.chars)
    assert 0 <= screen.y < screen.rows and 0 <= screen.x <= screen.cols


def test_endless_sequences_are_dropped_not_kept_forever():
    screen = TerminalScreen(10, 2)
    screen.feed(b"\x1b[" + b"1" * 10000)
    screen.feed(b"\x1b]0;" + b"t" * 10000 + b"\x07\x1b[2J\x1b[Hok")
    assert screen.lines()[0] == "ok" and len(screen.title) <= 4096
    screen.feed(b"\x1b[")
    for _ in range(5000):  # one byte at a time: the pending part is bounded too
        screen.feed(b"1")
    assert len(screen._rest) <= 4096


# ---------------------------------------------------------------- keys

KEYS = [
    ("a", False, b"a"), ("A", False, b"A"), ("é", False, "é".encode()), (" ", False, b" "),
    ("enter", False, b"\r"), ("tab", False, b"\t"), ("shift+tab", False, b"\x1b[Z"),
    ("backspace", False, b"\x7f"), ("esc", False, b"\x1b"), ("ctrl+space", False, b"\x00"),
    ("ctrl+c", False, b"\x03"), ("ctrl+a", False, b"\x01"), ("ctrl+z", False, b"\x1a"),
    ("ctrl+[", False, b"\x1b"), ("ctrl+|", False, b"\x1c"), ("ctrl+\\", False, b"\x1c"), ("ctrl+?", False, b"\x7f"),
    ("alt+x", False, b"\x1bx"), ("alt+A", False, b"\x1bA"), ("alt+backspace", False, b"\x1b\x7f"),
    ("ctrl+alt+c", False, b"\x1b\x03"), ("alt+enter", False, b"\x1b\r"),
    ("up", False, b"\x1b[A"), ("up", True, b"\x1bOA"), ("left", True, b"\x1bOD"), ("home", False, b"\x1b[H"),
    ("end", True, b"\x1bOF"), ("ctrl+right", False, b"\x1b[1;5C"), ("shift+up", True, b"\x1b[1;2A"),
    ("ctrl+shift+left", False, b"\x1b[1;6D"), ("insert", False, b"\x1b[2~"), ("delete", False, b"\x1b[3~"),
    ("pgup", False, b"\x1b[5~"), ("pgdn", False, b"\x1b[6~"), ("ctrl+delete", False, b"\x1b[3;5~"),
    ("f1", False, b"\x1bOP"), ("f4", False, b"\x1bOS"), ("shift+f1", False, b"\x1b[1;2P"),
    ("f5", False, b"\x1b[15~"), ("f12", False, b"\x1b[24~"), ("alt+f5", False, b"\x1b[15;3~"),
    ("ctrl+é", False, None), ("hyper", False, None),
]


@pytest.mark.parametrize(("name", "app_cursor", "expected"), KEYS)
def test_key_bytes(name, app_cursor, expected):
    assert key_bytes(name, app_cursor) == expected


# ---------------------------------------------------------------- state and widget (no process)


class FakeProcess:
    """Stands in for PtyProcess: records what the state writes."""

    def __init__(self) -> None:
        self.written = b""
        self.running, self.started, self.pending, self.fd = True, True, False, None

    def write(self, data: bytes) -> None:
        self.written += data

    def hangup(self) -> None:
        self.running = False


def fake_state(**kw) -> tuple[TerminalState, FakeProcess]:
    state = TerminalState(**kw)
    fake = FakeProcess()
    state.session.process = fake  # type: ignore[assignment]  # ty: ignore[invalid-assignment]
    return state, fake


def drawn(state: TerminalState, w: int = 20, h: int = 4, focused: bool = False):
    return render(Terminal(state).pin(focused), w, h)


def test_keys_and_paste_reach_the_child_but_the_escape_key_does_not():
    state, fake = fake_state(escape=("ctrl+b",))
    for name in ("l", "s", "enter", "up", "ctrl+c"):
        assert state.handles(Key(name))
        state = state.handle(Key(name))
    assert fake.written == b"ls\r\x1b[A\x03"
    assert not state.handles(Key("ctrl+b"))
    state.screen.feed(b"\x1b[?1h")
    state.handle(Key("up"))
    assert fake.written.endswith(b"\x1bOA")
    fake.written = b""
    state.handle(Paste("a\nb\x1b[201~"))
    assert fake.written == b"a\rb"
    state.screen.feed(b"\x1b[?2004h")
    fake.written = b""
    state.handle(Paste("x\r\ny"))
    assert fake.written == b"\x1b[200~x\ry\x1b[201~"


def test_a_stopped_terminal_lets_keys_through_to_the_app():
    state, fake = fake_state()
    fake.running = False
    assert not state.handles(Key("a")) and not state.handles(Paste("x"))
    assert not state.handles(Click(0, 0)) and not state.handles("anything")


def test_wheel_and_shift_pgup_scroll_back_on_the_primary_screen():
    state, fake = fake_state()
    state.screen.resize(20, 4)
    state.screen.feed("".join(f"line{i}\r\n" for i in range(20)))
    drawn(state)  # the widget records where it is: the wheel must be over it
    assert state.handles(Scroll(1, 1, -1)) and not state.handles(Scroll(30, 30, -1))
    state = state.handle(Scroll(1, 1, -1))
    assert state.scroll == 3
    out = render_to_string(Terminal(state), 20, 4)
    assert out.splitlines()[0].startswith("line14") and "↑ 3 lines" in out
    state = state.handle(Key("shift+pgup"))
    assert state.scroll == 6
    state = state.handle(Key("shift+pgdn")).handle(Scroll(1, 1, 1))
    assert state.scroll == 0
    state = state.handle(Key("shift+pgup")).handle(Key("x"))  # typing jumps back to the bottom
    assert state.scroll == 0 and fake.written == b"x"


def test_wheel_sends_arrows_on_the_alternate_screen_and_reports_when_the_child_asks():
    state, fake = fake_state()
    state.screen.feed(b"\x1b[?1049h")
    drawn(state)
    state.handle(Scroll(0, 0, 1))
    assert fake.written == b"\x1b[B" * 3
    state.screen.feed(b"\x1b[?1000h\x1b[?1006h")
    fake.written = b""
    state.handle(Scroll(3, 2, -1))
    state.handle(Click(4, 1))
    assert fake.written == b"\x1b[<64;4;3M\x1b[<0;5;2M"
    state.screen.feed(b"\x1b[?1006l")
    fake.written = b""
    state.handle(Click(0, 0))
    assert fake.written == b"\x1b[M" + bytes((32, 33, 33))


def test_output_and_exit_change_the_model_so_the_frame_redraws():
    state, _ = fake_state(id="t")
    model = Host(term=state)
    after = output(state.session).fn(model, _Output()).term
    assert after != state and after.version == 1 and after.session is state.session
    done = exited(state.session, 3).fn(Host(term=after), _Exited(3)).term
    assert done.exited and done.status == 3


def test_widget_draws_colors_cursor_and_the_requested_size():
    state, _ = fake_state()
    state.screen.feed(b"\x1b[31mred\x1b[0m \x1b[1;44mbold\x1b[0m\r\n> ")
    buf = drawn(state, 20, 4, focused=True)
    assert buf.lines()[:2] == ["red bold", ">"]
    assert buf.styles[0][0] == "38;5;1" and buf.styles[4][1] == "48;5;4" and buf.styles[4][2] == BOLD
    assert buf.cursor == (2, 1)
    assert drawn(state, 20, 4, focused=False).cursor is None
    assert state.session._wanted == (20, 4) and state.session.area is not None


def test_widget_hides_the_cursor_when_the_child_does():
    state, _ = fake_state()
    state.screen.feed(b"\x1b[?25l")
    assert drawn(state, focused=True).cursor is None


def test_unsupported_platform_shows_a_message(monkeypatch):
    monkeypatch.setattr(widget, "SUPPORTED", False)
    state = TerminalState()
    assert state.start() is None
    assert "not supported" in render_to_string(Terminal(state), 90, 3)


# ---------------------------------------------------------------- real processes


class Host(Model):
    term: TerminalState


def run_terminal(term: TerminalState, script, size=(60, 12)) -> Host:
    model = Host(term=term)
    app = App(model, Update(), lambda m: Terminal(m.term), init=term.start())
    return app.run(autopilot=script, headless=True, size=size)


async def wait_exit(pilot, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not pilot.model.term.exited:
        if time.monotonic() > deadline:
            raise TimeoutError(f"the child did not exit. Screen:\n{pilot.screen()}")
        await pilot.pause(0.02)


@needs_pty
def test_printf_output_shows_on_the_screen_and_the_exit_status_arrives():
    async def script(pilot):
        await pilot.wait_for("hello world")
        await pilot.press("enter")
        await wait_exit(pilot)

    # the child waits for a line before it exits: macOS throws away what a pty's session leader wrote and nobody
    # read yet when it exits, so a bare `printf` would race the reader there
    printf = r'printf "hello \033[1m%s\033[0m\n" world; read line'
    term = TerminalState(argv=("/bin/sh", "-c", printf), env=CLEAN_ENV)
    final = run_terminal(term, script)
    assert final.term.screen.lines()[0] == "hello world" and final.term.status == 0
    assert final.term.screen.pens[0][6][2] & BOLD


@needs_pty
def test_typed_input_round_trips_through_cat():
    async def script(pilot):
        await pilot.pause(0.1)
        await pilot.type("abc")
        await pilot.press("enter")
        await pilot.wait_for("abc\nabc")
        await pilot.press("ctrl+d")
        await wait_exit(pilot)

    final = run_terminal(TerminalState(argv=("cat",), env=CLEAN_ENV), script)
    assert final.term.status == 0


@needs_pty
def test_exit_status_and_start_errors():
    final = run_terminal(TerminalState(argv=("/bin/sh", "-c", "exit 7"), env=CLEAN_ENV), wait_exit)
    assert final.term.status == 7
    final = run_terminal(TerminalState(argv=("/nonexistent/program",), env=CLEAN_ENV), wait_exit)
    assert final.term.status is None and final.term.error and "cannot start" in final.term.screen.lines()[0]


@needs_pty
def test_the_child_gets_the_widget_size_and_later_resizes():
    # the trap goes first: a resize right after the first "stty size" must not land before the trap exists
    script_text = 'trap "stty size" WINCH; stty size; while :; do sleep 0.05; done'

    async def script(pilot):
        await pilot.wait_for("12 60")  # the size the widget was laid out with, before the child started
        pilot.app._term.resize(70, 15)
        await pilot.wait_for("15 70")

    run_terminal(TerminalState(argv=("/bin/sh", "-c", script_text), env=CLEAN_ENV), script)


@needs_pty
def test_no_child_or_fd_is_left_behind_when_the_app_ends():
    fds_before = len(os.listdir("/dev/fd"))
    seen = {}

    async def script(pilot):
        await pilot.pause(0.1)
        seen["pid"] = pilot.model.term.session.process.pid
        assert pilot.model.term.running

    final = run_terminal(TerminalState(argv=("sleep", "30"), env=CLEAN_ENV), script)
    process = final.term.session.process
    assert process.fd is None and process.returncode is not None
    with pytest.raises(ProcessLookupError):
        os.kill(seen["pid"], 0)  # reaped: not even a zombie
    assert len(os.listdir("/dev/fd")) == fds_before


@needs_pty
def test_pty_process_close_kills_a_child_that_ignores_hangup():
    proc = PtyProcess()
    proc.spawn(["/bin/sh", "-c", "trap '' HUP; echo ready; sleep 30"], env=CLEAN_ENV)
    deadline = time.monotonic() + 5
    while b"ready" not in (proc.read() or b"") and time.monotonic() < deadline:
        time.sleep(0.01)
    proc.close()
    assert proc.returncode is not None and proc.fd is None


@needs_conpty
def test_windows_shell_takes_typed_input_and_its_exit_status_arrives():
    async def script(pilot):
        await pilot.wait_for(">", timeout=CONSOLE_START)
        await pilot.type("echo from-%OS%")
        await pilot.press("enter")
        await pilot.wait_for("from-Windows_NT")
        await pilot.type("exit 7")
        await pilot.press("enter")
        await wait_exit(pilot)

    final = run_terminal(TerminalState(), script)  # no argv: the default shell
    assert final.term.status == 7 and not final.term.error


@needs_conpty
def test_windows_output_of_a_command_that_ends_at_once_is_kept():
    async def script(pilot):
        await wait_exit(pilot, CONSOLE_START)

    final = run_terminal(TerminalState(argv=("cmd.exe", "/c", "echo", "hello")), script)
    assert "hello" in final.term.screen.lines() and final.term.status == 0


@needs_conpty
def test_windows_start_errors_and_no_child_left_when_the_app_ends():
    final = run_terminal(TerminalState(argv=("nonexistent-program.exe",)), wait_exit)
    assert final.term.status is None and final.term.error and "cannot start" in final.term.screen.lines()[0]

    async def script(pilot):
        await pilot.wait_for(">", timeout=CONSOLE_START)
        assert pilot.model.term.running

    process = run_terminal(TerminalState(argv=("cmd.exe",)), script).term.session.process
    assert process.returncode is not None and not process.running


@pytest.mark.parametrize(("os_name", "environ", "expected"), [
    ("nt", {"COMSPEC": r"C:\Windows\cmd.exe", "SHELL": "/usr/bin/bash"}, r"C:\Windows\cmd.exe"),
    ("nt", {}, "cmd.exe"),
    ("posix", {"COMSPEC": "x", "SHELL": "/bin/zsh"}, "/bin/zsh"),
    ("posix", {}, "/bin/sh"),
])
def test_the_default_shell_is_the_one_of_the_system(monkeypatch, os_name, environ, expected):
    with monkeypatch.context() as patch:
        patch.setattr(widget, "os", SimpleNamespace(name=os_name, environ=environ))
        shell = widget._shell()
    assert shell == expected


# ---------------------------------------------------------------- demo page


def page_tester(state: page.State) -> Tester:
    return Tester(App(state, page.PAGE.update, page.PAGE.view), (60, 24))


def test_demo_page_draws_the_screen_and_starts_on_the_first_tick():
    t = page_tester(page.State())
    t.model.term.screen.feed(b"\x1b]0;demo shell\x07hello from the screen")
    t.send(output(t.model.term.session))
    assert "hello from the screen" in t.screen() and "demo shell" in t.screen()  # on_title renamed the panel
    assert not t.model.started
    t.tick()
    assert t.model.started


def test_demo_page_offers_a_restart_after_the_shell_ended():
    t = page_tester(page.State(started=True))
    t.send(exited(t.model.term.session, 0))
    assert "enter starts a new one" in t.screen()
    old = t.model.term.id
    t.press("enter")
    assert t.model.term.id != old and t.model.started and t.model.runs == 1


@needs_pty
def test_demo_page_runs_a_real_shell():
    state = page.State(term=TerminalState(id="demo", argv=("/bin/sh",), env=CLEAN_ENV, escape=page.ESCAPE))

    async def script(pilot):
        await pilot.wait_for("$")
        await pilot.type("echo from-the-page")
        await pilot.press("enter")
        await pilot.wait_for("│from-the-page")

    app = App(state, page.PAGE.update, page.PAGE.view)
    final = app.run(autopilot=script, headless=True, size=(60, 14))
    assert final.term.session.process.returncode is not None  # the shell was stopped with the app


# ---------------------------------------------------------------- examples


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"example_{name}", EXAMPLES / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_terminal_example_shows_the_title_and_quits_when_the_shell_exits():
    ex = load("terminal")
    app = App(ex.Shell(term=TerminalState(id="shell")), ex.view, keys=AppKeys(quit=DEFAULT_ESCAPE, theme=ex.THEME_KEY),
              confirm_quit=ex.quit_question)
    t = Tester(app, (80, 14))
    session = t.model.term.session
    session.screen.feed(b"\x1b]2;vim notes.txt\x07")
    t.send(output(session))
    assert t.focus == ("term",) and "vim notes.txt" in t.screen() and "ctrl+\\" in t.screen()
    assert "scroll back" in t.screen() and "f12 theme" in t.screen()  # the terminal's own keys in the footer
    t.press("ctrl+\\")
    assert t.running and "The shell will be closed" in t.screen()
    t.press("esc")
    t.send(exited(session, 0))
    assert not t.running and t.model.term.exited


def exit_of(t: Tester, id: int) -> None:
    """The shell `id` ends: the message its reader task sends, delivered to the Terminal's on_exit."""
    t.send(exited(t.model.term(id).session, 0))


def test_mux_splits_moves_zooms_tabs_and_closes():
    mux = load("mux")
    first, _ = mux.new_tab(mux.Mux())
    t = Tester(App(first, mux.update, mux.view, keys=AppKeys(quit=()), confirm_quit=mux.quit_question), (100, 30))
    assert t.focus == ("terms", 0)
    t.press("ctrl+b")
    assert t.model.prefix and "PREFIX" in t.screen() and t.focus is None  # the next key goes to the mux
    t.press("|")
    assert not t.model.prefix and t.model.tabs[0] == (False, 0, 1) and t.model.focus == (1,)
    assert t.focus == ("terms", 1)
    t.press("ctrl+b", "-")
    assert t.model.tabs[0] == (False, 0, (True, 1, 2)) and t.model.focus == (2,)
    assert t.screen().count("shell") >= 3
    t.press("ctrl+b", "h")
    assert t.model.focus == (0,)
    t.press("ctrl+b", "l", "ctrl+b", "k")
    assert t.model.focus == (1,)
    t.press("ctrl+b", "z")
    assert t.model.zoom and "shell 1" in t.screen() and "shell 0" not in t.screen()
    t.press("ctrl+b", "z", "ctrl+b", "c")
    assert t.model.tab == 1 and len(t.model.tabs) == 2 and "2:" in t.screen()
    t.press("ctrl+b", "1")
    assert t.model.tab == 0
    t.send(Click(t.screen().split("\n")[0].index("2:") + 1, 0))  # a click on the second tab
    assert t.model.tab == 1 and t.focus == ("terms", 3)
    t.send(Click(1, 0))
    assert t.model.tab == 0 and t.focus == ("terms", 1)
    t.press("ctrl+b", "t")
    assert t.dialog is not None and not t.model.prefix
    t.press("esc")
    t.click(("pane", 2))
    assert t.model.focus == (2, 3) and t.focus == ("terms", 2)
    t.press("ctrl+b", "s")
    assert t.model.sync and t.focus is None and "SYNC 3 panes" in t.screen()  # keys go to every pane of the tab
    t.press("ctrl+b", "s")
    assert not t.model.sync and t.focus == ("terms", 2)
    t.press("ctrl+b", "x")
    assert t.model.tabs[0] == (False, 0, 1) and len(t.model.terms) == 3
    exit_of(t, 0)  # its shell ended: the pane closes itself
    assert t.model.tabs[0] == 1 and t.model.focus[0] == 1 and t.focus == ("terms", 0)
    exit_of(t, 1)
    exit_of(t, 3)
    assert t.running and "The last shell ended" in t.screen()  # it asks instead of vanishing
    t.click("yes")
    assert not t.running


async def wait_until(pilot, done, timeout: float = 10.0) -> None:
    """Let the app run until `done()` is true (output from real shells arrives when it arrives)."""
    deadline = time.monotonic() + timeout
    while not done():
        assert time.monotonic() < deadline, pilot.screen()
        await pilot.pause(0.02)


@needs_pty
def test_mux_sync_types_into_every_pane_of_its_tab_only(monkeypatch):
    mux = load("mux")
    monkeypatch.setattr(mux, "TerminalState", lambda **kw: TerminalState(argv=("/bin/sh",), env=CLEAN_ENV, **kw))
    first, start = mux.new_tab(mux.Mux())
    seen = {}

    def lines(model, id: int) -> str:
        return "\n".join(model.term(id).screen.lines())

    async def script(pilot):
        await pilot.press("ctrl+b", "|")  # a second shell in the first tab
        await pilot.press("ctrl+b", "s")
        assert pilot.model.group == (0, 1) and "SYNC 2 panes" in pilot.screen()
        await pilot.type("echo sync-$((1+1))")
        await pilot.press("enter")
        for id in (0, 1):
            await wait_until(pilot, lambda id=id: "sync-2" in lines(pilot.model, id))
        await pilot.press("ctrl+b", "c")  # a new tab does not inherit the sync
        assert not pilot.model.sync and pilot.model.synced == (True, False) and pilot.model.group == (2,)
        await pilot.type("echo solo-$((2+2))")
        await pilot.press("enter")
        await wait_until(pilot, lambda: "solo-4" in lines(pilot.model, 2))
        seen["solo"] = [id for id in (0, 1, 2) if "solo-4" in lines(pilot.model, id)]
        await pilot.press("ctrl+b", "1")
        assert pilot.model.sync  # back on the first tab, its sync is still on
        await pilot.press("ctrl+b", "s")
        assert pilot.model.synced == (False, False)

    App(first, mux.update, mux.view, init=start, suspend=False).run(
        autopilot=script, headless=True, size=(120, 30))
    assert seen["solo"] == [2]


# ---------------------------------------------------------------- on_exit / on_title, no update


class Shell(Model):
    term: TerminalState = TerminalState(env=CLEAN_ENV)
    status: int | None = -100
    title: str = ""


def ended(m: Shell, status: int | None) -> Shell:
    return m.set(status=status)


def renamed(m: Shell, title: str) -> Shell:
    return m.set(title=title)


def shell_view(m: Shell):
    return Terminal(m.term, on_exit=ended, on_title=renamed)


def test_new_style_terminal_updates_itself_and_calls_on_exit_and_on_title():
    t = Tester(App(Shell(term=TerminalState(env=CLEAN_ENV)), shell_view), (40, 6))
    session = t.model.term.session
    assert session.widget is not None and t.focus == ("term",)
    session.screen.feed("\x1b]0;my shell\x07hello")
    t.send(output(session))
    assert t.model.title == "my shell" and t.model.term.version == 1 and "hello" in t.screen()
    t.send(output(session))
    assert t.model.term.version == 2 and t.model.title == "my shell"  # on_title only when it changes
    t.send(exited(session, 3))
    assert t.model.status == 3 and t.model.term.exited


def test_new_style_terminal_keeps_tab_but_not_its_escape_key():
    state = TerminalState()
    assert state.keeps == ("tab",) and not state.handles(Key("ctrl+\\"))


@needs_pty
def test_new_style_terminal_runs_a_child_with_no_update():
    async def script(pilot):
        await pilot.pause(0.1)
        await pilot.type("abc")
        await pilot.press("enter")
        await pilot.wait_for("abc\nabc")
        await pilot.press("ctrl+d")
        deadline = time.monotonic() + 5
        while pilot.model.status == -100:
            if time.monotonic() > deadline:
                raise TimeoutError(pilot.screen())
            await pilot.pause(0.02)

    model = Shell(term=TerminalState(argv=("cat",), env=CLEAN_ENV))
    final = App(model, shell_view, init=model.term.start()).run(
        autopilot=script, headless=True, size=(40, 8))
    assert final.status == 0 and final.term.exited
