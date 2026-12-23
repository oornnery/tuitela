"""`ListGroup` headers among the items of a finder: drawn while nothing is typed, never marked or picked."""

from __future__ import annotations

from tuitela import App, Finder, FinderState, ListGroup, Model, fx
from tuitela.testing import Tester

ITEMS = (ListGroup("File"), ("Open", "open", "o"), ("Save", "save", "s"), ListGroup("View"), ("Zoom", "zoom", "z"))


class M(Model):
    cmds: FinderState = FinderState(ITEMS)
    picked: str = ""


def pick(m: M, value: str) -> M:
    return m.set(picked=value)


def update(m: M, _msg):
    return m


def view(m: M):
    return Finder(m.cmds, on_pick=pick, id="cmds", height=6)


def lines(t: Tester) -> list[str]:
    return [line.strip() for line in t.screen().splitlines()][1:]


def test_headers_stand_over_their_items_and_the_mark_skips_them():
    t = Tester(App(M(), update, view), (20, 6))
    assert lines(t)[:5] == ["File", "› Open             o", "Save             s", "View", "Zoom             z"]
    assert "3/3" in t.screen()  # a header is not a result
    t.press("down", "down", "enter")
    assert t.model.picked == "zoom"


def test_a_click_lands_on_the_item_under_a_header():
    t = Tester(App(M(), update, view), (20, 6))
    t.click(("cmds", 2)).click(("cmds", 2))
    assert t.model.picked == "zoom"


def test_typing_hides_the_headers_and_clearing_brings_them_back():
    t = Tester(App(M(), update, view), (20, 6)).type("o")
    assert "File" not in t.screen() and "Open" in t.screen()
    assert lines(t.press("backspace"))[0] == "File"


def test_the_mark_stays_visible_with_headers_above_it():
    t = Tester(App(M(), update, view), (20, 4)).press("down", "down")
    assert "› Zoom" in t.screen()


def test_the_find_dialog_and_new_items_take_headers():
    state = FinderState().with_items(ITEMS)
    assert len(state.items) == 3 and state.groups == ((0, "File"), (2, "View"))
    t = Tester(App(M(), lambda m, _msg: (m, fx.find(ITEMS, on_pick=pick)), view), (70, 26)).press("f5")
    assert "File" in t.screen() and "View" in t.screen()
    assert t.type("zoo").press("enter").model.picked == "zoom"
