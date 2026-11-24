"""The newer demo pages: one real interaction (keyboard or mouse) on each."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from tuitela import App, Click, Help, Key, Loaded, MouseMove, Paste, Press, Rect, Release, Resource, demo, render
from tuitela.demo.pages.app import async_data
from tuitela.demo.pages.visual import timers
from tuitela.testing import Tester

SIZE = (112, 36)


def open_page(name: str) -> Tester:
    t = Tester(App(demo.Demo(), demo.update, demo.view, subscriptions=demo.subscriptions), SIZE)
    t.app.model = demo.Demo().go(next(i for i, p in enumerate(demo.PAGES) if p.name == name), "page")
    return t.send(demo.app.Tick())


def region(t: Tester, target) -> Rect:
    return next(r for found, r in t.app._last.regions if found == target)


def drag(t: Tester, source, target) -> Tester:
    """Presses on `source`, drags to `target` and releases there."""
    t.click(source)
    end = region(t, target)
    return t.send(MouseMove(end.x, end.y, "left")).send(Release(end.x, end.y))


def test_panes_divider_drags_tooltip_shows_and_menu_picks():
    t = open_page("Panes")
    before = t.model.state.split.ratio
    divider = region(t, ("split", "divider"))
    t.click(("split", "divider")).send(MouseMove(divider.x + 20, divider.y, "left"))
    t.send(Release(divider.x + 20, divider.y))
    assert t.model.state.split.ratio > before and not t.model.state.split.dragging
    button = region(t, "context")
    t.send(MouseMove(button.x, button.y))
    assert "opens the context menu" in t.screen()
    t.press("m", "enter")
    assert t.model.state.picked == "Open"


def test_choices_stepper_advances_and_multiselect_toggles():
    t = open_page("Choices")
    t.click("next")
    assert t.model.state.step == 1
    t.press("right", "left", "left")
    assert t.model.state.step == 0
    t.click(("lang", 2))
    assert t.model.state.langs.chosen == {0, 2}


def test_choices_tab_walks_key_value_cells_then_leaves():
    t = open_page("Choices")
    t.press("tab", "tab", "tab").type("Accept")
    assert t.model.state.focus.current == "kv" and t.model.state.kv.pairs() == (("Accept", ""),)
    t.press("tab", "tab")
    assert t.model.state.focus.current == "tabs"


def test_pickers_date_answer_shows_up():
    t = open_page("Pickers")
    t.press("d")
    assert t.dialog is not None
    t.press("enter")
    assert t.model.state.day == f"{date.today():%Y-%m-%d}" and t.model.state.day in t.screen()


def test_editing_find_selects_and_copy_sends_to_clipboard():
    t = open_page("Editing")
    t.press("tab", "enter")
    assert t.model.state.text.selected_text == "study"
    t.press("alt+c")
    assert t.app.copied == "study" and "copied" in t.toasts[-1]
    t.press("tab", "ctrl+a", "backspace", "ctrl+z")
    assert t.model.state.text.value.startswith("Monday")


def test_dragdrop_moves_card_between_lists_and_lists_dropped_files():
    t = open_page("Drag and drop")
    drag(t, ("todo", 0), ("done", 0))
    assert t.model.state.done[0] == "wash the dishes" and "wash the dishes" not in t.model.state.todo
    drag(t, ("days", 0), ("days", 2))
    assert t.model.state.tabs[2] == "monday"
    t.send(Paste(str(Path(__file__))))
    assert Path(__file__).name in t.screen()


def test_timers_pulse_moves_the_clocks_only_while_running():
    t = open_page("Timers")
    assert timers.subscriptions(t.model.state) == []
    t.press(" ", "c")
    for _ in range(10):
        t.send(timers.Pulse())
    assert round(t.model.state.watch.elapsed, 6) == 1.0 and t.model.state.timer.remaining < timers.COUNTDOWN
    assert "running" in t.screen() and timers.subscriptions(t.model.state)


def test_graphics_qr_follows_the_typed_text():
    t = open_page("Graphics")
    t.click(("section", 2))
    before = t.screen()
    t.type("x")
    assert t.model.state.text.value == "https://example.comx" and t.screen() != before


def test_async_data_failure_shows_error_and_retry_recovers(monkeypatch):
    monkeypatch.setattr(async_data, "DELAY", 0)
    t = open_page("Async data")
    assert t.model.state.data.is_loading
    t.send(Loaded("langs", Resource.ready(async_data.LANGS)))
    t.press("f")
    _, cmd = async_data.update(t.model.state, Key("r"))
    t.press("r").send(cmd())
    assert "failed" in t.screen() and t.model.state.data.error
    _, cmd = async_data.update(t.model.state, Key("r"))
    t.press("r").send(cmd())
    assert t.model.state.data.value == async_data.LANGS and "Haskell" in t.screen()


def test_diagrams_redraw_while_typing_and_click_marks_a_node():
    t = open_page("Diagrams")
    assert "Decision" in t.screen()
    t.click(("drawing", "B"))
    assert t.model.state.selected == "B"
    t.press("f2")
    assert "Database" in t.screen() and t.model.state.selected is None
    t.press("enter").type("x y")
    assert "line 7" in t.screen()  # invalid text becomes an error message, not an exception


def test_menu_bar_opens_submenu_and_picks_by_key_and_click():
    t = open_page("Panes")
    t.press("b", "down", "down", "right")
    assert "PNG" in t.screen() and "Save" in t.screen()
    t.press("down", "enter")
    assert t.model.state.picked == "SVG" and t.model.state.bar.sub is None
    t.click(("bar", 2)).click(("bar", 2, 1))
    assert t.model.state.picked == "About"
    t.click(("bar", 0)).press("esc")
    assert t.model.state.bar.sub is None and t.model.focus == "page"


def test_pickers_save_dialog_answers_with_the_new_path():
    t = open_page("Pickers")
    t.press("s")
    assert "Save file" in t.screen() and "notes.txt" in t.screen()
    t.press("enter")
    assert "notes.txt" in t.model.state.saved


def test_workers_keep_running_while_another_page_is_open():
    async def script(pilot):
        workers = next(i for i, p in enumerate(demo.PAGES) if p.name == "Workers")
        pilot.app.model = pilot.model.go(workers, "page")
        await pilot.press("p")
        pilot.app.model = pilot.model.go(0, "page")  # leave the page while the job runs
        for _ in range(200):
            await pilot.pause(0.02)
            if "done" in dict(pilot.model.states[workers].status)["primes"]:
                return
        raise AssertionError("the job never reported back")

    final = App(demo.Demo(), demo.update, demo.view, subscriptions=demo.subscriptions).run(
        autopilot=script, headless=True, size=SIZE)
    workers = next(i for i, p in enumerate(demo.PAGES) if p.name == "Workers")
    assert final.section == 0 and "primes below" in dict(final.states[workers].status)["primes"]


def test_mouse_reaches_tags_paginator_and_a_still_click_is_not_a_drag():
    t = open_page("Controls")
    t.click("tags")
    assert t.model.state.sel == 2
    t = open_page("Tabs")
    t.click(("tabs", 2)).click(("notes", 2))
    assert t.model.state.note == 2
    t = open_page("Drag and drop")
    tab = region(t, ("days", 2))
    t.click(("days", 2)).send(MouseMove(tab.x, tab.y, "left"))  # motion reported inside the pressed cell
    assert not t.model.state.tab_drag.active
    t.send(MouseMove(tab.x + 1, tab.y, "left"))
    assert t.model.state.tab_drag.active
    t.send(Release(tab.x + 1, tab.y))
    assert t.model.state.tab_drag.source is None


def test_click_outside_closes_the_open_menu_bar():
    t = open_page("Panes")
    t.click(("bar", 0))
    assert t.model.state.bar.sub is not None and "ctrl+s" in t.screen()  # the File menu is open
    t.click("context")  # anything that is not the menu
    assert t.model.state.bar.sub is None and "ctrl+s" not in t.screen()


def test_form_select_keeps_the_keys_while_open_and_closes_on_outside_click():
    t = open_page("Form")
    t.app.model = t.model.set(states=tuple(
        s.set(focus=s.focus.to("mode")) if i == t.model.section else s for i, s in enumerate(t.model.states)))
    t.press("enter", "down", "down")
    state = t.model.state
    assert state.mode.open and state.mode.highlighted == 2 and state.focus.current == "mode"  # arrows stay inside
    t.press("enter")
    assert t.model.state.mode.value == "off" and not t.model.state.mode.open
    t.press("enter").click("terms")
    assert not t.model.state.mode.open  # a click outside closes the dropdown
    t.click("mode").click(("mode", 1))
    assert t.model.state.mode.value == "manual"


def test_search_keeps_the_selection_on_a_visible_row():
    t = open_page("Table")
    t.press("end")
    last = t.model.state.row.index
    t.press("/", *"rust")
    assert t.model.state.row.index == 0 and t.model.state.row.count == 1 and last > 0
    t.press("esc")
    assert t.model.state.row.count > 1
    t = open_page("Lists")
    t.press("end", "/", *"purple", "enter")
    assert t.model.state.fruit.count == 2 and t.model.state.fruit.index == 1


def test_each_key_of_a_footer_hint_is_its_own_button():
    buf = render(Help([("↑/k/↓/j", "move"), ("←↑↓→", "day"), ("/", "search")], wrap=False), 60, 1)
    keys = {(r.x, target.key) for target, r in buf.regions}
    assert {(0, "up"), (2, "k"), (4, "down"), (6, "j")} <= keys  # one button per key
    assert {"left", "up", "down", "right", "/"} <= {key for _, key in keys}
    whole = next(r for target, r in buf.regions if target == Press("up") and r.w > 1)
    assert whole.w == len("↑/k/↓/j move")  # the description still presses the first key


def test_focus_key_and_esc_reach_the_menu_and_the_wheel_scrolls_it():
    t = open_page("Finder")
    t.type("app")
    t.press("esc")
    assert t.model.focus == "page" and t.model.state.files.query.value == ""  # first esc clears the search
    t.press("esc")
    assert t.model.focus == "nav"  # with nothing typed, esc goes back to the menu
    t.press("f6")
    assert t.model.focus == "page"
    t.type("app").press("f6")
    assert t.model.focus == "nav" and t.model.state.files.query.value == "app"  # f6 works even while typing
    before = t.screen()
    t.scroll(1, "sidebar")
    assert t.model.nav_scroll is not None and t.screen() != before and t.model.page.name == "Finder"
    t.press("down")
    assert t.model.nav_scroll is None  # choosing a page makes the menu follow the selection again


def test_dragging_the_divider_resizes_the_menu():
    t = open_page("Text")
    divider = region(t, ("shell", "divider"))
    before = t.model.split.ratio
    t.send(Click(divider.x, divider.y + 3)).send(MouseMove(divider.x + 15, divider.y + 3, "left"))
    t.send(Release(divider.x + 15, divider.y + 3))
    assert t.model.split.ratio > before and not t.model.split.dragging
    assert region(t, ("shell", "divider")).x > divider.x
