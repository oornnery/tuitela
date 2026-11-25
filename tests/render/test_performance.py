"""Performance paths that must not change the output: redraw skipping and the Text wrap cache."""

import random

import pytest

from tuitela import App, Col, Model, Text, Update, confirm, quit, toast
from tuitela.core.app import Resize
from tuitela.render.buffer import Buffer
from tuitela.render.geometry import Rect
from tuitela.render.node import TEXT_LAYOUT_CACHE, _text_layout, render_to_string
from tuitela.render.style import color_mode, default_border, set_border, set_color_mode
from tuitela.render.text import wrap_ranges
from tuitela.render.theme import SetTheme, current_theme, set_theme


class Counter(Model):
    count: int = 0


def make_app(frames: list[int]) -> App:
    update = Update()
    update.key("+")(lambda m: m.set(count=m.count + 1))
    update.key("t")(lambda m: (m, toast("hello", seconds=0.05)))
    update.key("c")(lambda m: (m, confirm("sure?")))
    update.key("b")(lambda m: set_border("heavy") or m)  # changes the screen without changing the model
    update.key("m")(lambda m: set_color_mode("16" if color_mode() != "16" else "256") or m)
    update.key("q")(quit)

    def view(m: Counter):
        frames.append(m.count)
        return Col(Text(f"count {m.count}"))

    return App(Counter(), update, view, theme="tokyo-night")


def run(frames: list[int], script) -> App:
    app = make_app(frames)
    app.run(autopilot=script, headless=True, size=(40, 10))
    return app


def test_noop_messages_do_not_rebuild_the_view():
    frames: list[int] = []

    async def script(pilot):
        start = len(frames)
        await pilot.press("x", "y", "z")  # no handler: same model
        await pilot.pause()
        assert len(frames) == start
        assert "count 0" in pilot.screen()

    run(frames, script)


def test_model_change_draws_a_frame():
    frames: list[int] = []

    async def script(pilot):
        await pilot.press("+")
        assert frames[-1] == 1
        assert "count 1" in pilot.screen()

    run(frames, script)


def test_toast_appearing_and_expiring_draws():
    frames: list[int] = []

    async def script(pilot):
        await pilot.press("t")
        assert "hello" in pilot.screen()
        await pilot.wait_for("count 0")
        for _ in range(50):
            await pilot.pause(0.02)
            if "hello" not in pilot.screen():
                break
        assert "hello" not in pilot.screen()

    run(frames, script)


def test_dialog_open_change_and_close_draw():
    frames: list[int] = []

    async def script(pilot):
        await pilot.press("c")
        assert "sure?" in pilot.screen()
        before = pilot.screen()
        await pilot.press("left")  # moves the focus inside the dialog: the model stays the same
        assert pilot.screen() != before
        await pilot.press("esc")
        assert "sure?" not in pilot.screen()

    run(frames, script)


def test_theme_resize_and_border_changes_draw():
    frames: list[int] = []
    old_border, old_theme = default_border(), current_theme()

    async def script(pilot):
        start = len(frames)
        await pilot.send(SetTheme("nord"))
        assert len(frames) == start + 1
        await pilot.send(Resize(30, 8))
        assert len(frames) == start + 2
        await pilot.press("b")
        assert len(frames) == start + 3

    try:
        run(frames, script)
    finally:
        set_border(old_border)
        set_theme(old_theme)


def test_color_mode_change_draws():
    frames: list[int] = []
    old_mode = color_mode()

    async def script(pilot):
        start = len(frames)
        await pilot.press("m")
        assert len(frames) == start + 1

    try:
        run(frames, script)
    finally:
        set_color_mode(old_mode)


def test_pilot_sync_resolves_without_a_frame():
    frames: list[int] = []

    async def script(pilot):
        start = len(frames)
        for _ in range(5):
            await pilot.pause()  # each pause waits on a Sync marker: it must resolve
        assert len(frames) == start

    run(frames, script)


TEXT = "tuitela wraps this paragraph by words and keeps the line breaks between frames " * 3


def test_text_layout_cache_is_bounded_and_reused():
    _text_layout.cache_clear()
    first = render_to_string(Text(TEXT), 23, 20)
    hits = _text_layout.cache_info().hits
    second = render_to_string(Text(TEXT), 23, 20)
    assert first == second
    assert _text_layout.cache_info().hits > hits
    assert _text_layout.cache_info().maxsize == TEXT_LAYOUT_CACHE


def test_text_layout_keys_on_width_and_wrap():
    wrapped = render_to_string(Text(TEXT), 23, 20).splitlines()
    assert [line.rstrip() for line in wrapped] == [TEXT[a:b] for a, b in wrap_ranges(TEXT, 23)]
    assert render_to_string(Text(TEXT, wrap=False), 23, 20) == TEXT[:22] + "…"
    assert Text(TEXT).measure(40) != Text(TEXT).measure(23)


def reference_put(buf: Buffer, x: int, y: int, s: str, cs, clip: Rect) -> int:
    """The cell-by-cell `Buffer.put` (one-column characters): what the fast path must match."""
    x0, y0, x1, y1 = buf._clip(clip)
    if y < y0 or y >= y1:
        return x
    opaque = cs[0] is not None and cs[1] is not None
    row = y * buf.w
    last_old = st = cs
    for c in s:
        if x >= x1:
            break
        if x < x0:
            x += 1
            continue
        i = row + x
        old = buf.styles[i]
        if not opaque and old is not last_old:
            last_old = old
            st = drawn_over(cs, old)
        buf._fix_wide(i, row)
        buf.chars[i] = c
        buf.styles[i] = st
        x += 1
    return x


def drawn_over(cs, old):
    """`cs` over `old`: a None color keeps the cell's."""
    fg, bg, flags, link = cs
    return fg if fg is not None else old[0], bg if bg is not None else old[1], flags, link


STYLES = [(None, None, 0, None), ("31", None, 1, None), (None, "44", 0, None), ("32", "40", 2, "https://x")]


def scribbled(seed: int) -> Buffer:
    rng = random.Random(seed)
    buf = Buffer(12, 3, ("37", "40", 0, None))
    for _ in range(6):
        buf.put(rng.randrange(-2, 12), rng.randrange(3), rng.choice(["界", "ab界", "x"]), rng.choice(STYLES))
    return buf


@pytest.mark.parametrize("seed", range(200))
def test_ascii_put_matches_the_cell_by_cell_put(seed):
    rng = random.Random(seed)
    fast, slow = scribbled(seed), scribbled(seed)
    for _ in range(4):
        x, y = rng.randrange(-4, 14), rng.randrange(-1, 4)
        text = "".join(rng.choice("ab -") for _ in range(rng.randrange(0, 9)))
        cs = rng.choice(STYLES)
        clip = Rect(rng.randrange(-1, 6), rng.randrange(-1, 2), rng.randrange(0, 14), rng.randrange(0, 4))
        assert fast.put(x, y, text, cs, clip) == reference_put(slow, x, y, text, cs, clip)
        assert fast.chars == slow.chars
        assert fast.styles == slow.styles
