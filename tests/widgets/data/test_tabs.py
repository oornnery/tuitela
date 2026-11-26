"""Tabs with a × to close: `closable=True` or `on_close`."""

from tuitela import App, Model, Update, render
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
