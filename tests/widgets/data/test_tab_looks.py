"""Tabs looks ("line", "box", "pill"), vertical tabs and a body joined to the tab bar."""

import pytest

from tuitela import App, Click, Field, Input, Model, Text, render_to_string
from tuitela.testing import Tester
from tuitela.widgets.data.tabs import Tabs

LABELS = ("One", "Two", "Three")


def test_the_line_look_is_the_default_with_its_lines_low_in_the_cell():
    assert render_to_string(Tabs(LABELS, 1), 24, 2) == render_to_string(Tabs(LABELS, 1, look="line"), 24, 2)
    assert render_to_string(Tabs(LABELS, 1), 24, 2) == (
        " One   Two   Three\n"
        "▁▁▁▁▁▁▂▂▂▂▂▁▁▁▁▁▁▁▁▁▁▁▁▁"
    )


def test_the_box_look_draws_a_tab_open_at_the_bottom():
    assert render_to_string(Tabs(LABELS, 1, look="box"), 24, 3) == (
        "      ┌─────┐\n"
        "  One │ Two │ Three\n"
        "──────┘     └───────────"
    )


def test_the_pill_look_fills_the_active_tab_in_one_row():
    text = render_to_string(Tabs(LABELS, 0, look="pill"), 24, 1)
    assert text == "▐ One ▌ Two   Three"


def test_vertical_tabs_stack_the_labels_beside_a_line():
    assert render_to_string(Tabs(LABELS, 1, vertical=True), 10, 3) == (
        " One   │\n"
        " Two   ┃\n"
        " Three │"
    )


def test_vertical_box_tabs_open_on_the_right():
    assert render_to_string(Tabs(LABELS, 1, look="box", vertical=True), 10, 5) == (
        "  One   │\n"
        "┌───────┘\n"
        "│ Two\n"
        "└───────┐\n"
        "  Three │"
    )


def test_an_unknown_look_is_refused():
    with pytest.raises(ValueError, match="look"):
        Tabs(LABELS, look="round")  # ty: ignore[invalid-argument-type]


def test_a_box_body_joins_the_active_tab():
    text = render_to_string(Tabs(LABELS, 0, look="box", body=Text("hello")), 22, 5)
    assert text == (
        "┌─────┐\n"
        "│ One │ Two   Three\n"
        "│     └──────────────┐\n"
        "│ hello              │\n"
        "└────────────────────┘"
    )


def test_a_vertical_box_body_joins_the_active_tab():
    text = render_to_string(Tabs(LABELS, 0, look="box", vertical=True, body=Text("hi")), 16, 5)
    assert text == (
        "┌──────────────┐\n"
        "│ One     hi   │\n"
        "└───────┐      │\n"
        "  Two   │      │\n"
        "  Three └──────┘"
    )


class Pages(Model):
    tab: int = 0
    name: Field = Field()


def set_tab(m: Pages, tab: int) -> Pages:
    return m.set(tab=tab)


def pages_view(m: Pages):
    body = Input(m.name) if m.tab == 0 else Text(f"page {LABELS[m.tab]}")
    return Tabs(LABELS, m.tab, on_change=set_tab, body=body, vertical=m.tab == 2)


def test_the_body_holds_widgets_that_take_the_focus_and_keys():
    t = Tester(App(Pages(), pages_view), (30, 6))
    assert t.focus != ("name",)  # the tab bar comes first
    t.press("tab").type("hi")
    assert t.model.name.value == "hi"


def test_the_tab_bar_switches_the_body():
    t = Tester(App(Pages(), pages_view), (30, 6))
    t.press("right")
    assert t.model.tab == 1 and "page Two" in t.screen()


def test_vertical_tabs_move_with_up_and_down():
    t = Tester(App(Pages(tab=2), pages_view), (30, 6))
    t.press("up")
    assert t.model.tab == 1


def test_a_click_on_an_empty_body_does_not_focus_the_tabs():
    t = Tester(App(Pages(), pages_view), (30, 6))
    t.press("tab")
    assert t.focus == ("name",)
    t.send(Click(20, 4))
    assert t.focus == ("name",)
