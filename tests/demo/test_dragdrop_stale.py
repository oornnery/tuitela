"""Demo "Drag and drop": a key that moves the dragged card ends the drag instead of leaving it on a stale index."""

from tuitela import Click, MouseMove, Release
from tuitela.demo.pages.app.dragdrop import PAGE


def test_enter_during_a_drag_moves_the_card_and_ends_the_drag(open_page):
    t = open_page(PAGE)
    card = next(r for found, r in t.app._last.regions if found == ("todo", 3))
    t.send(Click(card.x, card.y)).send(MouseMove(card.x + 1, card.y + 1, "left"))
    assert t.model.cards.active and t.model.cards.source == ("todo", 3)
    t.press("enter")  # moves "buy fruit" to done by key
    assert t.model.done.items[-1] == "buy fruit" and not t.model.cards.active
    t.send(Release(card.x + 1, card.y + 1))  # the release that follows drops nothing
    assert t.model.todo.items == ("wash the dishes", "water the plants", "read a book")
    assert t.model.done.items == ("set the table", "buy fruit")
