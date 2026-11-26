"""`Viewport(focusable=True)`: content with nothing focusable scrolls from the keyboard."""

from tuitela import App, AppKeys, Col, Text, Update, Viewport
from tuitela.testing import Tester

LINES = 50


def view(model):
    return Viewport(Col(*(Text(f"line {i}") for i in range(LINES))), focusable=True)


def plain(model):
    return Viewport(Col(*(Text(f"line {i}") for i in range(LINES))))


def test_a_focusable_viewport_takes_the_focus_and_scrolls_with_pgdn():
    t = Tester(App(None, Update(), view, keys=AppKeys(quit=())), (20, 5))
    assert t.focus is not None and "line 0" in t.screen()
    t.press("pgdn")
    assert "line 0" not in t.screen()
    t.press("home")
    assert "line 0" in t.screen()


def test_by_default_a_viewport_is_never_focused():
    t = Tester(App(None, Update(), plain, keys=AppKeys(quit=())), (20, 5))
    t.press("pgdn")
    assert t.focus is None and "line 0" in t.screen()
