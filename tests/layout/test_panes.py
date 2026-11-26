"""Split panes and tooltips."""

import pytest

from tuitela import (
    App,
    Click,
    Key,
    Model,
    MouseMove,
    Release,
    Text,
    render,
    render_to_string,
)
from tuitela.layout.panes import SplitPane, SplitPaneState, Tooltip
from tuitela.testing import Tester


class Notes(Model):
    pass


def split_view(_m: Notes):
    return SplitPane(Text("menu"), Text("page"), ratio=0.3, minimum=0.25, maximum=0.5, id="split")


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
    s = SplitPaneState()
    assert s.handle(Key("ctrl+right")).ratio > s.ratio
    assert s.handle(Key("ctrl+up")).ratio == s.ratio  # only ←/→ when side by side
    for _ in range(20):
        s = s.handle(Key("ctrl+left"))
    assert s.ratio == pytest.approx(0.1)  # lower limit
    s = SplitPaneState().handle(Click(10, 1, target=("split", "divider")), "split")
    assert s.dragging
    buf = render(SplitPane(Text("a"), Text("b"), s, id="split"), 21, 3)
    s = s.handle(MouseMove(15, 1, "left", target=buf.target_at(15, 1)), "split")
    assert s.ratio == pytest.approx(0.75)
    assert not s.handle(Click(0, 0, target=None), "split").dragging


def test_split_state_stays_inside_its_own_limits():
    s = SplitPaneState(0.3, minimum=0.2, maximum=0.4)
    for _ in range(10):
        s = s.handle(Key("ctrl+right"))
    assert s.ratio == pytest.approx(0.4)  # the keys stop at the maximum
    for _ in range(10):
        s = s.handle(Key("ctrl+left"))
    assert s.ratio == pytest.approx(0.2)
    dragging = s.handle(Click(4, 1, target=("split", "divider")), "split")
    assert dragging.handle(MouseMove(18, 1, "left", target=("split", "drag", 0.9)), "split").ratio == pytest.approx(0.4)
    assert SplitPaneState(0.9, maximum=0.5).ratio == pytest.approx(0.5)  # a ratio outside the limits is brought in


def test_split_state_rejects_limits_that_leave_no_room():
    with pytest.raises(ValueError):
        SplitPaneState(minimum=0.6, maximum=0.4)
    with pytest.raises(ValueError):
        SplitPaneState(maximum=1.5)


def test_split_pane_keeps_its_limits_while_the_app_holds_the_ratio():
    t = Tester(App(Notes(), split_view), (41, 4))
    divider = next(r for target, r in t.app._last.regions if target == ("split", "divider"))
    t.send(Click(divider.x, 1)).send(MouseMove(38, 1, "left")).send(Release(38, 1))
    moved = next(r for target, r in t.app._last.regions if target == ("split", "divider"))
    assert moved.x == round((41 - 1) * 0.5)  # dragged to the right edge, stopped at maximum=0.5
    t.send(Click(moved.x, 1)).send(MouseMove(0, 1, "left")).send(Release(0, 1))
    back = next(r for target, r in t.app._last.regions if target == ("split", "divider"))
    assert back.x == round((41 - 1) * 0.25)


def test_tooltip_floats_only_when_shown():
    assert "hint" not in render_to_string(Tooltip(Text("button"), "hint", show=False), 20, 3)
    out = render_to_string(Tooltip(Text("button"), "hint", show=True), 20, 3).split("\n")
    assert out[0] == "button" and "hint" in out[1]
