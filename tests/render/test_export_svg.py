"""The SVG a frame is exported as: one rect per run of a background, drawn without antialiased seams."""

from tuitela import Row, Text
from tuitela.render.export import to_svg
from tuitela.render.node import render


def test_one_background_is_one_rect_across_styles():
    svg = to_svg(render(Row(Text(" ", style="on $primary"), Text("4", style="bold $bg on $primary"),
                            Text(" ", style="on $primary")), 3, 1))
    assert svg.count("<rect") == 2  # the screen's background and one rect for the three cells
    assert 'shape-rendering="crispEdges"' in svg  # no antialiased seams between rects
