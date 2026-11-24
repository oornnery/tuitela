"""Progress(stack=...): a stacked bar (used, cache, free) in one line."""

import pytest

from tuitela.render.node import render, render_to_string
from tuitela.widgets.feedback.progress import Progress


def test_stacked_parts_follow_the_filled_part_in_their_own_color():
    buf = render(Progress(0.4, style="#ff0000", stack=((0.3, "#00ff00"), (0.1, "#0000ff"))), 10, 1)
    assert "".join(buf.chars) == "━" * 8 + "─" * 2
    used, cache, extra, free = buf.styles[0], buf.styles[4], buf.styles[7], buf.styles[8]
    assert len({used, cache, extra, free}) == 4
    assert buf.styles[3] == used and buf.styles[6] == cache


def test_stacked_parts_never_overflow_the_bar():
    out = render_to_string(Progress(0.7, stack=((0.6, "$warning"),), label=True), 15, 1)
    assert out == "━" * 10 + "  70%"  # the label is the main ratio, not the sum


def test_negative_parts_are_refused():
    with pytest.raises(ValueError, match="negative"):
        Progress(0.5, stack=((-0.1, "$warning"),))
