"""Text(badge=...): a short label as a chip of the variant's color, without building the style by hand."""

import pytest

from tuitela import Col, Row, Style, Text, render, render_to_string


def bg(color: str):
    return Style(bg=color).cell[1]


@pytest.mark.parametrize(("variant", "color"), [
    ("default", "$border"), ("primary", "$primary"), ("success", "$success"), ("warning", "$warning"),
    ("error", "$error"),
])
def test_a_badge_is_the_label_between_spaces_on_the_variant_color(variant, color):
    buf = render(Text("new", badge=variant), 5, 1)
    assert buf.lines()[0].rstrip() == " new" and Text("new", badge=variant).measure(20) == (5, 1)
    assert all(buf.styles[i][1] == bg(color) for i in range(5))
    assert buf.styles[1][2] & Style(bold=True).flags


def test_a_badge_in_a_column_colors_only_its_label():
    buf = render(Col(Text("v1.2", badge="primary")), 12, 1)
    assert render_to_string(Col(Text("v1.2", badge="primary")), 12, 1) == " v1.2"
    assert buf.styles[6][1] != bg("$primary")


def test_badges_take_spans_and_sit_in_a_row():
    out = render_to_string(Row(Text("ok", badge="success"), Text(("3", "italic"), " left", badge="warning"), gap=1),
                           20, 1)
    assert out == " ok   3 left"
    with pytest.raises(ValueError, match="badge"):
        Text("x", badge="danger")  # ty: ignore[invalid-argument-type]
