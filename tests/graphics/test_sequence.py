"""SequenceView in an area shorter than the drawing: nothing it draws leaves its area."""

from tuitela import Box, SequenceView
from tuitela.graphics.sequence.model import Sequence
from tuitela.render.geometry import Rect
from tuitela.render.node import render


def test_a_note_cut_by_a_short_area_stays_inside_it():
    seq = Sequence().message("A", "B", "go").message("B", "A", "back").note("B", "a long note here")
    for height in range(4, 14):  # wherever the panel cuts the drawing, its bottom border stays whole
        bottom = render(Box(SequenceView(seq), border=True, height=height), 30, height).lines()[-1]
        assert bottom.startswith("└") and "  " not in bottom.rstrip(), (height, bottom)


def test_rects_intersect():
    assert Rect(0, 0, 10, 10).intersect(Rect(5, 5, 10, 10)) == Rect(5, 5, 5, 5)
    assert Rect(0, 0, 2, 2).intersect(Rect(5, 5, 1, 1)).w == 0
