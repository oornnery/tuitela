"""Tabs (closable with on_close), Finder and the find dialog with callbacks; Log and LogState."""

import pytest

from tuitela import App, Col, Model, Scroll, Text, Update
from tuitela.render.options import LogLevel
from tuitela.testing import Tester
from tuitela.widgets.data.finder import Finder, FinderState, find
from tuitela.widgets.data.log import Log, LogState
from tuitela.widgets.data.tabs import Tabs

PATHS = ("README.md", "src/app.py", "src/finder.py")


class Shell(Model):
    tab: int = 0
    tabs: tuple = ("one", "two", "three")
    files: FinderState = FinderState(PATHS)
    opened: str = ""
    cancelled: bool = False
    log: LogState = LogState(max_lines=5)


def set_tab(m: Shell, i: int) -> Shell:
    return m.set(tab=i)


def close_tab(m: Shell, i: int) -> Shell:
    return m.set(tabs=m.tabs[:i] + m.tabs[i + 1 :], tab=min(m.tab, len(m.tabs) - 2))


def open_file(m: Shell, path: str) -> Shell:
    return m.set(opened=path)


def cancel(m: Shell) -> Shell:
    return m.set(cancelled=True)


def preview(path: str) -> Text:
    return Text(f"preview of {path}")


def tabs_view(m: Shell):
    return Col(Tabs(m.tabs, m.tab, on_change=set_tab, id="tabs"),
               Tabs(m.tabs, m.tab, on_change=set_tab, on_close=close_tab, id="closable"))


def test_tabs_change_with_arrows_and_clicks():
    t = Tester(App(Shell(), Update(), tabs_view), (40, 4))
    t.press("right", "right", "right")
    assert t.model.tab == 2
    t.press("h")
    assert t.model.tab == 1
    t.click(("tabs", 0))
    assert t.model.tab == 0


def test_closable_tabs_close_with_the_x_or_delete():
    t = Tester(App(Shell(), Update(), tabs_view), (40, 4))
    t.click(("closable", "close", 1))
    assert t.model.tabs == ("one", "three") and t.focus == ("#", "Tabs", 1)
    t.press("delete")
    assert t.model.tabs == ("three",)


def finder_view(m: Shell):
    return Finder(m.files, on_pick=open_file, preview=preview, id="f")


def test_finder_types_moves_and_picks_with_enter_or_a_click():
    t = Tester(App(Shell(), Update(), finder_view), (60, 8))
    t.type("fin").press("enter")
    assert t.model.opened == "src/finder.py"
    t.press("ctrl+u")
    t.send(Scroll(1, 2, 1))
    assert t.model.files.index == 1
    t.click(("f", 0))
    assert t.model.files.index == 0
    t.click(("f", 0))
    assert t.model.opened == "README.md"
    assert "preview of README.md" in t.screen()


def open_finder(m: Shell):
    return m, find(PATHS, on_pick=open_file, on_cancel=cancel, preview=preview, title="Files")


def main_view(m: Shell):
    return Text("main")


def test_the_find_dialog_calls_back():
    update = Update()
    update.key("ctrl+f")(open_finder)
    t = Tester(App(Shell(), update, main_view), (100, 30))
    t.press("ctrl+f").type("readme").press("enter")
    assert t.model.opened == "README.md" and t.dialog is None
    t.press("ctrl+f", "esc")
    assert t.model.cancelled


def log_view(m: Shell):
    return Log(m.log, timestamps=True, id="log")


def write_lines(m: Shell, count: int, level: LogLevel = "info") -> Shell:
    log = m.log
    for i in range(count):
        log = log.write(f"line {i}", level=level)
    return m.set(log=log)


def test_log_keeps_the_last_lines_and_follows_the_end():
    t = Tester(App(write_lines(Shell(), 8), Update(), log_view), (30, 3))
    assert len(t.model.log.lines) == 5
    assert t.screen().split("\n")[-1].endswith("line 7")


def test_scrolled_up_the_log_stays_and_counts_new_lines():
    t = Tester(App(write_lines(Shell(), 5), Update(), log_view), (30, 3))
    t.press("up")
    assert t.screen().split("\n")[-1].endswith("line 3")
    t.app.model = t.model.set(log=t.model.log.write("late\nlater", level="error"))
    t.resize(30, 3)
    assert "↓ 2 new lines" in t.screen()
    t.click(("log", "end"))
    assert t.model.log.offset == 0 and t.screen().split("\n")[-1].endswith("later")
    t.send(Scroll(1, 1, -3)).press("end")
    assert t.model.log.offset == 0 and t.model.log.unseen == 0


def test_log_write_rejects_an_unknown_level_and_splits_lines():
    log = LogState().write("a\nb", level="warning")
    assert [line.text for line in log.lines] == ["a", "b"] and log.lines[0].level == "warning"
    with pytest.raises(ValueError, match="level"):
        log.write("x", level="loud")  # ty: ignore[invalid-argument-type]
    assert len(log.clear()) == 0
