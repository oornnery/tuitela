"""The multiplexer example: its layout and its keys, with shells that are never started."""

import mux
import pytest

from tuitela import App, AppKeys
from tuitela.testing import Tester


def running(size: tuple[int, int]) -> Tester:
    first, _start = mux.new_tab(mux.Mux())
    return Tester(App(first, mux.update, mux.view, suspend=False, keys=AppKeys(quit=(), theme=None),
                      confirm_quit=mux.quit_question), size)


def last_line(t: Tester) -> str:
    return t.screen().rstrip().splitlines()[-1]


@pytest.mark.parametrize("size", [(60, 20), (80, 24), (120, 40)])
def test_the_status_line_tells_the_way_to_every_key(size):
    t = running(size)
    assert "ctrl+b  then ? every key" in last_line(t) and "d quit" in last_line(t)
    t.press("ctrl+b")
    assert "? every key" in last_line(t) and "d quit" in last_line(t) and "…" not in last_line(t)
    t.press("?")
    assert t.dialog is not None
    for _keys, what in mux.EVERY_KEY:
        assert what in t.screen()
    t.press("esc")
    assert t.dialog is None and t.focus == ("terms", 0)


@pytest.mark.parametrize("key", ["?", "d", "t"])
def test_a_closed_dialog_gives_the_keys_back_to_the_shell(key):
    t = running((80, 24))
    t.press("ctrl+b", key)
    assert t.dialog is not None
    t.press("esc")
    assert t.running and t.dialog is None and t.focus == ("terms", 0)


def test_next_and_previous_tab_go_around():
    t = running((80, 24))
    t.press("ctrl+b", "c", "ctrl+b", "c")
    assert len(t.model.tabs) == 3 and t.model.tab == 2
    t.press("ctrl+b", "n")
    assert t.model.tab == 0 and t.focus == ("terms", 0)
    t.press("ctrl+b", "p")
    assert t.model.tab == 2 and t.focus == ("terms", 2)


def test_every_listed_key_does_something():
    listed = {key for keys, _what in mux.EVERY_KEY for key in keys.split()}
    acts = {*mux.AFTER_PREFIX, *mux.DIRECTIONS, "arrows", "1-9", mux.PREFIX}
    assert listed <= acts and set(mux.AFTER_PREFIX) - {"?"} <= listed
