"""Split panes and tooltips."""

import pytest

from tuitela import (
    Click,
    Key,
    MouseMove,
    Text,
    render,
    render_to_string,
)
from tuitela.layout.panes import SplitPane, SplitState, Tooltip


def test_split_pane_renders_both_sides_and_divider_target():
    pane = SplitPane(Text("left"), Text("right"), ratio=0.5, id="split")
    buf = render(pane, 21, 3)
    lines = buf.lines()
    assert lines[0].startswith("left") and "│" in lines[0] and lines[0].rstrip().endswith("right")
    assert buf.target_at(10, 1) == ("split", "divider")


def test_split_pane_vertical_stacks_panes():
    out = render_to_string(SplitPane(Text("top"), Text("bottom"), ratio=0.5, vertical=True), 10, 5)
    lines = out.split("\n")
    assert lines[0] == "top" and lines[2] == "─" * 10 and lines[3] == "bottom"


def test_split_pane_rejects_invalid_ratio():
    with pytest.raises(ValueError):
        SplitPane(Text("a"), Text("b"), ratio=1.5)


def test_split_state_keyboard_and_drag():
    s = SplitState()
    assert s.handle(Key("ctrl+right")).ratio > s.ratio
    assert s.handle(Key("ctrl+up")).ratio == s.ratio  # only ←/→ when side by side
    for _ in range(20):
        s = s.handle(Key("ctrl+left"))
    assert s.ratio == pytest.approx(0.1)  # lower limit
    s = SplitState().handle(Click(10, 1, target=("split", "divider")), "split")
    assert s.dragging
    buf = render(SplitPane(Text("a"), Text("b"), s, id="split"), 21, 3)
    s = s.handle(MouseMove(15, 1, "left", target=buf.target_at(15, 1)), "split")
    assert s.ratio == pytest.approx(0.75)
    assert not s.handle(Click(0, 0, target=None), "split").dragging


def test_tooltip_floats_only_when_shown():
    assert "hint" not in render_to_string(Tooltip(Text("button"), "hint", show=False), 20, 3)
    out = render_to_string(Tooltip(Text("button"), "hint", show=True), 20, 3).split("\n")
    assert out[0] == "button" and "hint" in out[1]
