"""Header slots: nodes before the title (`left`), in the middle (`center`) and at the right (one or several)."""

from __future__ import annotations

from tuitela import App, Clickable, Header, Model, Text, Update
from tuitela.render.node import render_to_string
from tuitela.testing import Tester

WIDTH = 60


class Shell(Model):
    back: int = 0
    bell: int = 0


def go_back(m: Shell) -> Shell:
    return m.set(back=m.back + 1)


def ring(m: Shell) -> Shell:
    return m.set(bell=m.bell + 1)


def view(m: Shell):
    return Header("Home", left=(Clickable(Text("←"), on_click=go_back), Text("→")),
                  center=Text("search", width=10),
                  right=(Text(("● ", "$success"), "Engine active"), Clickable(Text("♪"), on_click=ring)))


def test_left_comes_before_the_title_and_right_items_keep_their_order():
    line = render_to_string(view(Shell()), WIDTH, 1)
    assert line.startswith("← → Home")
    assert line.rstrip().endswith("● Engine active ♪")


def test_center_sits_in_the_middle_of_the_row():
    line = render_to_string(view(Shell()), WIDTH, 1)
    middle = line.index("search") + len("search") / 2
    assert abs(middle - WIDTH / 2) <= WIDTH / 6  # between the two sides, not against one of them


def test_slots_take_clicks():
    t = Tester(App(Shell(), Update(), view), (WIDTH, 1))
    t.click(text="←")
    t.click(text="♪")
    assert (t.model.back, t.model.bell) == (1, 1)


def test_right_still_takes_one_text_or_one_node():
    assert render_to_string(Header("app", "sub", right="end"), 20, 1) == "app · sub        end"
    assert render_to_string(Header("app", right=Text("x")), 10, 1) == "app      x"


def test_the_spinner_stands_after_the_title_which_stays_in_place():
    idle, busy = (render_to_string(Header("app", "sub", left="←", busy=on), 24, 1) for on in (False, True))
    assert idle.rstrip() == "← app · sub" and busy.startswith("← app · sub ")
    assert busy[len("← app · sub ")] != " "
