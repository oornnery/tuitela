"""Soft wrapping: a long line wrapped in pieces and after edits agrees with the same line wrapped whole."""

import random

import pytest

from tuitela import Field, Key, TextArea
from tuitela.core import state
from tuitela.core.state import lines_of
from tuitela.render.node import render
from tuitela.render.text import str_width
from tuitela.widgets.input import wrap
from tuitela.widgets.input.wrap import WrapRow, row_starts, screen_rows, wrap_starts, wrap_top

ALPHABETS = ("ab ", "abcdefg ", "abé ", "a漢 ", "漢字 é", "ae\u0301\u200b ", "\u0301a漢 ")


@pytest.fixture
def every_line_is_long(monkeypatch):
    monkeypatch.setattr(state, "LINES_CACHED_FROM", 0)
    monkeypatch.setattr(wrap, "LINES_CACHED_FROM", 0)
    monkeypatch.setattr(wrap, "WRAP_CHUNK", 5)
    monkeypatch.setattr(state, "_lines", {})


def whole_rows(text: str, width: int) -> list[WrapRow]:
    rows, start = [], 0
    for n, line in enumerate(text.split("\n")):
        starts = wrap_starts(line, width)
        rows += [WrapRow(n, start, start + len(line), a, b)
                 for a, b in zip(starts, [*starts[1:], len(line)], strict=True)]
        start += len(line) + 1
    return rows


def expected_rows(text: str, first: int, line: int, col: int, width: int, height: int) -> list[WrapRow]:
    rows = [r for r in whole_rows(text, width) if r.line >= first]
    here = max(i for i, r in enumerate(rows) if r.line == line and r.a <= col)
    top = max(0, here - height + 1)
    return rows[top : top + height]


def test_no_row_is_wider_than_the_width():
    rng = random.Random(5)
    for _ in range(600):
        line = "".join(rng.choice(rng.choice(ALPHABETS)) for _ in range(rng.randint(0, 40)))
        width = rng.randint(3, 9)
        starts = wrap_starts(line, width)
        assert all(str_width(line[a:b]) < width for a, b in zip(starts, [*starts[1:], None], strict=True)), line


@pytest.mark.parametrize("letters", ALPHABETS)
def test_rows_kept_through_random_edits_agree_with_wrapping_the_whole_text(letters, every_line_is_long):
    rng = random.Random(9)
    for _ in range(40):
        text = "".join(rng.choice(letters * 6 + "\n") for _ in range(rng.randint(0, 120)))
        field = Field(text, multiline=True)
        lines_of(field.content)
        width, height = rng.randint(1, 12), rng.randint(1, 7)
        for _ in range(25):
            a = rng.randint(0, len(text))
            b = min(len(text), a + rng.choice([0, 0, 1, 8]))
            inserted = "".join(rng.choice(letters * 3 + "\n") for _ in range(rng.choice([0, 1, 1, 6])))
            field = field._splice(a, b, inserted)
            text = text[:a] + inserted + text[b:]
            index = lines_of(field.content)
            line = index.line_of(field.cursor)
            col = field.cursor - index.start(line)
            first = rng.randint(max(0, line - height + 1), line)
            assert screen_rows(index, first, line, col, width, height) == \
                expected_rows(text, first, line, col, width, height)
            assert len(index.wraps) <= state.WRAPS_KEPT


def test_the_top_line_moves_only_as_much_as_the_cursor_row_needs(every_line_is_long):
    rng = random.Random(2)
    for _ in range(300):
        text = "".join(rng.choice("ab c\n") for _ in range(rng.randint(0, 150)))
        index, width, height = lines_of(text), rng.randint(2, 9), rng.randint(1, 8)
        cursor = rng.randint(0, len(text))
        line = index.line_of(cursor)
        col, rows = cursor - index.start(line), whole_rows(text, width)
        top = wrap_top(index, rng.randint(0, index.count), line, col, width, height)
        needed = [sum(1 for r in rows if first <= r.line and (r.line, r.a) <= (line, col)) for first in range(line + 1)]
        assert top == line or needed[top] <= height


def test_a_very_long_run_of_zero_width_characters_ends(every_line_is_long):
    text = "ab" + "\u0301" * 100 + "cd ef"
    assert list(row_starts(lines_of(text), 0, len(text), 5, len(text), 0)) == list(wrap_starts(text, 5))


def test_a_key_in_a_huge_wrapped_line_wraps_only_the_rows_on_screen(monkeypatch):
    text = "word é " * 20_000
    field = Field(text, cursor=len(text) // 2, multiline=True)
    render(TextArea(field, wrap=True).pin(True), 40, 6)
    cut, seen = wrap._cut, []

    def spy(line, room):
        seen.append(len(line))
        return cut(line, room)

    monkeypatch.setattr(wrap, "_cut", spy)
    buf = render(TextArea(field.handle(Key("x")), wrap=True).pin(True), 40, 6)
    assert buf.cursor is not None and 0 < sum(seen) <= 4 * wrap.WRAP_CHUNK
