"""`justify=` on Row and Col: where the free room of the main axis goes. `min_height=` and `max_height=` on any
node: the limits of its height, as `min_width` and `max_width` are of its width."""

import pytest

from tuitela import Col, Panel, Row, Text, Viewport, render, render_to_string


def cells(*labels: str) -> list[Text]:
    return [Text(label) for label in labels]


# three cells of 2 columns and gaps of 1 in 22 columns: 14 free columns to place
@pytest.mark.parametrize(("justify", "line"), [
    ("start", "ab cd ef"),
    ("end", " " * 14 + "ab cd ef"),
    ("center", " " * 7 + "ab cd ef"),
    ("between", "ab" + " " * 8 + "cd" + " " * 8 + "ef"),  # all of it between the cells
    ("around", "  ab" + " " * 6 + "cd" + " " * 6 + "ef"),  # half a share at each end
    ("evenly", " " * 4 + "ab" + " " * 4 + "cd" + " " * 4 + "ef"),  # the same share at the ends and between
])
def test_a_row_puts_its_free_columns_where_justify_says(justify, line):
    assert render_to_string(Row(*cells("ab", "cd", "ef"), gap=1, justify=justify), 22, 1) == line


def test_a_column_justifies_its_rows_too():
    out = render_to_string(Col(*cells("a", "b"), justify="between"), 3, 5).split("\n")
    assert out[0] == "a" and out[4] == "b" and out[1:4] == ["", "", ""]
    assert render_to_string(Col(*cells("a"), justify="center"), 3, 5).split("\n")[2] == "a"


def test_justify_has_nothing_to_do_when_a_child_grows():
    row = Row(Text("ab"), Text("cd", grow=1), justify="end")
    assert render_to_string(row, 10, 1) == "abcd"


def test_justify_with_one_child_or_no_room_left():
    assert render_to_string(Row(Text("ab"), justify="between"), 6, 1) == "ab"  # one child: at the start
    assert render_to_string(Row(*cells("ab", "cd"), justify="center"), 4, 1) == "abcd"  # no free room


def test_an_unknown_justify_says_which_ones_there_are():
    with pytest.raises(ValueError, match="between"):
        Row(Text("a"), justify="spread")  # ty: ignore[invalid-argument-type]


def test_a_justified_column_in_a_viewport_is_drawn_whole():
    out = render_to_string(Viewport(Col(*cells("a", "b"), justify="end", height=4), scrollbar=False), 3, 4)
    assert out.split("\n")[2:] == ["a", "b"]


def test_min_height_and_max_height_bound_what_a_node_measures():
    assert Text("one\ntwo\nthree").measure(10)[1] == 3
    assert Text("one\ntwo\nthree", max_height=2).measure(10)[1] == 2
    assert Text("one", min_height=3).measure(10)[1] == 3
    assert Text("one", height=1, min_height=3).measure(10)[1] == 1  # a fixed height wins


def test_a_growing_child_stops_at_its_max_height_and_a_column_uses_min_height():
    col = Col(Panel(Text("top"), grow=1, max_height=4), Text("below"))
    out = render_to_string(col, 10, 12).split("\n")
    assert out[3].startswith("└") and out[4] == "below"  # the panel took 4 rows, not the 11 free ones
    tall = render(Col(Text("x", min_height=3), Text("y")), 5, 6)
    assert tall.lines()[:4] == ["x", "", "", "y"]


def test_a_stretched_child_of_a_row_stops_at_its_max_height():
    row = Row(Panel(Text("a"), max_height=3, grow=1), Panel(Text("b"), grow=1), height=6)
    lines = render_to_string(row, 20, 6).split("\n")
    assert lines[2].startswith("└") and lines[5].endswith("┘")  # the first panel is 3 rows, the second fills the row
