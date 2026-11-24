"""A Viewport over a long column measures each child once while nothing it depends on changes, and long Code,
Text and Markdown inside it draw only the rows in the window."""

import pytest

from tuitela.layout.stack import col
from tuitela.layout.viewport import Viewport
from tuitela.render import syntax
from tuitela.render.buffer import Buffer
from tuitela.render.geometry import Rect
from tuitela.render.node import Node, RenderContext, Text, render
from tuitela.render.syntax import Code
from tuitela.render.theme import current_theme, set_theme
from tuitela.widgets.data.markdown import Markdown

CODE = "\n".join(f"def f{i}(a):\n    return a * {i}  # note" for i in range(300))
DOC = "\n\n".join(f"## part {i}\n\nsome *text* with `code` {i}\n\n```py\nx = {i}\n```" for i in range(80))


class Probe(Node):
    """A three-row node that counts how often it is measured."""

    __slots__ = ("measured",)

    def __init__(self) -> None:
        super().__init__()
        self.measured = 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        self.measured += 1
        return max_w, 3

    def _render(self, buf: Buffer, rect: Rect) -> None:
        buf.put(rect.x, rect.y, "probe", self.style.cell, rect)


def draw(node: Node, w: int = 30, h: int = 5, views: dict | None = None):
    return render(node, w, h, ctx=RenderContext({}, views=views))


def test_a_child_drawn_again_is_measured_once():
    probe = Probe()
    views: dict = {}
    for _ in range(3):
        draw(Viewport(col(probe, *(Text(f"line {i}") for i in range(20))), 4), views=views)
    assert probe.measured == 1


def test_a_new_width_kept_views_or_theme_measure_it_again():
    probe = Probe()
    views: dict = {}
    draw(Viewport(col(probe, Text("x")), 1), views=views)
    draw(Viewport(col(probe, Text("x")), 1), w=40, views=views)
    assert probe.measured == 2
    draw(Viewport(col(probe, Text("x")), 1), w=40, views={**views})  # a widget wrote back its kept state
    assert probe.measured == 3
    before = current_theme()
    try:
        set_theme("nord" if before.name != "nord" else "dracula")
        draw(Viewport(col(probe, Text("x")), 1), w=40, views=views)
    finally:
        set_theme(before)
    assert probe.measured == 4


@pytest.mark.parametrize("make", [lambda: Code(CODE, "python"), lambda: Text(CODE), lambda: Markdown(DOC, copy=True)],
                         ids=["code", "text", "markdown"])
def test_a_scrolled_window_shows_the_same_rows_as_the_whole_content(make):
    whole = render(make(), 60, 700)
    for offset in (0, 3, 101, 400):
        window = render(Viewport(make(), offset, scrollbar=False), 60, 12)
        assert window.lines() == whole.lines()[offset : offset + 12]


def test_long_code_in_a_viewport_highlights_only_the_lines_in_the_window(monkeypatch):
    seen: list[str] = []
    highlight = syntax.highlight_line

    def counting(line, lang):
        seen.append(line)
        return highlight(line, lang)

    monkeypatch.setattr(syntax, "highlight_line", counting)
    draw(Viewport(Code(CODE, "python"), 250), h=10)
    assert len(seen) == 10


def test_long_markdown_in_a_viewport_draws_only_the_blocks_in_the_window(monkeypatch):
    drawn = []
    text_render = Text._render

    def counting(self, buf, rect):
        drawn.append(self.plain)
        text_render(self, buf, rect)

    monkeypatch.setattr(Text, "_render", counting)
    draw(Viewport(Markdown(DOC), 200), h=10)
    assert 0 < len(drawn) <= 10
