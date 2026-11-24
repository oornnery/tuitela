"""Menus: lists, bars and context menus."""

import pytest

from tuitela import (
    App,
    Click,
    Field,
    Footer,
    Input,
    Key,
    Model,
    MouseMove,
    Text,
    Update,
    col,
    render,
    render_to_string,
)
from tuitela.layout.menu import Menu, MenuItem, MenuState, menu
from tuitela.testing import Tester


def run_dialog(items, at, size=(80, 24)):
    """A Tester whose "o" opens the context menu; `got` collects ("pick", label) and ("cancel", None)."""
    got = []

    def picked(m, label):
        got.append(("pick", label))
        return m

    def cancelled(m):
        got.append(("cancel", None))
        return m

    update = Update()
    update.key("o")(lambda m: (m, menu(items, on_pick=picked, on_cancel=cancelled, at=at)))
    return Tester(App(0, update, lambda m: Text("background")), size=size), got


def press_all(state, *keys):
    for name in keys:
        state = state.handle(Key(name))
    return state


BAR = [("File", ["Open", ("Save", "ctrl+s"), ("Export", ["PNG", "SVG"])]), ("Help", ["About"])]


def test_menu_renders_separator_shortcuts_and_skips_disabled():
    items = ["Open", ("Save", "ctrl+s"), None, MenuItem("Delete", disabled=True), "Quit"]
    state = MenuState(items=items)
    buf = render(Menu(state.items, state.index, id="m"), 24, 5)
    lines = buf.lines()
    assert "Save" in lines[1] and lines[1].endswith("ctrl+s") and "─" in lines[2]
    assert buf.target_at(2, 1) == ("m", 1) and buf.target_at(2, 3) is None
    state = state.handle(Key("down")).handle(Key("down"))
    assert state.current.label == "Quit"  # skipped the separator and the disabled item


def test_menu_state_rejects_menu_without_enabled_items():
    with pytest.raises(ValueError):
        MenuState(items=[None, MenuItem("x", disabled=True)])


def test_menu_dialog_picks_and_cancels():
    t, got = run_dialog(["Copy", "Paste", None, "Quit"], (5, 3))
    t.press("o")
    assert "Copy" in t.screen().split("\n")[4]
    t.press("down", "enter")
    t.press("o").click(("menu", 3))
    t.press("o", "esc")
    assert got == [("pick", "Paste"), ("pick", "Quit"), ("cancel", None)]


def test_menu_bar_opens_submenus_with_keys_and_picks_the_leaf():
    bar = MenuState(items=BAR, horizontal=True)
    assert bar._picked(Key("enter")) is None  # "File" has a submenu: enter opens it, does not pick it
    bar = press_all(bar, "enter", "down", "down", "right")
    assert bar.leaf.current.label == "PNG"
    screen = render_to_string(Menu(bar), 50, 8)
    assert "File" in screen and "Export" in screen and "SVG" in screen
    assert bar._picked(Key("enter")).label == "PNG"
    bar = press_all(bar, "left")  # closes only the inner submenu
    assert bar.leaf.current.label == "Export" and bar.sub is not None
    bar = press_all(bar, "right")
    assert bar.current.label == "File" and bar.leaf.current.label == "PNG"
    bar = press_all(bar, "right")  # PNG has no submenu: the key goes back to the bar, which switches menus
    assert bar.current.label == "Help" and bar.leaf.current.label == "About"
    assert press_all(bar, "esc").sub is None and not press_all(bar, "esc").handles(Key("esc"))


def test_menu_bar_click_and_hover_follow_targets():
    bar = MenuState(items=BAR, horizontal=True)
    tag = "bar"  # the tag of the click targets of the Menu that draws the state
    assert not bar.handles(Click(0, 0, target=("other", 0)), tag) and not bar.handles(Click(0, 0), tag)
    assert bar.handle(MouseMove(0, 0, target=("bar", 1)), tag).index == 0  # a closed bar does not open on hover
    bar = bar.handle(Click(0, 0, target=("bar", 0)), tag)
    buf = render(Menu(bar, id=tag), 50, 8)
    assert {("bar", 0), ("bar", 1), ("bar", 0, 0), ("bar", 0, 2)} <= {t for t, _ in buf.regions}
    bar = bar.handle(MouseMove(0, 0, target=("bar", 0, 2)), tag)
    assert bar.leaf.current.label == "PNG"
    assert bar._picked(Click(0, 0, target=("bar", 0, 2)), tag) is None  # an item with a submenu is not a pick
    assert bar._picked(Click(0, 0, target=("bar", 0, 2, 1)), tag).label == "SVG"
    assert bar.handle(Click(0, 0, target=("bar", 0)), tag).sub is None  # clicking again closes it


def test_context_menu_dialog_walks_into_submenu():
    t, got = run_dialog(["Copy", ("More", ["Rename", "Delete"])], (2, 1))
    t.press("o", "down", "enter", "down")
    assert "Delete" in t.screen()
    t.press("esc")  # closes the submenu, the menu stays open
    assert t.dialog is not None
    t.press("right", "down", "enter")
    assert got == [("pick", "Delete")]


# ---------------------------------------------------------------- wired by the App: Menu(m.bar, on_pick=run)


class Window(Model):
    bar: MenuState = MenuState(items=BAR, horizontal=True)
    note: Field = Field()
    ran: tuple = ()


def run(m: Window, label: str) -> Window:
    return m.set(ran=(*m.ran, label))


def window_view(m: Window):
    return col(Menu(m.bar, on_pick=run), Input(m.note), Footer())


def window() -> Tester:
    return Tester(App(Window(), Update(), window_view), (50, 12))


def click_text(t: Tester, text: str) -> Tester:
    for y, line in enumerate(t.screen().split("\n")):
        if text in line:
            return t.send(Click(line.index(text), y))
    raise AssertionError(f"{text!r} is not on screen")


def test_menu_bar_keys_open_walk_and_pick_with_a_callback():
    t = window().press("enter")
    assert t.model.bar.open and "Open" in t.screen() and "open/pick" in t.screen()
    t.press("down", "down", "right", "enter")
    assert t.model.ran == ("PNG",) and not t.model.bar.open


def test_menu_bar_clicks_open_pick_and_close_outside():
    t = window()
    click_text(t, "Help")
    assert t.model.bar.open and t.model.bar.current.label == "Help"
    click_text(t, "About")
    assert t.model.ran == ("About",) and not t.model.bar.open
    click_text(t, "File")
    t.send(Click(40, 10))  # outside: closes, the focus stays on the bar
    assert not t.model.bar.open and t.focus == ("bar",) and t.model.ran == ("About",)


def test_tab_closes_an_open_submenu_then_moves_the_focus():
    t = window().press("enter", "tab")
    assert not t.model.bar.open and t.focus == ("bar",)
    t.press("tab")
    assert t.focus == ("note",)


def chose(m: Window, label: str) -> Window:
    return m.set(ran=(*m.ran, label))


def dismissed(m: Window) -> Window:
    return m.set(ran=(*m.ran, "cancelled"))


def open_context(m: Window):
    return m, menu(["Copy", ("More", ["Rename", "Delete"])], on_pick=chose, on_cancel=dismissed, at=(2, 1))


def test_context_menu_answers_through_callbacks_only():
    update = Update()
    update.key("f2")(open_context)
    t = Tester(App(Window(), update, window_view), (50, 12))
    t.press("f2", "down", "enter", "down", "enter")
    assert t.model.ran == ("Delete",) and t.dialog is None
    t.press("f2", "esc")
    assert t.model.ran == ("Delete", "cancelled")
    _, out = menu(["Copy"], on_pick=chose).dialog.handle(Key("enter"))
    assert [type(o).__name__ for o in out] == ["Call"]  # no Picked message: the callback itself
