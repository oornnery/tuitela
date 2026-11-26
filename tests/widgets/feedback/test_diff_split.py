"""Diff(side_by_side=True): the old text on the left and the new one on the right, changed lines face to face."""

from tuitela.render.node import render, render_to_string
from tuitela.widgets.feedback.diff import Diff

OLD = "a\nb\nc\nd"
NEW = "a\nB\nc\nd\ne"
WIDTH = 21


def test_changed_lines_face_each_other_with_their_numbers():
    lines = render_to_string(Diff(OLD, NEW, side_by_side=True), WIDTH, 7).splitlines()
    assert lines[0].startswith("@@ -1,4 +1,5 @@")
    halves = [tuple(half.rstrip() for half in line.split("│")) for line in lines[1:6]]
    assert halves[0] == ("1   a", "1   a") and halves[1] == ("2 - b", "2 + B")
    assert halves[4] == ("", "5 + e")  # an added line has nothing on its left
    assert {line.index("│") for line in lines[1:6]} == {10}


def test_side_by_side_colors_removed_and_added_lines_and_measures_both_halves():
    diff = Diff(OLD, NEW, side_by_side=True)
    assert diff.measure(100) == (2 * len("2 - b") + 1, 6)
    buf = render(diff, WIDTH, 7)
    removed, added, same = buf.styles[2 * WIDTH + 4], buf.styles[2 * WIDTH + 15], buf.styles[WIDTH + 4]
    assert len({removed, added, same}) == 3


def test_unified_stays_the_default():
    assert render_to_string(Diff(OLD, NEW), 10, 3).splitlines()[1:3] == [" a", "-b"]
