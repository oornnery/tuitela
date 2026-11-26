"""Code(marks=...): a colored mark in the gutter of a line (an error, a warning, an added or a removed line)."""

import pytest

from tuitela.render.node import render, render_to_string
from tuitela.render.syntax import MARKS, Code

SOURCE = "a = 1\nb = 2\nc = 3\nd = 4"


def test_each_mark_takes_its_place_in_the_gutter_in_its_color():
    code = Code(SOURCE, marks={1: "error", 2: "warning", 3: "added", 4: "removed"})
    buf = render(code, 12, 4)
    assert [line[:3] for line in buf.lines()] == [f"{n}{MARKS[kind][0]} " for n, kind in
                                                  enumerate(("error", "warning", "added", "removed"), 1)]
    colors = {buf.styles[row * 12 + 1] for row in range(4)}
    assert len(colors) == 3  # the error and the removed line share $error


def test_marks_keep_a_gutter_without_line_numbers():
    out = render_to_string(Code(SOURCE, line_numbers=False, marks={2: "error"}), 12, 2).splitlines()
    assert out == ["  a = 1", f"{MARKS['error'][0]} b = 2"]
    assert render_to_string(Code(SOURCE, line_numbers=False), 12, 1) == "a = 1"  # no marks: no gutter


def test_a_mark_follows_the_start_line_and_unknown_kinds_are_refused():
    assert render_to_string(Code(SOURCE, start=40, marks={41: "added"}), 12, 2).splitlines()[1][:4] == "41+ "
    with pytest.raises(ValueError, match="mark"):
        Code(SOURCE, marks={1: "info"})  # ty: ignore[invalid-argument-type]
