"""The modal editor on a big text: lookups, drawing, wrapping and marks work on the lines around the cursor."""

import random

from tuitela.core.keys import Key
from tuitela.render.node import render, render_to_string
from tuitela.widgets.editor import registers
from tuitela.widgets.editor.modal import ModalEditorState, feed
from tuitela.widgets.editor.motions import mark_at
from tuitela.widgets.editor.view import ModalEditor

BIG = "\n".join(f"line {i} " + "word " * (i % 9) for i in range(30_000))


def big_state() -> ModalEditorState:
    return ModalEditorState().load(BIG)


def test_motions_land_on_the_right_line_far_in_the_text():
    s = feed(big_state(), "25000G")
    assert s.position == (24999, 0) and s.text[s.cursor :].startswith("line 24999 ")
    assert feed(s, "3j").position[0] == 25002 and feed(s, "2k").position[0] == 24997
    assert feed(s, "G").position[0] == 29999 and feed(s, "gg").position[0] == 0
    assert s.lines.count == 30_000


def test_drawing_shows_the_lines_around_the_cursor():
    rows = render_to_string(ModalEditor(feed(big_state(), "25000G"), status=False), 40, 5).split("\n")
    assert [r.rstrip() for r in rows] == ["24996 line 24995 word word", "24997 line 24996 word word word",
                                          "24998 line 24997 word word word word",
                                          "24999 line 24998 word word word word wor",
                                          "25000 line 24999 word word word word wor"]


def test_wrapping_reads_only_the_lines_near_the_cursor():
    s = feed(big_state(), "20005G$")
    editor = ModalEditor(s, wrap=True, status=False)
    rows = render_to_string(editor, 20, 6).split("\n")
    assert [r.rstrip() for r in rows] == ["20005 line 20004", "      word word", "      word word", "      word word",
                                          "20006 line 20005", "      word word"]
    assert render(editor, 20, 6).cursor == (15, 3, "block") and editor.shown == (20004, 20006)


def test_typing_keeps_the_text_and_marks_in_step():
    s = feed(big_state(), "25000Gma10Gox<esc>")
    assert s.position[0] == 10 and s.text.split("\n")[10] == "x"
    assert mark_at(s.marks, "a") == (25000, 0)  # one line was added above it
    s = feed(s, "dd'a")
    assert s.position[0] == 24999 and s.lines.count == 30_000


def reference_follow(marks, old, new):
    """The line-by-line comparison `follow` stands for."""
    if old.count("\n") == new.count("\n"):
        return marks
    a, b = old.split("\n"), new.split("\n")
    shortest, first, same = min(len(a), len(b)), 0, 0
    while first < shortest and a[first] == b[first]:
        first += 1
    while same < shortest - first and a[-1 - same] == b[-1 - same]:
        same += 1
    moved = (registers._moved(m, first, len(a) - same, len(b) - same) for m in marks)
    return tuple(m for m in moved if m is not None)


def test_marks_follow_as_a_line_by_line_comparison_would(monkeypatch):
    monkeypatch.setattr(registers, "COMPARE_STEPS", (5, 2, 1))
    rng = random.Random(3)
    for _ in range(3000):
        old = "".join(rng.choice("ab\n\n") for _ in range(rng.randint(0, 30)))
        a = rng.randint(0, len(old))
        b = rng.randint(a, min(len(old), a + rng.choice([0, 1, 5, 30])))
        new = old[:a] + "".join(rng.choice("ab\n") for _ in range(rng.choice([0, 1, 2, 6]))) + old[b:]
        marks = tuple((name, rng.randint(0, old.count("\n")), 0) for name in "abcd")
        assert registers.follow(marks, old, new) == reference_follow(marks, old, new), (old, new)


def test_a_key_on_a_big_text_still_answers_to_handles():
    s = feed(big_state(), "15000Gi")
    assert s.handles(Key("a")) and s.handle(Key("a")).text.split("\n")[14999].startswith("aline 14999")
