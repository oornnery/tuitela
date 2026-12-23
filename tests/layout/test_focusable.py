"""`Viewport(focusable=True)`: content with nothing focusable scrolls from the keyboard."""

from tuitela import App, AppKeys, Button, Col, SequenceView, Text, Update, Viewport
from tuitela.graphics.sequence.model import Sequence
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


def pick(model, step):
    return step


def tall(model):
    """A widget taller than its Viewport, under another Viewport."""
    calls = Sequence()
    for i in range(40):
        calls = calls.message("A", "B", f"M{i:02}")
    return Col(Viewport(Col(*(Text(f"line {i}") for i in range(LINES))), height=4),
               Viewport(SequenceView(calls, selected_step=model, on_pick_step=pick), grow=1))


def test_the_scroll_keys_work_after_a_tall_focused_widget_left_the_top_of_its_viewport():
    t = Tester(App(None, Update(), tall, keys=AppKeys(quit=())), (30, 16)).press("tab")
    seen = [t.screen()]
    for _ in range(3):
        t.press("pgdn")
        assert t.screen() not in seen
        seen.append(t.screen())
    assert t.press("pgup").screen() == seen[2]
    assert "M39" in t.press("end").screen()
    assert t.press("home").screen() == seen[0]
    assert "line 0" in t.screen()  # the other Viewport never moved


def buttons(model):
    return Viewport(Col(*(Button(f"b{i}", on_click=same, key=f"b{i}") for i in range(20))))


def same(model):
    return model


def test_the_scroll_keys_work_when_the_focused_widget_was_scrolled_out_of_view():
    t = Tester(App(None, Update(), buttons, keys=AppKeys(quit=())), (20, 6)).press("end")
    assert "b19" in t.screen() and "b0 " not in t.screen()
    assert "b0" in t.press("home").screen()


def nested(model):
    inner = Viewport(Col(Button("go", on_click=same, key="go"), *(Text(f"in {i}") for i in range(20))), height=5)
    return Viewport(Col(inner, *(Text(f"out {i}") for i in range(20))))


def test_the_innermost_viewport_takes_the_scroll_keys():
    t = Tester(App(None, Update(), nested, keys=AppKeys(quit=())), (20, 10)).press("end")
    assert "in 19" in t.screen() and "out 0" in t.screen()


def test_with_the_anchor_at_the_bottom_the_keys_go_the_way_they_say():
    lines = Col(*(Text(f"line {i}.") for i in range(40)))

    def view(_m):
        return Viewport(lines, anchor="bottom", focusable=True, key="log", grow=1)

    t = Tester(App(None, view), (20, 6))
    assert "line 39." in t.screen()
    t.press("pgup")
    assert "line 29." in t.screen() and "line 39." not in t.screen()
    t.press("home")
    assert "line 0." in t.screen()
    t.press("pgdn")
    assert "line 10." in t.screen() and "line 0." not in t.screen()
    t.press("end")
    assert "line 39." in t.screen()
