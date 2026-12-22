"""Tabs with a × to close: `closable=True` or `on_close`."""

from functools import partial

import pytest

from tuitela import Align, App, Button, Clickable, Layers, Model, Text, Update, render
from tuitela.render.options import TabsLook
from tuitela.testing import Tester
from tuitela.widgets.data.tabs import Tabs


def test_closable_tabs_close_target_is_separate():
    buf = render(Tabs(["one", "two"], 0, closable=True, id="tabs"), 30, 2)
    line = buf.lines()[0]
    assert "one  ×" in line and "two  ×" in line  # a space between the label and its ×
    close = line.index("×")
    assert buf.target_at(close, 0) == ("tabs", "close", 0)
    assert buf.target_at(1, 0) == ("tabs", 0)


class Files(Model):
    files: tuple = ("a.py", "b.py", "c.py")
    tab: int = 0


def close_file(m: Files, i: int) -> Files:
    return m.set(files=m.files[:i] + m.files[i + 1 :], tab=min(m.tab, len(m.files) - 2))


def files_view(m: Files):
    return Tabs(m.files, m.tab, on_close=close_file, id="tabs")


def test_tabs_with_on_close_show_the_x_and_close_with_a_click_or_delete():
    t = Tester(App(Files(), Update(), files_view), (40, 3))
    assert "a.py  ×" in t.screen()
    t.click(("tabs", "close", 1))
    assert t.model.files == ("a.py", "c.py")
    t.press("delete")
    assert t.model.files == ("c.py",)


def test_tabs_without_on_close_have_no_x():
    assert "×" not in render(Tabs(["one", "two"], 0), 30, 2).lines()[0]


LONG = tuple(f"tab{i}" for i in range(10))  # each tab is 6 columns wide with its padding


def long_tabs(active: int, look: TabsLook = "line"):
    return Tabs(LONG, active, id="tabs", look=look)


def test_tabs_wider_than_the_area_scroll_to_keep_the_active_one_in_sight():
    assert "tab0" in render(long_tabs(0), 30, 2).lines()[0]
    for look in ("line", "box", "pill"):
        for active in range(len(LONG)):
            buf = render(long_tabs(active, look), 30, 3)
            assert f"tab{active}" in "\n".join(buf.lines()), (look, active)


def test_a_mark_shows_where_tabs_are_hidden():
    first = render(long_tabs(0), 30, 2).lines()[0]
    assert first.endswith("›") and "‹" not in first
    middle = render(long_tabs(5), 30, 2).lines()[0]
    assert middle.startswith("‹") and middle.endswith("›")
    last = render(long_tabs(9), 30, 2).lines()[0]
    assert last.startswith("‹") and "›" not in last
    assert "‹" not in render(Tabs(LONG[:3], 2), 30, 2).lines()[0]


def test_clicks_on_scrolled_tabs_hit_the_tab_drawn_there():
    buf = render(long_tabs(8), 30, 2)
    line = buf.lines()[0]
    shown = [i for i in range(len(LONG)) if f"tab{i}" in line]
    assert 8 in shown and 0 not in shown
    for i in shown:
        assert buf.target_at(line.index(f"tab{i}"), 0) == ("tabs", i)


class Scrolled(Model):
    tab: int = 0


def set_scrolled(m: Scrolled, i: int) -> Scrolled:
    return m.set(tab=i)


def scrolled_view(m: Scrolled):
    return Tabs(LONG, m.tab, on_change=set_scrolled, id="tabs")


def test_keys_move_through_hidden_tabs_and_the_view_follows():
    t = Tester(App(Scrolled(), Update(), scrolled_view), (30, 3))
    t.press("tab")
    t.press(*["right"] * 7)
    assert t.model.tab == 7 and "tab7" in t.screen()
    t.click(("tabs", 6))
    assert t.model.tab == 6


class Open(Model):
    files: tuple = ("one", "two")
    tab: int = 0


def set_open(m: Open, i: int) -> Open:
    return m.set(tab=i)


def add_file(m: Open) -> Open:
    return m.set(files=(*m.files, f"new{len(m.files)}"), tab=len(m.files))


def plus(kind: str):
    return Button("+", on_click=add_file) if kind == "button" else Clickable(Text("+"), on_click=add_file)


def open_view(m: Open, *, look: TabsLook = "line", kind: str = "clickable", vertical: bool = False):
    return Tabs(m.files, m.tab, on_change=set_open, trailing=plus(kind), look=look, vertical=vertical, id="tabs",
                body=Text("the page"))


@pytest.mark.parametrize("vertical", [False, True])
@pytest.mark.parametrize("look", ["line", "box", "pill"])
def test_a_trailing_item_comes_after_the_last_tab_and_takes_its_click(look, vertical):
    t = Tester(App(Open(), Update(), partial(open_view, look=look, vertical=vertical)), (40, 9))
    lines = t.screen().splitlines()
    row = next(y for y, line in enumerate(lines) if "+" in line)
    if vertical:
        assert "two" in lines[row - 1]
    else:
        assert lines[row].index("two") < lines[row].index("+") <= lines[row].index("two") + len("two") + 3
    t.click(text="+")
    assert t.model.files == ("one", "two", "new2") and t.model.tab == 2
    t.click(text="one")
    assert t.model.tab == 0


def test_a_trailing_button_takes_its_click_and_the_focus():
    t = Tester(App(Open(), Update(), partial(open_view, kind="button")), (40, 6))
    t.click(text="+")
    assert len(t.model.files) == 3
    t.press("enter")
    assert len(t.model.files) == 4


@pytest.mark.parametrize("look", ["line", "box", "pill"])
def test_a_trailing_item_stays_in_sight_when_the_row_scrolls(look):
    for active in range(len(LONG)):
        lines = render(Tabs(LONG, active, look=look, trailing=Text("+")), 30, 3).lines()
        line = next(line for line in lines if "+" in line)
        assert f"tab{active}" in line and len(line) <= 30, (look, active)
        assert ("›" in line) == ("tab9" not in line) and line.rindex("+") > line.rindex("tab")


def test_trailing_shows_without_tabs_and_in_a_narrow_row():
    assert "+" in render(Tabs((), 0, trailing=Text("+")), 10, 2).lines()[0]
    assert Tabs(("one",), 0, trailing=Text("+")).measure(40)[0] == len(" one ") + 2
    render(Tabs(LONG, 3, trailing=Text("+")), 1, 2)


def test_a_clickable_drawn_over_a_focusable_widget_gets_its_click():
    def view(m: Open):
        return Layers(Tabs(m.files, m.tab, on_change=set_open, width=30),
                      Align(plus("clickable"), "right", "top"))

    t = Tester(App(Open(), Update(), view), (30, 3))
    t.click(text="+")
    assert len(t.model.files) == 3
