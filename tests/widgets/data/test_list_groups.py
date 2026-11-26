"""List options: group headers and separators, disabled items and the built-in filter."""

from pathlib import Path

from tuitela import App, Model, Update
from tuitela.render.node import render_to_string
from tuitela.testing import Tester, assert_snapshot
from tuitela.widgets.data.list import List, ListGroup, ListState

SNAPSHOTS = Path(__file__).parent.parent.parent / "snapshots"
FOOD = (ListGroup("Fruits"), "apple", "banana", "cherry", None, ListGroup("Vegetables"), "carrot", "leek")
SOLD_OUT = frozenset({"banana", "leek"})


def sold_out(item: str) -> bool:
    return item in SOLD_OUT


class Shop(Model):
    food: ListState = ListState(FOOD)
    picked: str = ""
    checked: tuple = ()
    keys: int = 0  # keys the list did not take


def pick(m: Shop, item: str) -> Shop:
    return m.set(picked=item)


def check(m: Shop, items: tuple) -> Shop:
    return m.set(checked=items)


def make(view, size=(30, 10)) -> Tester:
    update = Update()

    @update.key("esc")
    def esc(m: Shop) -> Shop:
        return m.set(keys=m.keys + 1)

    return Tester(App(Shop(), update, view), size)


def grouped(m: Shop):
    return List(m.food, disabled=sold_out, on_pick=pick, id="food")


def test_the_cursor_skips_group_headers_separators_and_disabled_items():
    t = make(grouped)
    t.press("enter")
    assert t.model.picked == "apple"  # the mark starts on the first item, not on the header
    t.press("down", "enter")
    assert t.model.picked == "cherry"  # banana is sold out
    t.press("down", "enter")
    assert t.model.picked == "carrot"  # past the separator and the header
    t.press("down", "enter")
    assert t.model.picked == "carrot"  # leek is sold out and the last: the mark stays
    t.press("home", "enter")
    assert t.model.picked == "apple"
    t.press("end", "enter")
    assert t.model.picked == "carrot"


def test_clicks_on_headers_and_disabled_items_do_nothing():
    t = make(grouped)
    t.click(("food", 2)).click(("food", 2))
    assert t.model.picked == "" and t.model.food.index != 2
    t.click(("food", 3)).click(("food", 3))
    assert t.model.picked == "cherry"


def test_groups_separators_and_disabled_items_look():
    assert_snapshot(List(FOOD, disabled=sold_out), 20, 8, SNAPSHOTS / "list_groups.txt", colors=True)
    lines = render_to_string(List(FOOD), 20, 8).split("\n")
    assert lines[0] == "Fruits" and lines[4].startswith("─") and lines[5] == "Vegetables"


def test_check_all_skips_what_cannot_be_chosen():
    def view(m: Shop):
        return List(m.food, multi=True, disabled=sold_out, on_change=check)

    t = make(view)
    t.press("a")
    assert t.model.checked == ("apple", "cherry", "carrot")


# ---------------------------------------------------------------- filter


def filtered(m: Shop):
    return List(m.food, filter=True, disabled=sold_out, on_pick=pick, empty="no match")


def test_typing_narrows_the_items_and_esc_clears_the_filter():
    t = make(filtered)
    assert t.screen().split("\n")[0].startswith("/")
    t.type("ca").press("enter")
    assert t.model.picked == "carrot" and "apple" not in t.screen() and "Fruits" not in t.screen()
    t.press("backspace", "esc")
    assert t.model.food.query == "" and "apple" in t.screen() and t.model.keys == 0
    t.press("esc")
    assert t.model.keys == 1  # with no filter, esc goes on to the app


def test_the_filter_moves_over_the_matches_only():
    t = make(filtered)
    t.type("e").press("enter")  # apple, cherry and leek (sold out) match
    first = t.model.picked
    t.press("down", "enter")
    assert {first, t.model.picked} == {"apple", "cherry"}
    t.type("zz")
    assert "no match" in t.screen()


def test_j_and_k_type_into_the_filter():
    t = make(filtered)
    t.type("lk")
    assert t.model.food.query == "lk"


def test_a_list_without_filter_keeps_its_keys():
    t = make(grouped)
    t.press("j", "enter")
    assert t.model.picked == "cherry"
    t.press("esc")
    assert t.model.keys == 1
