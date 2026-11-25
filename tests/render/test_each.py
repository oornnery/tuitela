"""each(items, fn, *shared): one lazy node per item, built again only when that item changed."""

from tuitela import Col, Text, Viewport
from tuitela.render.node import RenderContext, each, render


class Card:
    """A view function that records the items it built."""

    def __init__(self) -> None:
        self.built: list = []

    def __call__(self, item: str, suffix: str = "") -> Text:
        self.built.append(item)
        return Text(item + suffix)


def test_only_a_changed_item_is_built_again():
    card = Card()
    first = each(["a", "b", "c"], card)
    again = each(["a", "B", "c"], card)
    assert card.built == ["a", "b", "c", "B"]
    assert again[0] is first[0] and again[1] is not first[1] and again[2] is first[2]


def test_a_changed_shared_argument_builds_every_item():
    card = Card()
    each(["a", "b"], card, "!")
    nodes = each(["a", "b"], card, "?")
    assert card.built == ["a", "b", "a", "b"]
    assert [n.plain for n in nodes if isinstance(n, Text)] == ["a?", "b?"]


def test_a_key_keeps_an_item_s_node_when_items_move():
    card = Card()
    first = each(["x", "y"], card, key=str.upper)
    moved = each(["y", "x"], card, key=str.upper)
    assert card.built == ["x", "y"]
    assert moved == [first[1], first[0]]


def test_each_in_a_viewport_draws_like_plain_nodes():
    items = [f"line {i}" for i in range(50)]
    card = Card()
    for offset in (0, 7, 40):
        plain = render(Viewport(Col(*(Text(i) for i in items)), offset), 20, 5, ctx=RenderContext({}))
        lazy_items = render(Viewport(Col(*each(items, card)), offset), 20, 5, ctx=RenderContext({}))
        assert (plain.chars, plain.styles) == (lazy_items.chars, lazy_items.styles)
    assert len(card.built) == len(items)
