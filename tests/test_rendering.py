from tuitela import (
    Box,
    Buffer,
    Col,
    Field,
    Key,
    List,
    ListState,
    Row,
    Spacer,
    Style,
    Table,
    Text,
    render,
    render_to_string,
)
from tuitela.core.keys import KeyParser
from tuitela.render.buffer import diff
from tuitela.render.node import Rect
from tuitela.render.text import str_width, truncate, wrap

text = Text


def test_box_with_border_and_padding():
    node = Box("hi", border="rounded", padding=(0, 1))
    assert render_to_string(node, 6, 3) == "╭────╮\n│ hi │\n╰────╯"


def test_row_grow_splits_free_space():
    node = Row(text("a"), Spacer(), text("b"))
    assert render_to_string(node, 5, 1) == "a   b"


def test_col_gap_and_grow():
    node = Col(text("head"), Col(grow=1), text("foot"))
    assert render_to_string(node, 4, 4).split("\n") == ["head", "", "", "foot"]


def test_wrap_and_truncate():
    assert wrap("an item here", 7) == ["an item", "here"]
    assert wrap("abcdefghij", 4) == ["abcd", "efgh", "ij"]
    assert truncate("abcdef", 4) == "abc…"


def test_wide_chars():
    assert str_width("日本") == 4
    assert str_width("🚀x") == 3
    buf = render(text("日本x"), 5, 1)
    assert buf.lines() == ["日本x"]
    # overwriting half of a wide character leaves no garbage
    buf.put(1, 0, "Z", (None, None, 0, None))
    assert buf.lines() == [" Z本x"]


def test_text_align():
    assert render_to_string(text("ab", align="right"), 5, 1) == "   ab"
    assert render_to_string(text("ab", align="center"), 6, 1) == "  ab"


def test_list_scrolls_to_selection():
    lv = List(ListState(tuple(f"item {i}" for i in range(10)), 7))
    lines = render_to_string(lv, 12, 3).split("\n")
    assert lines[-1].startswith("› item 7")
    assert "item 5" in lines[0]


def test_table():
    t = Table([["1", "x"], ["22", "y"]], columns=["a", "bb"])
    out = render_to_string(t, 10, 4).split("\n")
    assert out[0] == "a   bb"
    assert out[2] == "1   x"


def test_diff_only_writes_changes():
    a = render(text("hello"), 10, 2)
    b = render(text("hallo"), 10, 2)
    out = diff(a, b)
    assert "a" in out and "hello" not in out and "llo" not in out
    assert diff(b, b) == ""


def test_diff_full_frame_when_size_changes():
    a = Buffer(5, 1)
    b = render(text("xy"), 6, 1)
    assert "xy" in diff(a, b)


def test_colors_produce_sgr():
    b = render(text("x", style=Style(fg="#ff0000", bold=True)), 1, 1)
    assert "\x1b[0;38;2;255;0;0;1m" in diff(None, b)


def test_box_bg_inherited_by_text():
    b = render(Box(text("x", style="#ffffff"), style="on #000000"), 3, 1)
    fg, bg, _, _ = b.styles[0]
    assert fg == "38;2;255;255;255" and bg == "48;2;0;0;0"


def test_key_parser():
    p = KeyParser()
    keys = p.feed(b"a\x1b[A\x1b[1;5C\r\x7f\x03\x1b\x1b[Z")
    names = [getattr(k, "name", k) for k in keys]
    assert names == ["a", "up", "ctrl+right", "enter", "backspace", "ctrl+c", "esc", "shift+tab"]
    # utf-8 split across reads
    data = "ç".encode()
    assert p.feed(data[:1]) == []
    assert p.feed(data[1:]) == [Key("ç")]


def test_key_match():
    match Key("+"):
        case Key("+"):
            ok = True
        case _:
            ok = False
    assert ok


def test_edit():
    f = Field()
    for name in ("a", "b", "left", "x"):
        f = f.handle(Key(name))
    assert (f.value, f.cursor) == ("axb", 2)
    f = f.handle(Key("backspace"))
    assert (f.value, f.cursor) == ("ab", 1)


def test_clip_never_writes_outside_rect():
    buf = Buffer(6, 1)
    buf.put(0, 0, "abcdef", (None, None, 0, None), Rect(1, 0, 3, 1))
    assert buf.lines() == [" bcd"]


def test_nested_layout_snapshot():
    ui = Col(
        Row(text("tuitela"), Spacer(), text("v0")),
        Row(
            Box("one", border="square", grow=1),
            Box("two", border="square", grow=1),
            grow=1,
        ),
    )
    assert render_to_string(ui, 12, 4) == (
        "tuitela   v0\n"
        "┌────┐┌────┐\n"
        "│one ││two │\n"
        "└────┘└────┘"
    )


def _apply(ansi: str, lines: list[str], w: int) -> list[str]:
    """Mini terminal: applies 'move cursor' and text over the lines (ignores colors)."""
    import re

    from tuitela.render.text import char_width

    grid = [list(line.ljust(w)) for line in lines]
    for cells in grid:  # each wide character takes two cells
        i = 0
        while i < len(cells):
            if char_width(cells[i]) == 2:
                cells.insert(i + 1, "")
                i += 1
            i += 1
        del cells[w:]
    x = y = 0
    for m in re.finditer(r"\x1b\[(\d+);(\d+)H|\x1b\[[0-9;]*m|(.)", ansi):
        if m.group(1):
            y, x = int(m.group(1)) - 1, int(m.group(2)) - 1
        elif m.group(3):
            ch = m.group(3)
            grid[y][x] = ch
            if char_width(ch) == 2:
                grid[y][x + 1] = ""
                x += 1
            x += 1
    return ["".join(r).rstrip() for r in grid]


def test_diff_applied_to_previous_frame_gives_the_new_frame():
    import random

    rng = random.Random(7)
    words = ["tuitela", "日本", "x", "🚀ok", "", "a longer line here", "ç"]
    w, h = 24, 6
    prev = render(Col(*[text(rng.choice(words)) for _ in range(h)]), w, h)
    for _ in range(40):
        cur = render(Col(*[text(rng.choice(words), style=rng.choice(["bold", "$primary", None]))
                           for _ in range(h)]), w, h)
        assert _apply(diff(prev, cur), prev.lines(), w) == cur.lines()
        prev = cur
    assert _apply(diff(None, prev), [""] * h, w) == prev.lines()
