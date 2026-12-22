"""`scroll_diff`: a scrolled band of rows moves in the terminal (DECSTBM + CSI S/T); the screen must end up the
same as with the plain `diff`, and anything that is not such a shift must be a plain diff."""

import asyncio
import re
from itertools import pairwise

from vt import Screen

from tuitela import App, Col, Log, LogState, Model, Row, Table, Text, Update, Viewport
from tuitela.core.terminal import HeadlessTerminal
from tuitela.render.buffer import Buffer, changed_rows, diff, scroll_diff
from tuitela.render.node import render
from tuitela.render.style import Style, cell_style

W, H = 40, 12
SCROLL_REGION = "r\x1b["
SCROLL_SEQUENCE = re.compile(r"\x1b\[\d*(;\d*)?r|\x1b\[\d+[ST]")  # DECSTBM, CSI S, CSI T


def chat(offset: int, width: int = W, height: int = H):
    lines = [Text((f"user-{i % 3}", "bold $primary"), f" message number {i} 本", style="$muted") for i in range(80)]
    return Col(Text(f"header {offset}"), Viewport(Col(*lines), offset, anchor="bottom", grow=1),
               Text("footer", style="$success"))


def replay(frames: list[Buffer], step) -> tuple[Screen, int]:
    """Screen after sending every frame through `step(prev, cur)`, and the bytes it took."""
    screen, prev, sent = Screen(frames[0].w, frames[0].h), None, 0
    for buf in frames:
        out = step(prev, buf)
        screen.feed(out)
        sent += len(out.encode())
        prev = buf
    return screen, sent


def check_same_screen(frames: list[Buffer]) -> tuple[int, int]:
    """Replay with both diffs, comparing the screens after every frame with each other and with a fresh full
    redraw of that frame (so both diffs cannot be wrong the same way). The bytes each one sent."""
    plain, scrolled = Screen(frames[0].w, frames[0].h), Screen(frames[0].w, frames[0].h)
    plain_bytes = scrolled_bytes = 0
    prev = None
    for buf in frames:
        a, b = diff(prev, buf), scroll_diff(prev, buf)
        plain.feed(a)
        scrolled.feed(b)
        plain_bytes, scrolled_bytes = plain_bytes + len(a.encode()), scrolled_bytes + len(b.encode())
        fresh = Screen(buf.w, buf.h)
        fresh.feed(diff(None, buf))
        assert scrolled.cells() == plain.cells() == fresh.cells()
        prev = buf
    return plain_bytes, scrolled_bytes


def test_scrolling_a_viewport_moves_the_rows_and_sends_less():
    frames = [render(chat(offset), W, H) for offset in (0, 1, 2, 3, 5, 9, 8, 6, 2, 2, 0)]
    plain_bytes, scrolled_bytes = check_same_screen(frames)
    assert scrolled_bytes < plain_bytes * 0.7
    assert SCROLL_REGION in scroll_diff(frames[0], frames[1])


def test_the_screen_matches_a_full_redraw():
    frames = [render(chat(offset), W, H) for offset in range(6)]
    screen, _ = replay(frames, scroll_diff)
    fresh = Screen(W, H)
    fresh.feed(diff(None, frames[-1]))
    assert screen.cells() == fresh.cells()


def test_a_scroll_with_links_and_backgrounds_is_the_same():
    def view(offset: int):
        lines = [Text((f"link {i}", Style(fg="$primary", underline=True, link=f"https://x.dev/{i}")), f" row {i}",
                      style="on $surface") for i in range(40)]
        return Viewport(Col(*lines), offset)

    frames = [render(view(offset), W, H) for offset in (0, 3, 1, 1, 7)]
    check_same_screen(frames)


def test_a_change_that_is_not_a_full_width_shift_is_a_plain_diff():
    def view(offset: int):  # the scrolled area shares its rows with a column that does not move
        lines = [Text(f"line {i}") for i in range(40)]
        fixed = Col(*(Text(f"fixed {i}") for i in range(H)), width=12)
        return Row(fixed, Viewport(Col(*lines), offset, grow=1))

    a, b = render(view(0), W, H), render(view(1), W, H)
    assert scroll_diff(a, b) == diff(a, b)
    check_same_screen([a, b])


def test_shifted_rows_that_also_change_are_fixed_after_the_scroll():
    base = cell_style("$fg", "$bg", 0)
    a, b = Buffer(W, H, base), Buffer(W, H, base)
    for y in range(H):
        a.put(0, y, f"row {y:02d} " + "x" * (y % 7), base)
    for y in range(H - 2):  # moved up by 2, with a changed cell in the middle and a new bottom
        b.put(0, y, f"row {y + 2:02d} " + "x" * ((y + 2) % 7), base)
    b.put(3, 4, "!", cell_style("$error", None, 0))
    b.put(0, H - 1, "new bottom", base)
    out = scroll_diff(a, b)
    assert "\x1b[2S" in out
    check_same_screen([a, b])


def test_the_first_frame_and_a_resize_are_full_frames():
    a, b = render(chat(0), W, H), render(chat(1, W + 2), W + 2, H)
    assert scroll_diff(None, a) == diff(None, a)
    assert scroll_diff(a, b) == diff(a, b)


class ChatModel(Model):
    offset: int = 0


def test_the_app_scrolls_the_terminal_and_the_screen_is_right():
    update = Update()

    @update.key("up")
    def older(m: ChatModel) -> ChatModel:
        return m.set(offset=m.offset + 1)

    async def script(pilot) -> None:
        for _ in range(4):
            await pilot.press("up")

    app = App(ChatModel(), update, lambda m: chat(m.offset))
    term = HeadlessTerminal((W, H))
    asyncio.run(app._main(script, term))
    output = "".join(term.output)
    assert SCROLL_REGION in output
    screen = Screen(W, H)
    screen.feed(output)
    fresh = Screen(W, H)
    assert app._last is not None
    fresh.feed(diff(None, app._last))
    assert screen.cells() == fresh.cells()


def test_diff_with_the_changed_rows_given_sends_the_same_bytes():
    frames = [render(chat(offset), W, H) for offset in (0, 1, 1, 4)]
    for prev, cur in pairwise(frames):
        assert diff(prev, cur, changed_rows(prev.chars, prev.styles, cur)) == diff(prev, cur)


def newest_on_top(newest: int, rows: int = 10, height: int = 24):
    """A small table listing the newest job first, under a title and above static text."""
    jobs = [(str(i), f"job {i}", ("done", "running")[i % 2]) for i in range(newest, newest - rows, -1)]
    static = [Text(f"static line {i}", style="$muted") for i in range(height - rows - 3)]
    return Col(Text("Recent jobs", style="bold $primary"), Table(jobs, columns=("id", "name", "status")), *static)


def test_a_small_band_shifting_by_one_row_is_a_plain_diff():
    a, b = render(newest_on_top(20), 80, 24), render(newest_on_top(21), 80, 24)
    out = scroll_diff(a, b)
    assert SCROLL_SEQUENCE.search(out) is None
    assert out == diff(a, b)
    check_same_screen([a, b])


def test_a_log_filling_the_screen_scrolls_the_terminal():
    log = LogState()
    for i in range(30):
        log = log.write(f"line {i} " + "word " * (i % 9))
    a, b = render(Log(log), 80, 24), render(Log(log.write("one more")), 80, 24)
    assert SCROLL_REGION in scroll_diff(a, b)
    check_same_screen([a, b])
