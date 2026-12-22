"""Tabs with a × to close: `closable=True` or `on_close`."""

from tuitela import App, Model, Update, render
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
