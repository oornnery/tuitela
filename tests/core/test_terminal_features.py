"""Terminal features: inline mode, the real cursor, suspend, focus events, kitty keyboard and kitty images."""

import re
import signal
import sys

import pytest

from tuitela import Col, Model, Text, Update, fx
from tuitela.core import terminal
from tuitela.core.app import App, Quit, run_inline
from tuitela.core.draw import KITTY_CLEAR
from tuitela.core.keys import FocusIn, FocusOut, Key, KeyParser, Paste
from tuitela.graphics.image import Bitmap, Image, kitty_bitmap_escape
from tuitela.layout.viewport import Viewport
from tuitela.render.buffer import Buffer
from tuitela.render.geometry import Rect
from tuitela.render.node import Node, render
from tuitela.widgets.dialogs.ask import confirm

# ---------------------------------------------------------------- a tiny VT screen to replay the output

_SEQ = re.compile(r"\x1b\[([?>< ]?)([\d;]*)([ -/]?)([@-~])|\x1b_.*?\x1b\\|\x1b\].*?(?:\x07|\x1b\\)|.", re.DOTALL)


class Screen:
    """Enough of a terminal to replay what the app wrote: text, CR, LF (scrolls), CUU/CUD/CHA/CUP, ED, EL.
    `lines` holds the scrollback and the screen; the screen is the last `h` lines."""

    def __init__(self, w: int, h: int, before: list[str]) -> None:
        self.w, self.h = w, h
        self.lines = [list(line.ljust(w)) for line in before] or [list(" " * w)]
        self.x = 0
        self.top = max(0, len(self.lines) - h)  # first screen line
        self.y = len(self.lines) - 1 - self.top  # the cursor is on the last line written
        self.cursor_visible = False

    def _line(self) -> list[str]:
        while self.top + self.y >= len(self.lines):
            self.lines.append(list(" " * self.w))
        return self.lines[self.top + self.y]

    def _lf(self) -> None:
        if self.y == self.h - 1:
            self.top += 1
        else:
            self.y += 1
        self._line()

    def _csi(self, private: str, params: str, final: str) -> None:
        nums = [int(p) if p else 0 for p in params.split(";")] if params else []
        n = max(1, nums[0]) if nums else 1
        if private == "?" and final in "hl" and params == "25":
            self.cursor_visible = final == "h"
        elif private:
            return
        elif final == "A":
            self.y = max(0, self.y - n)
        elif final == "B":
            self.y = min(self.h - 1, self.y + n)
        elif final == "G":
            self.x = min(self.w - 1, n - 1)
        elif final == "H":
            self.y, self.x = (nums + [1, 1])[0] - 1, (nums + [1, 1])[1] - 1
        elif final == "J":
            line = self._line()
            line[self.x :] = [" "] * (self.w - self.x)
            del self.lines[self.top + self.y + 1 :]
        elif final == "K":
            self._line()[self.x :] = [" "] * (self.w - self.x)

    def feed(self, data: str) -> None:
        for m in _SEQ.finditer(data):
            text = m.group(0)
            if m.group(4):
                self._csi(m.group(1), m.group(2), m.group(4))
            elif text == "\r":
                self.x = 0
            elif text == "\n":
                self._lf()
            elif not text.startswith("\x1b") and self.x < self.w:
                self._line()[self.x] = text
                self.x += 1

    def text(self) -> list[str]:
        return ["".join(line).rstrip() for line in self.lines]


# ---------------------------------------------------------------- helpers


class Lines(Model):
    n: int = 3
    cursor: tuple | None = None


def lines_update() -> Update:
    update = Update()
    update.key("-")(lambda m: m.set(n=m.n - 1))
    update.key("+")(lambda m: m.set(n=m.n + 1))
    update.key("q")(fx.quit)
    return update


def lines_view(m: Lines):
    return Col(*(Text(f"line {i}") for i in range(m.n)))


def run_headless(app: App, script, size=(20, 10)) -> list[str]:
    """Run `app` with the autopilot `script` and return everything written to the terminal."""
    seen: list = []

    async def wrapped(pilot):
        seen.append(pilot.app._term)
        await script(pilot)

    app.run(autopilot=wrapped, headless=True, size=size)
    return seen[0].output


async def nothing(pilot):
    return None


# ---------------------------------------------------------------- inline mode


def test_inline_draws_below_the_prompt_and_leaves_the_last_frame_with_the_cursor_after_it():
    out = run_headless(App(Lines(), lines_update(), lines_view, inline=True, background=False), nothing)
    screen = Screen(20, 10, ["$ python app.py", ""])
    screen.feed("".join(out))
    assert screen.text() == ["$ python app.py", "line 0", "line 1", "line 2", ""]
    assert (screen.top + screen.y, screen.x) == (4, 0)  # on the line right after the frame
    assert all("\x1b[2J" not in o and "\x1b[?1049h" not in o for o in out)


def test_inline_shrinking_frame_clears_leftover_rows():
    async def script(pilot):
        await pilot.press("-", "-")

    out = run_headless(App(Lines(), lines_update(), lines_view, inline=True, background=False), script)
    screen = Screen(20, 10, ["$ run", ""])
    screen.feed("".join(out))
    assert screen.text() == ["$ run", "line 0", ""]


def test_inline_growing_frame_at_the_bottom_scrolls_the_prompt_up():
    async def script(pilot):
        await pilot.press("+", "+")

    out = run_headless(App(Lines(n=1), lines_update(), lines_view, inline=True, background=False), script,
                       size=(20, 4))
    screen = Screen(20, 4, ["a", "b", "c", ""])  # the prompt line is the last row of the screen
    screen.feed("".join(out))
    assert screen.text() == ["a", "b", "c", "line 0", "line 1", "line 2", ""]


def test_inline_fixed_height_and_redraw_in_place_after_resize():
    async def script(pilot):
        pilot.app._term.resize(16, 10)
        await pilot.press("-")

    out = run_headless(App(Lines(), lines_update(), lines_view, inline=2, background=False), script)
    screen = Screen(20, 10, ["$ run", ""])
    screen.feed("".join(out))
    assert screen.text() == ["$ run", "line 0", "line 1", ""]


def test_inline_dialog_grows_the_area_and_the_answer_ends_the_app():
    update = lines_update()
    update.key("d")(lambda m: (m, confirm("Delete?")))

    async def script(pilot):
        await pilot.press("d")
        assert "Delete?" in pilot.screen() and pilot.app._last.h > 3

    App(Lines(), update, lines_view, inline=True).run(autopilot=script, headless=True, size=(70, 30))


def test_inline_rejects_the_mouse_and_bad_heights():
    with pytest.raises(ValueError, match="mouse"):
        App(Lines(), lines_update(), lines_view, inline=True, mouse=True)
    with pytest.raises(ValueError, match="inline"):
        App(Lines(), lines_update(), lines_view, inline=0)
    assert App(Lines(), lines_update(), lines_view, inline=True).mouse is False
    assert App(Lines(), lines_update(), lines_view).mouse is True


def test_quit_with_a_model_makes_it_the_final_one():
    update = Update()

    @update.key("enter")
    def done(m):
        raise Quit(m.set(n=42))

    async def script(pilot):
        await pilot.press("enter")

    final = App(Lines(), update, lines_view).run(autopilot=script, headless=True)
    assert final.n == 42


def test_run_inline_builds_an_inline_app_without_background(monkeypatch):
    seen = []
    monkeypatch.setattr(App, "run", lambda self: seen.append(self) or self.model)
    assert run_inline(Lines(), lines_update(), lines_view, height=4) == Lines()
    assert seen[0].inline == 4 and seen[0].background is False and seen[0].mouse is False


def test_inline_terminal_neither_clears_nor_switches_screen():
    term = object.__new__(terminal.PosixTerminal)
    terminal._Base.__init__(term, True, False, False, inline=True)
    assert term._enter_seq() == "\x1b[?25l\x1b[?2004h"
    assert term._exit_seq() == "\x1b[?2004l\x1b[0m\x1b[?25h"


# ---------------------------------------------------------------- real cursor


class CursorAt(Node):
    __slots__ = ("at",)

    def __init__(self, at: tuple | None, **layout) -> None:
        super().__init__(**layout)
        self.at = at

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        buf.put(rect.x, rect.y, "abc", (None, None, 0, None), rect)
        if self.at is not None:
            buf.cursor = (rect.x + self.at[0], rect.y, *self.at[1:])


def cursor_update() -> Update:
    update = Update()
    update.key("h")(lambda m: m.set(cursor=None))
    update.key("b")(lambda m: m.set(cursor=(1, "bar")))
    return update


def test_app_shows_the_cursor_where_the_widget_asks_and_hides_it_after():
    async def script(pilot):
        await pilot.press("b")
        await pilot.press("h")

    out = "".join(run_headless(App(Lines(cursor=(2,)), cursor_update(), lambda m: CursorAt(m.cursor)), script))
    first, second, third = out.split("\x1b[?2026h")[1:]
    assert first.endswith("\x1b[1;3H\x1b[?25h\x1b[?2026l")
    assert second == "\x1b[1;2H\x1b[5 q\x1b[?25h\x1b[?2026l"  # moved and became a bar, no cell changed
    assert third == "\x1b[?25l\x1b[?2026l\x1b[0 q"  # hidden, then the shape is reset on exit


def beating_update() -> Update:
    update = Update()
    update.key("+")(lambda m: m.set(n=m.n + 1))
    update.key("b")(lambda m: m.set(cursor=(1, "bar")))
    update.key("u")(lambda m: m.set(cursor=(1, "underline")))
    update.key("x")(lambda m: m.set(cursor=None))
    return update


def beating_view(m: Lines):
    return Col(Text(f"tick {m.n}"), CursorAt(m.cursor))


def frames(script, cursor=(1, "bar")) -> list[str]:
    out = "".join(run_headless(App(Lines(cursor=cursor), beating_update(), beating_view), script))
    return out.split("\x1b[?2026h")[1:]


async def beat_twice(pilot):
    await pilot.press("+")
    await pilot.press("+")


def test_a_frame_that_writes_cells_hides_the_visible_cursor_first_and_shows_it_at_the_end():
    _, second, _ = frames(beat_twice)
    assert second.startswith("\x1b[?25l")
    assert second.index("\x1b[?25l") < second.index("3")  # only the digit changed
    assert second.endswith("\x1b[2;2H\x1b[?25h\x1b[?2026l")


def test_the_cursor_shape_is_sent_once_not_with_every_frame_that_writes_cells():
    first, second, third = frames(beat_twice)
    assert "\x1b[5 q" in first
    assert " q" not in second and " q" not in third.split("\x1b[?2026l")[0]


def test_the_cursor_shape_is_sent_again_when_it_changes():
    async def script(pilot):
        await pilot.press("+")
        await pilot.press("u")

    _, second, third = frames(script)
    assert " q" not in second
    assert "\x1b[3 q" in third


def test_a_frame_without_a_cursor_has_no_cursor_sequence():
    out = "".join(frames(beat_twice, cursor=None)[:-1])
    assert "\x1b[?25" not in out and " q" not in out


def test_without_a_cursor_nothing_about_it_is_written():
    out = "".join(run_headless(App(Lines(), lines_update(), lines_view), nothing))
    assert "\x1b[?25" not in out and " q" not in out


def test_cursor_survives_viewport_blit_translated_and_drops_when_clipped():
    rows = [Text(f"row {i}") for i in range(10)]
    buf = render(Viewport(Col(*rows[:4], CursorAt((2,)), *rows[4:]), offset=3), 20, 3)
    assert buf.cursor == (2, 1)  # content row 4, scrolled by 3
    hidden = render(Viewport(Col(*rows[:4], CursorAt((2,)), *rows[4:]), offset=6), 20, 3)
    assert hidden.cursor is None


def test_cursor_from_a_float():
    class Opens(Node):
        def _measure(self, max_w):
            return max_w, 1

        def _render(self, buf, rect):
            buf.float(CursorAt((1, "underline")), Rect(rect.x + 4, rect.y + 1, 6, 1))

    assert render(Opens(), 20, 5).cursor == (5, 1, "underline")


def test_bad_cursor_shape_is_an_error():
    with pytest.raises(ValueError, match="shape"):
        App(Lines(cursor=(1, "beam")), cursor_update(), lambda m: CursorAt(m.cursor)).run(
            autopilot=nothing, headless=True)


# ---------------------------------------------------------------- suspend


@pytest.mark.skipif(sys.platform == "win32", reason="termios, tty and SIGTSTP exist only on POSIX")
def test_posix_suspend_restores_the_terminal_stops_and_takes_it_back(monkeypatch):
    calls = []
    term = object.__new__(terminal.PosixTerminal)
    terminal._Base.__init__(term, True, True, False, focus=True, kitty_keys=True)
    term.fd_in, term._saved = 0, ["saved"]
    monkeypatch.setattr(term, "write", lambda s: calls.append(("write", s)))
    monkeypatch.setattr(terminal.os, "set_blocking", lambda fd, on: calls.append(("blocking", on)))
    monkeypatch.setattr(terminal.termios, "tcsetattr", lambda fd, when, attrs: calls.append(("cooked", attrs)))
    monkeypatch.setattr(terminal.tty, "setraw", lambda fd: calls.append(("raw",)))
    monkeypatch.setattr(terminal.os, "kill", lambda pid, sig: calls.append(("kill", sig)))
    term.suspend()
    assert calls == [
        ("write", term._exit_seq()), ("blocking", True), ("cooked", ["saved"]), ("kill", signal.SIGTSTP),
        ("raw",), ("blocking", False), ("write", term._enter_seq())]
    assert term._exit_seq().startswith("\x1b[<u\x1b[?1004l\x1b[?1006l")
    assert term._exit_seq().endswith("\x1b[?25h\x1b[?1049l")
    assert term._enter_seq() == ("\x1b[?1049h\x1b[?25l\x1b[?2004h\x1b[?1000h\x1b[?1002h\x1b[?1006h"
                                 "\x1b[?1004h\x1b[>1u\x1b[2J")


def test_enter_and_exit_sequences_are_unchanged_with_the_new_features_off():
    term = object.__new__(terminal.PosixTerminal)
    terminal._Base.__init__(term, True, True, False)
    assert term._enter_seq() == "\x1b[?1049h\x1b[?25l\x1b[?2004h\x1b[?1000h\x1b[?1002h\x1b[?1006h\x1b[2J"
    assert term._exit_seq() == "\x1b[?1006l\x1b[?1002l\x1b[?1000l\x1b[?2004l\x1b[0m\x1b[?25h\x1b[?1049l"
    assert terminal.WindowsTerminal.can_suspend is False and terminal.PosixTerminal.can_suspend is True


def test_ctrl_z_suspends_and_redraws_the_whole_frame():
    keys = []
    update = lines_update()
    update.key("ctrl+z")(lambda m: keys.append("ctrl+z") or m)
    term_seen = []

    async def script(pilot):
        term_seen.append(pilot.app._term)
        before = len(pilot.app._term.output)
        await pilot.press("ctrl+z")
        assert pilot.app._term.suspended == 1
        assert "line 2" in "".join(pilot.app._term.output[before:])  # every cell drawn again

    App(Lines(), update, lines_view).run(autopilot=script, headless=True)
    assert keys == []

    async def opted_out(pilot):
        await pilot.press("ctrl+z")
        assert pilot.app._term.suspended == 0

    App(Lines(), update, lines_view, suspend=False).run(autopilot=opted_out, headless=True)
    assert keys == ["ctrl+z"]


def test_ctrl_z_inline_leaves_the_frame_and_starts_a_new_area():
    async def script(pilot):
        await pilot.press("ctrl+z")

    out = run_headless(App(Lines(n=1), lines_update(), lines_view, inline=True, background=False), script)
    screen = Screen(20, 10, ["$ run", ""])
    screen.feed("".join(out))
    assert screen.text() == ["$ run", "line 0", "line 0", ""]  # the shell would print between the two


# ---------------------------------------------------------------- focus events


def test_focus_events_reach_update():
    update = Update()
    update.on(FocusIn)(lambda m: m.set(n=1))
    update.on(FocusOut)(lambda m: m.set(n=0))

    async def script(pilot):
        pilot.app._term.feed(b"\x1b[O")
        await pilot.pause()
        assert pilot.model.n == 0
        pilot.app._term.feed(b"\x1b[I")
        await pilot.pause()
        assert pilot.model.n == 1

    App(Lines(), update, lines_view, focus_events=True).run(autopilot=script, headless=True)


def test_focus_is_off_by_default_and_on_when_asked():
    term = object.__new__(terminal.PosixTerminal)
    terminal._Base.__init__(term, True, False, False, focus=True)
    assert "\x1b[?1004h" in term._enter_seq() and "\x1b[?1004l" in term._exit_seq()
    assert App(Lines(), lines_update(), lines_view).focus_events is False


# ---------------------------------------------------------------- kitty keyboard protocol


@pytest.mark.parametrize(("data", "name"), [
    (b"\x1b[99;5u", "ctrl+c"),
    (b"\x1b[122;5u", "ctrl+z"),
    (b"\x1b[105;5u", "ctrl+i"),
    (b"\t", "tab"),
    (b"\x1b[9;2u", "shift+tab"),
    (b"\x1b[13u", "enter"),
    (b"\x1b[13;5u", "ctrl+enter"),
    (b"\x1b[13;2u", "shift+enter"),
    (b"\x1b[127;5u", "ctrl+backspace"),
    (b"\x1b[127;3u", "alt+backspace"),
    (b"\x1b[97;6u", "ctrl+shift+a"),
    (b"\x1b[97;7u", "ctrl+alt+a"),
    (b"\x1b[97;3u", "alt+a"),
    (b"\x1b[97;4u", "alt+A"),
    (b"\x1b[97;2u", "A"),
    (b"\x1b[49;5u", "ctrl+1"),
    (b"\x1b[27u", "esc"),
    (b"\x1b[27;3u", "alt+esc"),
    (b"\x1b[32;5u", "ctrl+space"),
    (b"\x1b[32u", " "),
    (b"\x1b[99;69u", "ctrl+c"),  # caps lock (bit 64) is ignored
    (b"\x1b[99;133u", "ctrl+c"),  # num lock (bit 128) is ignored
    (b"\x1b[97:65;6u", "ctrl+shift+a"),  # alternate key codes after ':' are ignored
    (b"\x1b[57414u", "enter"),  # keypad enter
    (b"\x1b[1;5A", "ctrl+up"),
    (b"\x1b[1;6D", "ctrl+shift+left"),
    (b"\x1b[3;5~", "ctrl+delete"),
    (b"\x1b[1;2P", "shift+f1"),
    (b"\x1b[13~", "f3"),  # kitty sends F3 as CSI 13 ~
    (b"\x1b[13;5~", "ctrl+f3"),
])
def test_kitty_csi_u_names_follow_the_key_convention(data, name):
    assert KeyParser().feed(data) == [Key(name)]


@pytest.mark.parametrize(("data", "names"), [
    (b"\x1b[A\x1b[B\x1b[C\x1b[D", ["up", "down", "right", "left"]),
    (b"\x1b[1;5C\x1b[Z\x1bOP\x1b[3~\x1b[5~", ["ctrl+right", "shift+tab", "f1", "delete", "pgup"]),
    (b"\x1b", ["esc"]),
    (b"\x1ba\x1b\x7f\x7f\x08\x03\x1a\r\t\x00", ["alt+a", "alt+backspace", "backspace", "backspace", "ctrl+c",
                                                "ctrl+z", "enter", "tab", "ctrl+space"]),
    (b"q\xc3\xa9", ["q", "é"]),
])
def test_legacy_sequences_keep_working(data, names):
    parser = KeyParser()
    assert parser.feed(data) + parser.flush() == [Key(n) for n in names]


def test_private_replies_are_not_keys():
    assert KeyParser().feed(b"\x1b[?1u\x1b[>1u") == []


@pytest.mark.parametrize("data", [b"\x1b[99;5u", b"\x1b[1;5A", b"\x1b[<0;5;3M", b"\x1b[13;2u"])
def test_a_sequence_split_across_reads_is_joined(data):
    whole = KeyParser().feed(data)
    for cut in range(1, len(data)):
        parser = KeyParser()
        assert parser.feed(data[:cut]) + parser.feed(data[cut:] + b"x") == [*whole, Key("x")], cut


def test_split_paste_start_and_lone_esc():
    parser = KeyParser()
    assert parser.feed(b"\x1b[20") == []
    assert parser.feed(b"0~hi\x1b[201~") == [Paste("hi")]
    parser = KeyParser()
    assert parser.feed(b"\x1b") == [] and parser.flush() == [Key("esc")]  # the App flushes after ESC_DELAY


def test_unterminated_garbage_does_not_block_input_forever():
    parser = KeyParser()
    assert parser.feed(b"\x1b[" + b"1" * 80) != []


def test_kitty_keyboard_is_pushed_and_popped_around_the_session():
    term = object.__new__(terminal.PosixTerminal)
    terminal._Base.__init__(term, True, False, False, kitty_keys=True)
    assert term._enter_seq().index("\x1b[>1u") > term._enter_seq().index("\x1b[?1049h")
    assert term._exit_seq().startswith("\x1b[<u") and term._exit_seq().endswith("\x1b[?1049l")
    assert App(Lines(), lines_update(), lines_view).kitty_keys is True


# ---------------------------------------------------------------- kitty graphics


RED = Bitmap.from_rows([[(255, 0, 0)] * 4] * 4)
BLUE = Bitmap.from_rows([[(0, 0, 255)] * 4] * 4)


class Pic(Model):
    bmp: Bitmap | None = None
    other: int = 0


def pic_update() -> Update:
    update = Update()
    update.key("x")(lambda m: m.set(other=m.other + 1))
    update.key("b")(lambda m: m.set(bmp=BLUE))
    update.key("n")(lambda m: m.set(bmp=None))
    return update


def pic_view(m: Pic):
    return Col(Text(f"other {m.other}"), Image(m.bmp, protocol="kitty") if m.bmp is not None else Text(""))


def test_kitty_image_reserves_cells_and_registers_the_payload():
    buf = render(Image(RED, protocol="kitty"), 10, 5)
    assert buf.overlays == [(0, 0, kitty_bitmap_escape(RED, 4, 2))]
    assert buf.overlays[0][2].startswith("\x1b_Ga=T,f=32,o=z,s=4,v=4,c=4,r=2,C=1,q=2,m=0;")
    assert buf.chars[:4] == [" "] * 4
    assert render(Image(RED), 10, 5).overlays == []  # half-block stays the default


def test_kitty_auto_detects_the_terminal(monkeypatch):
    for name in ("KITTY_WINDOW_ID", "TERM", "TERM_PROGRAM"):
        monkeypatch.delenv(name, raising=False)
    assert render(Image(RED, protocol="auto"), 10, 5).overlays == []
    monkeypatch.setenv("TERM_PROGRAM", "WezTerm")
    assert len(render(Image(RED, protocol="auto"), 10, 5).overlays) == 1


def test_kitty_payload_is_written_once_per_change():
    red = kitty_bitmap_escape(RED, 4, 2)
    blue = kitty_bitmap_escape(BLUE, 4, 2)

    async def script(pilot):
        await pilot.press("x", "x")
        await pilot.press("b")
        pilot.app._term.resize(30, 10)
        await pilot.pause()
        await pilot.press("n")

    out = "".join(run_headless(App(Pic(bmp=RED), pic_update(), pic_view), script, size=(20, 10)))
    assert out.count(red) == 1 and out.count(blue) == 2  # blue again after the resize redraw
    assert out.count(KITTY_CLEAR) == 4  # first frame, the switch, the resize, the removal
    assert f"\x1b[2;1H{red}" in out


def test_overlays_follow_a_viewport_and_drop_when_clipped():
    rows = [Text(f"row {i}") for i in range(10)]
    buf = render(Viewport(Col(*rows[:4], Image(RED, protocol="kitty"), *rows[4:]), offset=3), 20, 4)
    assert [(x, y) for x, y, _ in buf.overlays] == [(0, 1)]
    gone = render(Viewport(Col(*rows[:4], Image(RED, protocol="kitty"), *rows[4:]), offset=8), 20, 3)
    assert gone.overlays == []


def test_inline_draws_the_final_model_before_leaving():
    update = Update()

    @update.key("enter")
    def done(m):
        raise Quit(m.set(n=1))

    async def script(pilot):
        await pilot.press("enter")

    out = run_headless(App(Lines(), update, lines_view, inline=True, background=False), script)
    screen = Screen(20, 10, ["$ run", ""])
    screen.feed("".join(out))
    assert screen.text() == ["$ run", "line 0", ""]
