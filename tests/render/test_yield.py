"""A view that yields: what it yields is a column; `with Row(...)` collects the nodes yielded inside it."""

import pytest

from tuitela import Box, Center, Col, Dock, Grid, Layers, Panel, Row, Span, Text, Viewport, Wrap, lazy
from tuitela.render.node import render_to_string
from tuitela.widget import Component


def body(items: tuple[str, ...], note: str | None):
    yield Text("head")
    for item in items:
        yield Text(item)
    yield Text(note) if note else None  # None is left out
    yield "tail"  # a string becomes a Text


def test_a_generator_is_a_column_without_the_none():
    assert render_to_string(Box(body(("a", "b"), None)), 6, 4) == "head\na\nb\ntail"
    assert render_to_string(Box(body((), "note")), 6, 3) == "head\nnote\ntail"


def test_render_takes_a_generator():
    assert render_to_string(body(("a",), None), 6, 3) == "head\na\ntail"


def test_a_generator_expression_is_a_column_inside_a_row():
    node = Row(Text("> "), (Text(s) for s in ("x", "y")))
    assert render_to_string(node, 6, 2) == "> x\n  y"


def nested(items: tuple[str, ...], loud: bool):
    yield Text("top")
    with Row(gap=1):
        yield Text("a")
        if loud:
            yield Text("b")
        with Col():
            yield Text("c")
            yield Text("d")
    with Panel(title="p"):
        yield Text("in")
    yield from (Text(s) for s in items)


def test_with_collects_the_yields_inside_it_in_order():
    assert render_to_string(nested(("z",), True), 8, 7) == "top\na b c\n    d\n┌─ p ──┐\n│ in   │\n└──────┘\nz"
    assert render_to_string(nested((), False), 10, 3) == "top\na c\n  d"


def test_the_with_containers_are_frozen_and_hold_their_yields():
    root = Box(nested(("z",), True)).child
    assert isinstance(root, Col)
    row = root.children[1]
    assert isinstance(row, Row) and isinstance(row.children, tuple) and len(row.children) == 3


def every_container():
    with Wrap(gap=1):
        yield "w1"
        yield "w2"
    with Layers():
        yield "under"
        yield "ov"
    with Grid(columns=2):
        yield Span(Text("wide"), cols=2)
        yield "g1"
        yield "g2"
    with Center(height=1):
        yield "mid"
    with Box(border=True):
        yield "bx"
    with Dock(top=Text("top"), height=2):
        yield "body"
    with Viewport(height=1, scrollbar=False):
        yield "vp"


def test_every_plain_container_takes_with():
    assert render_to_string(every_container(), 8, 12).splitlines() == [
        "w1 w2", "ovder", "wide", "", "g1  g2", "  mid", "┌──────┐", "│bx    │", "└──────┘", "top", "body", "vp"]


def test_with_outside_a_yielding_view_is_an_error():
    with pytest.raises(RuntimeError, match="yield"), Row():
        pass


def given_and_yielded():
    with Row(Text("a")):
        yield Text("b")


def test_with_and_positional_children_is_an_error():
    with pytest.raises(ValueError, match="both"):
        render_to_string(given_and_yielded(), 5, 1)


class Card(Component):
    def __init__(self, title: str, lines: tuple[str, ...]) -> None:
        super().__init__()
        self.title, self.lines = title, lines

    def build(self):
        yield Text(self.title, style="bold")
        with Row(gap=1):
            yield from self.lines


def test_a_component_build_may_yield():
    assert render_to_string(Card("card", ("x", "y")), 8, 2) == "card\nx y"


def test_a_lazy_generator_is_collected_once_and_kept():
    calls = []

    def part(n: int):
        calls.append(n)
        with Row(gap=1):
            yield str(n)
            yield "!"

    first = lazy(part, 1, key="yield")
    assert lazy(part, 1, key="yield") is first and calls == [1]
    assert render_to_string(first, 5, 1) == "1 !"
    assert render_to_string(first, 5, 1) == "1 !"  # drawn twice, the same nodes


def pair():
    with Row(gap=1):
        yield "x"
        yield "y"


def outer():
    with Col():
        yield "a"
        yield Box(pair())  # a generator inside a `with` block is collected on its own
        yield "b"


def test_a_generator_inside_a_with_block_keeps_its_own_withs():
    assert render_to_string(outer(), 5, 3) == "a\nx y\nb"


def broken():
    with Row():
        yield "a"
        raise KeyError("boom")


def test_an_error_inside_a_with_block_leaves_nothing_open():
    with pytest.raises(KeyError):
        render_to_string(broken(), 5, 1)
    with pytest.raises(RuntimeError, match="yield"), Col():
        pass


def letters():
    yield "b"
    yield "c"


def spread():
    with Row(gap=1):
        yield "a"
        yield from letters()


def test_yield_from_puts_the_nodes_in_the_open_container():
    assert render_to_string(spread(), 5, 1) == "a b c"  # `yield letters()` would be a column inside the row


def stacked():
    with Box(border=True), Row(gap=1):
        yield "a"
        yield "b"


def test_one_with_opens_containers_inside_each_other():
    assert render_to_string(stacked(), 5, 3) == render_to_string(Box(Row("a", "b", gap=1), border=True), 5, 3)
