"""The short ways through node constructors and view collection give the same nodes as the long ways."""

from tuitela import Col, Row, Text, render_to_string
from tuitela.render.node import as_node


def test_one_plain_string_builds_the_same_text_as_spans():
    for value in ("hello", "a\tb", "wide 日本", ""):
        fast, slow = Text(value), Text(value, "")
        assert (fast.spans, fast.plain, fast._ends) == (slow.spans, slow.plain, slow._ends)


def test_row_and_col_share_one_constructor_and_differ_by_direction():
    row, col = Row("a", None, Text("b"), gap=1, grow=1), Col("a", Text("b"))
    assert (row.horizontal, col.horizontal, row.gap, row.grow) == (True, False, 1, 1)
    assert [c.plain for c in row.children if isinstance(c, Text)] == ["a", "b"]
    assert render_to_string(row, 5, 1) == "a b" and render_to_string(col, 2, 2) == "a\nb"


def items():
    yield "text"
    yield None
    yield Text("node", grow=1)


def test_a_collected_view_holds_nodes_only_and_grows_with_its_children():
    column = as_node(items())
    assert isinstance(column, Col) and [type(c) for c in column.children] == [Text, Text] and column.grow == 1
