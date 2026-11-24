"""Every demo page, driven by mouse and by keyboard: what a key does a click does, and the other way around."""

from __future__ import annotations

import pytest

from tuitela import App, Click, Key, KeyValueState, Rect, Scroll, SelectState, Suggest, demo
from tuitela.core.keys import Press
from tuitela.demo.pages.app import log
from tuitela.demo.pages.basics import layout_extra
from tuitela.demo.pages.data import files
from tuitela.testing import Tester

SIZE = (120, 36)


def open_page(name: str) -> Tester:
    t = Tester(App(demo.Demo(), demo.update, demo.view, subscriptions=demo.subscriptions), SIZE)
    t.app.model = demo.Demo().go(next(i for i, p in enumerate(demo.PAGES) if p.name == name), "page")
    return t.send(demo.app.Tick())


def region(t: Tester, target) -> Rect:
    return next(r for found, r in t.app._last.regions if found == target)


def has(t: Tester, target) -> bool:
    return any(found == target for found, _ in t.app._last.regions)


def wheel(t: Tester, target, delta: int) -> Tester:
    r = region(t, target)
    return t.send(Scroll(r.x, r.y, delta))


def footer_keys(t: Tester) -> list[str]:
    return [found.key for found, _ in t.app._last.regions if isinstance(found, Press)]


# ---------------------------------------------------------------- every page


@pytest.mark.parametrize("name", [p.name for p in demo.PAGES])
def test_code_sample_fits_the_code_box(name: str):
    page = next(p for p in demo.PAGES if p.name == name)
    assert all(len(line) <= 86 for line in page.code.strip("\n").splitlines())  # cut at 120 columns otherwise


@pytest.mark.parametrize("name", ["Text", "Layout", "Components", "Charts", "Animations", "Events"])
def test_esc_leaves_a_page_without_transient_parts(name: str):
    t = open_page(name)
    t.press("esc")
    assert t.model.focus == "nav"


# ---------------------------------------------------------------- Basics


def test_layout_extras_drawer_takes_the_keys_and_closes_on_esc_pick_or_outside_click():
    t = open_page("Layout extras")
    t.press("d", "down", "enter")
    assert t.model.state.place == 1 and not t.model.state.drawer
    t.press("d", "esc")
    assert not t.model.state.drawer and t.model.focus == "page"  # esc closed the drawer, not the page
    t.press("d").click(("tasks", 2))
    assert not t.model.state.drawer and t.model.state.row == 0  # the outside click only closed it
    t.press("d")
    for _ in range(layout_extra.SLIDE_FRAMES):  # the drawer slides in
        t.send(demo.app.Tick())
    t.click(("place", 3))
    assert t.model.state.place == 3 and not t.model.state.drawer and "picked: archive" in t.screen()


def test_layout_extras_rows_move_by_key_and_click_selects():
    t = open_page("Layout extras")
    t.click(("tasks", 1)).send(demo.app.Tick())
    assert t.model.state.row == 1 and not t.model.state.drag.active
    first = t.model.state.rows[1]
    t.press("shift+down")
    assert t.model.state.rows[2] == first and t.model.state.row == 2
    t.press("up")
    assert t.model.state.row == 1


def test_panes_context_menu_closes_on_esc_and_bar_owns_the_keys_while_open():
    t = open_page("Panes")
    t.click("context")
    assert t.dialog is not None
    t.press("esc")
    assert t.dialog is None and t.model.state.picked == "(cancelled)"
    t.press("b")
    assert "m" not in footer_keys(t)  # while the bar is open, m does not open the context menu
    t.press("m")
    assert t.dialog is None and t.model.state.bar.sub is not None


# ---------------------------------------------------------------- Input


def test_form_tab_closes_the_open_select_and_an_outside_click_still_lands():
    t = open_page("Form")
    t.click("mode")
    assert t.model.state.mode.open and t.model.state.focus.current == "mode"
    t.press("tab")
    assert not t.model.state.mode.open and t.model.state.focus.current == "mode"  # tab closed it, focus stays
    t.press("tab")
    assert t.model.state.focus.current == "terms"
    t.click("mode").click("active")
    assert not t.model.state.mode.open and not t.model.state.active  # closed, and the switch got the click too
    assert t.model.state.focus.current == "active"
    t.click("mode").press("esc")
    assert not t.model.state.mode.open and t.model.focus == "page"


def test_form_click_focuses_each_field_and_the_name_takes_typing():
    t = open_page("Form")
    t.click("notes").type("hi")
    assert t.model.state.focus.current == "notes" and t.model.state.notes.value == "hi"
    t.click("active")
    assert not t.model.state.active and t.model.state.focus.current == "active"
    t.press(" ")
    assert t.model.state.active


def test_forms_extra_click_on_a_field_moves_the_focus_from_the_tree():
    t = open_page("Forms extra")
    t.press("f2", "down")
    assert t.model.state.focus.current == "ast" and t.model.state.sel == 1
    t.click(("signup", "email")).type("a@b.co")
    assert t.model.state.focus.current == "form" and t.model.state.form.values["email"] == "a@b.co"
    t.click(("ast", 0))
    assert t.model.state.focus.current == "ast" and t.model.state.sel == 0


def test_fields_click_focuses_the_clicked_field():
    t = open_page("Fields")
    t.click(("field", 1)).type("!")
    assert t.model.state.sel == 1 and t.model.state.fields[1].value == "secret!"
    t.press("shift+tab")
    assert t.model.state.sel == 0


def test_editing_click_switches_between_text_and_search():
    t = open_page("Editing")
    t.click("search")
    assert t.model.state.focus.current == "search"
    t.click("text")
    assert t.model.state.focus.current == "text"


def test_validation_click_and_arrows_move_between_fields():
    t = open_page("Validation")
    t.click(("vfield", 3)).type("abc")
    assert t.model.state.sel == 3 and t.model.state.fields[3].value == "abc"
    t.press("up")
    assert t.model.state.sel == 2


def test_autocomplete_click_outside_closes_the_dropdown_and_focuses_what_was_clicked():
    t = open_page("Autocomplete")
    t.type("Acc")
    assert has(t, ("header", 0)) and "Accept-Charset" in t.screen()
    t.click("lang")
    assert t.model.state.focus.current == "lang" and not t.model.state.header.open
    assert not has(t, ("header", 0))
    t.press("shift+tab")
    assert not has(t, ("header", 0))  # it stays closed when the field gets the focus back


def test_autocomplete_dropdown_keeps_the_keys_and_picks_by_click():
    t = open_page("Autocomplete")
    t.type("Acc").press("down")
    assert t.model.state.focus.current == "header" and t.model.state.header.index == 1
    assert "tab" not in footer_keys(t)  # the focus shortcut is off while the dropdown shows
    t.click(("header", 2))
    assert t.model.state.header.value == "Accept-Encoding" and t.model.state.focus.current == "header"
    t.press("tab")
    assert t.model.state.focus.current == "lang"
    t.type("rb").press("esc")
    assert not t.model.state.lang.open and t.model.focus == "page"
    t.press("esc")
    assert t.model.focus == "nav"


def test_controls_breadcrumbs_take_keys_and_shift_tab_goes_back():
    t = open_page("Controls")
    t.press("shift+tab")
    assert t.model.state.sel == 3
    t.press("left", "left")
    assert t.model.state.crumb == 1 and "now: projects" in t.screen()
    t.press("right")
    assert t.model.state.crumb == 2
    t.press("tab").click(("crumbs", 0))
    assert t.model.state.crumb == 0 and t.model.state.sel == 3


def test_choices_key_value_cells_take_clicks():
    t = open_page("Choices")
    t.click(("pairs", 0, 2)).type("x")
    assert t.model.state.focus.current == "kv" and t.model.state.kv.current.value.value == "x"
    t.click(("pairs", 0, 0))
    assert not t.model.state.kv.current.enabled
    t.click(("size", 2))
    assert t.model.state.size == 2 and t.model.state.focus.current == "radio"
    t.press("up")
    assert t.model.state.size == 1


def test_pickers_open_by_click_and_key_and_close_on_esc():
    t = open_page("Pickers")
    t.click("color")
    assert t.dialog is not None
    t.press("esc")
    assert t.dialog is None and "Cancelled('color')" in t.screen()
    t.press("f")
    assert t.dialog is not None


# ---------------------------------------------------------------- Data


def test_lists_keys_on_the_list_do_not_reach_the_tree():
    t = open_page("Lists")
    before = t.model.state.expanded
    t.press("enter", " ")
    assert t.model.state.expanded == before
    t.press("left")
    assert t.model.focus == "nav"  # unhandled on the list: back to the menu, the tree did not take it


def test_lists_wheel_moves_the_list_under_the_pointer():
    t = open_page("Lists")
    wheel(t, ("fruits", 0), 1)
    assert t.model.state.fruit.index == 1 and t.model.state.on_list
    wheel(t, ("tree", 0), 1)
    assert t.model.state.tree == 1 and not t.model.state.on_list


def test_table_header_click_sorts_and_row_click_selects():
    t = open_page("Table")
    t.click(("table", "header", 1))
    assert t.model.state.sort == (1, False)
    t.click(("table", "header", 1))
    assert t.model.state.sort == (1, True)
    t.click(("table", 3))
    assert t.model.state.row.index == 3
    t.press("s")
    assert t.model.state.sort == (2, False)


def test_tabs_switch_by_key_and_click():
    t = open_page("Tabs")
    t.press("right")
    assert t.model.state.tab == 1
    t.click(("tabs", 2)).press("n")
    assert t.model.state.note == 1


def test_files_preview_scrolls_by_wheel_and_keys():
    t = open_page("Files")
    readme = next(i for i, r in enumerate(files.rows_of(t.model.state)) if r.node.label == "README.md")
    t.click(("files", readme))
    wheel(t, "preview", 1)
    assert t.model.state.scroll == 3
    t.press("pgdn")
    assert t.model.state.scroll == 13
    t.press("down")
    assert t.model.state.scroll == 0 and t.model.state.sel == readme + 1  # a new file starts at the top
    wheel(t, ("files", 0), -1)
    assert t.model.state.sel == readme


def test_json_click_selects_then_toggles():
    t = open_page("JSON")
    t.click(("json", 0))
    assert "$.users" not in t.model.state.open
    t.press("enter")
    assert "$.users" in t.model.state.open


def test_markdown_wheel_and_keys_scroll():
    t = open_page("Markdown")
    t.send(Scroll(60, 10, 1))
    assert t.model.state.scroll == 3
    t.press("up")
    assert t.model.state.scroll == 2


# ---------------------------------------------------------------- Visual


def test_charts_footer_shortcut_is_a_button():
    t = open_page("Charts")
    button = region(t, Press(" "))
    t.send(Click(button.x, button.y))
    assert t.model.state.target == 1


def test_graphics_sections_by_click_and_tab():
    t = open_page("Graphics")
    t.click(("section", 1))
    assert t.model.state.section == 1
    t.press("shift+tab")
    assert t.model.state.section == 0


def test_timers_buttons_and_keys():
    t = open_page("Timers")
    t.click("stopwatch")
    assert t.model.state.watch.running
    t.press(" ")
    assert not t.model.state.watch.running


def test_animations_restart_by_key():
    t = open_page("Animations")
    t.send(demo.app.Tick()).press("enter")
    assert t.model.state.frame == 0


def test_widgets_calendar_by_key_and_click():
    t = open_page("Widgets+")
    day = t.model.state.day.value
    t.press("right")
    assert (t.model.state.day.value - day).days == 1
    t.click(("cal", "next"))
    assert t.model.state.day.value.month != day.month or t.model.state.day.value.year != day.year


def test_dashboard_sections_open_one_by_one_from_the_keyboard():
    t = open_page("Dashboard")
    t.press("down", "enter")
    assert t.model.state.open == {"Summary", "Services"}
    t.press("a")
    assert t.model.state.open == frozenset()
    t.click(("section", "Load per day"))
    assert t.model.state.open == {"Load per day"} and t.model.state.sel == 2


def test_diagrams_sample_by_click_and_key():
    t = open_page("Diagrams")
    t.click(("sample", 1))
    assert t.model.state.sample == 1
    t.press("f2")
    assert t.model.state.sample == 0


# ---------------------------------------------------------------- App


def test_dialogs_open_by_click_and_key():
    t = open_page("Dialogs")
    t.click(("action", "c"))
    assert t.dialog is not None
    t.press("esc")
    assert t.dialog is None and "Cancelled" in t.model.state.reply
    t.press("p")
    assert t.dialog is not None


def test_dragdrop_cards_and_days_move_from_the_keyboard():
    t = open_page("Drag and drop")
    t.press("down", "enter")
    assert t.model.state.done[-1] == "water the plants" and "water the plants" not in t.model.state.todo
    t.press("tab", "up", "enter")
    assert t.model.state.todo[-1] == "set the table"
    t.click(("todo", 2))
    assert t.model.state.card == ("todo", 2)
    t.press("shift+right")
    assert t.model.state.tabs[1] == "monday" and t.model.state.tab == 1


def test_async_data_fail_button_and_key_arm_the_failure():
    t = open_page("Async data")
    t.click("fail")
    assert t.model.state.fail_next
    t.press("f")
    assert not t.model.state.fail_next


def test_workers_footer_shows_the_job_keys():
    t = open_page("Workers")
    assert {"d", "c"} <= set(footer_keys(t))


def test_themes_picker_opens_by_click_and_key():
    t = open_page("Themes")
    t.click("pick-theme")
    assert t.dialog is not None
    t.press("esc").press("enter")
    assert t.dialog is not None


def test_live_log_wheel_scrolls_back_and_stops_at_the_first_line():
    t = open_page("Live log")
    for _ in range(5):
        t.send(log.NewLine())
    t.send(Scroll(60, 10, -1))
    assert t.model.state.scroll == 3
    t.send(Scroll(60, 10, -1))
    assert t.model.state.scroll == 4  # 5 lines: at most 4 back
    t.press("down").send(Scroll(60, 10, 1))
    assert t.model.state.scroll == 0


def test_events_records_clicks_and_keys():
    t = open_page("Events")
    t.click("A").press("x")
    assert any("target='A'" in e for e in t.model.events) and "Key('x')" in t.screen()


def test_page_keys_never_reach_the_page_from_the_sidebar():
    t = open_page("Dashboard")
    t.press("esc").send(Key("a"))
    assert t.model.state.open == {"Summary"}


# ---------------------------------------------------------------- the states behind the pages


def test_suggest_click_on_a_row_picks_and_anywhere_else_closes():
    items = ("Accept", "Accept-Charset", "Accept-Encoding")
    typed = Suggest(id="h").handle(Key("A"), items)
    assert typed.handles(Click(0, 0, target=None), items)
    assert not typed.handle(Click(0, 0, target="elsewhere"), items).open
    assert typed.handle(Click(0, 0, target=("h", 1)), items).value == "Accept-Charset"
    assert not Suggest(id="h").handles(Click(0, 0, target="elsewhere"), items)  # nothing open: not its click


def test_select_state_tab_closes_the_open_dropdown():
    opened = SelectState(options=("a", "b"), id="s").handle(Key("enter"))
    assert opened.handles(Key("tab")) and not opened.handle(Key("tab")).open
    assert not SelectState(options=("a", "b")).handles(Key("tab"))  # closed: tab belongs to the app


def test_key_value_state_click_moves_to_the_cell_and_toggles_the_check():
    kv = KeyValueState(id="kv")
    assert kv.handle(Click(0, 0, target=("kv", 0, 2))).col == 2
    assert not kv.handle(Click(0, 0, target=("kv", 0, 0))).current.enabled
    assert not kv.handles(Click(0, 0, target=("kv", 5, 0))) and not KeyValueState().handles(Click(0, 0))
