"""Viewport draws only the visible children of a column, with the same result as drawing everything."""

import pytest

from tuitela.layout.box import Panel
from tuitela.layout.stack import Col, Row
from tuitela.layout.viewport import Viewport
from tuitela.render.buffer import Buffer
from tuitela.render.geometry import Rect
from tuitela.render.node import Node, Text, render, render_to_string


class Opaque(Node):
    """Wraps a node so that Viewport cannot see it is a column: forces the draw-everything path."""

    __slots__ = ("child",)

    def __init__(self, child: Node) -> None:
        super().__init__()
        self.child = child

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self.child.render(buf, rect)


def log(**col_options) -> Col:
    items = []
    for i in range(60):
        body = Text(f"message {i} " + "word " * (i % 9), style="$muted" if i % 2 else "bold")
        if i % 7 == 0:
            items.append(Panel(body, title=f"p{i}", id=("panel", i)))
        elif i % 5 == 0:
            items.append(Row(Text(f"left {i}", id=("left", i)), Text("right", align="right"), gap=1))
        else:
            items.append(body)
    return Col(*items, **col_options)


def frame(node: Node, w: int = 30, h: int = 12) -> Buffer:
    return render(Col(Text("header", style="$primary"), node, Text("footer")), w, h)


def same(a: Buffer, b: Buffer) -> None:
    assert a.chars == b.chars
    assert a.styles == b.styles
    assert a.regions == b.regions


OPTIONS = [{}, {"gap": 1}, {"gap": 2, "style": "on $surface"}, {"align": "center", "id": "log"}, {"align": "end"}]


@pytest.mark.parametrize("options", OPTIONS)
@pytest.mark.parametrize("anchor", ["top", "bottom"])
@pytest.mark.parametrize("offset", [0, 1, 3, 17, 40, 500])
def test_window_matches_drawing_everything(options, anchor, offset):
    fast = frame(Viewport(log(**options), offset, anchor=anchor))
    slow = frame(Viewport(Opaque(log(**options)), offset, anchor=anchor))
    same(fast, slow)


def test_window_matches_without_scrollbar_and_short_content():
    short = Col(Text("a"), Text("b"), gap=1)
    same(frame(Viewport(short, 0)), frame(Viewport(Opaque(Col(Text("a"), Text("b"), gap=1)), 0)))
    same(frame(Viewport(log(), 5, scrollbar=False)), frame(Viewport(Opaque(log()), 5, scrollbar=False)))


def test_click_targets_follow_the_window():
    buf = frame(Viewport(log(), 14))
    ids = [target for target, _ in buf.regions]
    assert ("panel", 14) in ids
    assert ("panel", 0) not in ids


def test_grow_children_fall_back_to_drawing_everything():
    grow = Col(Text("top"), Text("fill", grow=1), Text("end"))
    same(frame(Viewport(grow, 0)), frame(Viewport(Opaque(Col(Text("top"), Text("fill", grow=1), Text("end"))), 0)))


WIDE_TEXT = "0123456789" * 6


def test_horizontal_scroll_shows_the_columns_to_the_right():
    view = Viewport(Col(Text(WIDE_TEXT, wrap=False), Text("short")), 0, x=12, scrollbar=False)
    lines = render_to_string(view, 20, 2).splitlines()
    assert lines[0] == WIDE_TEXT[12:32]


def test_horizontal_scroll_is_clamped_and_draws_a_scrollbar():
    view = Viewport(Text(WIDE_TEXT, wrap=False), 0, x=999)
    lines = render_to_string(view, 21, 3).splitlines()
    assert lines[0] == WIDE_TEXT[-20:]
    assert lines[-1].endswith("━") and "─" in lines[-1]


def test_horizontal_scroll_without_wide_content_is_a_plain_viewport():
    def narrow() -> Col:
        return Col(*(Text(f"line {i}", id=i) for i in range(40)), gap=1)

    same(frame(Viewport(narrow(), 3, x=0)), frame(Viewport(narrow(), 3)))


def test_horizontal_click_targets_follow_the_scroll():
    child = Row(Text("a" * 30, id="first", wrap=False), Text("target", id="second", wrap=False))
    buf = render(Viewport(child, 0, x=16, scrollbar=False), 20, 1)  # 36 columns of content, 20 visible
    regions = dict(buf.regions)
    assert regions["first"] == Rect(0, 0, 14, 1)
    assert regions["second"] == Rect(14, 0, 6, 1)


@pytest.mark.parametrize("x", [0, 7, 100])
def test_window_matches_drawing_everything_when_scrolled_sideways(x):
    same(frame(Viewport(log(gap=1), 10, x=x)), frame(Viewport(Opaque(log(gap=1)), 10, x=x)))
