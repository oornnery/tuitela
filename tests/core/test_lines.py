"""`Lines`: line lookups on a text by blocks, cached by identity and carried over by `Field` edits."""

import random

import pytest

from tuitela.core import state
from tuitela.core.keys import Key, Paste
from tuitela.core.state import Field, Lines, lines_of


def expected(text: str) -> tuple[list[str], list[int]]:
    lines = text.split("\n")
    starts = [0]
    for line in lines[:-1]:
        starts.append(starts[-1] + len(line) + 1)
    return lines, starts


def assert_matches(index: Lines, text: str) -> None:
    lines, starts = expected(text)
    assert index.text is text and index.count == len(lines)
    assert [index.start(n) for n in range(len(lines))] == starts
    assert [index.line_of(i) for i in range(len(text) + 1)] == [text.count("\n", 0, i) for i in range(len(text) + 1)]
    assert index.window(0, len(lines)) == lines


@pytest.fixture
def small_blocks(monkeypatch):
    monkeypatch.setattr(state, "LINE_BLOCK", 7)
    monkeypatch.setattr(state, "LINES_CACHED_FROM", 0)
    monkeypatch.setattr(state, "_lines", {})


def test_lookups_agree_with_split(small_blocks):
    for text in ("", "\n", "one", "one\ntwo\n\nthree", "\n\n\n\n\n\n\n\n\n", "x" * 30 + "\n" + "y" * 3):
        assert_matches(Lines(text), text)


def test_lookups_past_the_ends_are_clamped(small_blocks):
    index = Lines("ab\ncd\nef")
    assert index.start(99) == 6 and index.start(-3) == 0
    assert index.line_of(99) == 2 and index.line_of(-1) == 0
    assert index.window(1, 99) == ["cd", "ef"] and index.window(5, 9) == []


def test_an_edit_carries_the_index_over(small_blocks):
    rng = random.Random(7)
    for _ in range(200):
        text = "".join(rng.choice("ab\n") for _ in range(rng.randint(0, 50)))
        index = Lines(text)
        for _ in range(15):
            a = rng.randint(0, len(text))
            b = rng.randint(a, len(text))
            inserted = "".join(rng.choice("xy\n") for _ in range(rng.choice([0, 1, 3, 25])))
            new = text[:a] + inserted + text[b:]
            index, text = index.edited(a, b, inserted, new), new
            assert_matches(index, text)


def test_a_big_text_is_indexed_once_and_a_small_one_never_cached(monkeypatch):
    monkeypatch.setattr(state, "_lines", {})
    big = "line\n" * 10_000
    assert lines_of(big) is lines_of(big)
    small = "a\nb"
    assert lines_of(small) is not lines_of(small) and lines_of(small).count == 2
    assert list(state._lines) == [id(big)]


def test_the_cache_drops_the_least_recently_used_text(monkeypatch):
    monkeypatch.setattr(state, "_lines", {})
    monkeypatch.setattr(state, "LINES_KEPT", 2)
    texts = [f"{i}\n" * 10_000 for i in range(3)]
    first = lines_of(texts[0])
    lines_of(texts[1])
    lines_of(texts[0])  # used again: the second one is now the oldest
    lines_of(texts[2])
    assert lines_of(texts[0]) is first and set(state._lines) == {id(texts[0]), id(texts[2])}


def test_field_edits_keep_an_indexed_text_indexed(small_blocks):
    field = Field("hello\nworld", multiline=True)
    lines_of(field.value)
    for key in (Key("a"), Key("enter"), Paste("x\ny\n"), Key("backspace"), Key("ctrl+w")):
        field = field.handle(key)
        assert id(field.value) in state._lines  # derived from the edit, not built again
        assert_matches(lines_of(field.value), field.value)


def test_undo_keeps_fewer_steps_of_huge_edits(monkeypatch):
    monkeypatch.setattr(state, "HISTORY_CHARS", 100)
    field = Field("x" * 30, multiline=True)
    for _ in range(10):
        field = field.paste("y" * 30)
    assert [step.size for step in field.undo_stack] == [30, 30, 30]  # the newest steps within 100 characters
    huge = Field("y" * 500).clear()
    assert len(huge.undo_stack) == 1  # the last step always stays, however big
