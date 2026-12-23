"""The gallery shell: the menu is a widget, pages are drawn in a Scope, page timers and keys."""

from __future__ import annotations

import pytest

from tuitela import App, AppKeys, Click, Key, MouseMove, Release, demo, look
from tuitela.testing import Tester

SIZE = (120, 36)


def section_of(name: str) -> int:
    return next(i for i, p in enumerate(demo.PAGES) if p.name == name)


def gallery(name: str = "Text") -> Tester:
    app = App(demo.Demo().go(section_of(name)), demo.update, demo.view, keys=AppKeys(quit=()),
              confirm_quit=demo.app.quit_question)
    return Tester(app, SIZE)


def open_page(name: str) -> Tester:
    return gallery(name).press(demo.app.FOCUS_KEY)


def marked(t: Tester, name: str) -> bool:
    """The page is the marked one in the open menu (the path over the page also has its name)."""
    return any(f"› {name}"[:12] in line[:30] for line in t.screen().splitlines())


def click_text(t: Tester, text: str) -> Tester:
    for y, line in enumerate(t.screen().splitlines()):
        x = line.find(text)
        if x >= 0:
            return t.send(Click(x + 1, y))
    raise AssertionError(f"not on screen: {text!r}")


def test_the_menu_starts_with_the_focus_and_moves_through_the_pages():
    t = gallery()
    assert t.focus == (demo.app.MENU,)
    t.press("down", "down")
    assert t.model.page.name == "Layout extras" and t.focus == (demo.app.MENU,)
    t.click(("nav", section_of("Panes")))
    assert t.model.page.name == "Panes"


def test_enter_focuses_the_first_widget_of_the_page_and_esc_comes_back():
    t = gallery("Drag and drop").press("enter")
    assert t.focus == ("states", section_of("Drag and drop"), "todo")
    t.press("esc")
    assert t.focus == (demo.app.MENU,)
    t.press("f6")
    assert t.focus[:2] == ("states", section_of("Drag and drop"))
    t.press("f6")
    assert t.focus == (demo.app.MENU,)


def test_a_page_without_widgets_takes_the_keys_itself():
    t = open_page("Events")
    assert t.focus is None
    t.press("x")
    assert "Key('x')" in t.screen()
    t.press("x").press("left")
    assert t.focus == (demo.app.MENU,)


def test_keys_from_the_menu_never_reach_the_page():
    t = gallery("Workers").press("d")
    assert dict(t.model.state.status)["download"] == "idle"
    t.press("?")
    assert t.dialog is not None


def test_widget_callbacks_work_on_the_page_state():
    t = open_page("Tools")
    click_text(t, "rounded")
    assert t.model.state.border == "rounded" and "default border: rounded" in t.toasts
    click_text(t, "square")


def test_page_timers_run_on_the_page_state_only_while_it_is_open():
    t = open_page("Live log")
    t.tick().tick()
    assert len(t.model.state.log) == 2
    t.press(" ").tick()
    assert len(t.model.state.log) == 2  # paused: the timer is off
    t.app.model = t.model.go(section_of("Text"))
    assert all("new_line" not in repr(getattr(e, "msg", e)) for e in demo.update.timers(t.model))


def test_footer_shows_the_page_keys_and_the_gallery_keys():
    t = open_page("Workers")
    assert "d download" in t.screen() and "ctrl+p commands" in t.screen() and "f6 menu" in t.screen()


def test_palette_goes_to_a_page_and_q_asks_before_quitting():
    t = gallery()
    t.press("ctrl+p").type("screens").press("enter")
    assert t.model.page.name == "Screens"
    t.press("esc", "q")
    assert t.dialog is not None
    t.press("y")
    assert not t.running


def test_the_look_dialog_changes_every_page_at_once():
    t = open_page("Data extras")  # its Table leaves `grid=` out: it follows the look
    before = t.screen()
    t.press(demo.app.LOOK_KEY)
    assert t.dialog is not None and "Look" in t.screen()
    t.press(*["down"] * demo.app.LOOK_ROWS.index("grid"), "right")  # the grid row: "header" to the next one
    assert look.grid != "header"
    t.press("esc")
    assert t.dialog is None and t.screen() != before


def test_the_look_dialog_is_in_the_palette():
    t = gallery()
    t.press("ctrl+p").type("look").press("enter")
    assert t.dialog is not None and "Look" in t.screen()
    t.press(*["down"] * demo.app.LOOK_ROWS.index("solid"), "enter")
    assert look.solid


def test_the_wheel_scrolls_the_menu_and_a_key_makes_it_follow_again():
    t = gallery()
    before = t.screen()
    t.scroll(3, ("nav", 0))
    assert t.screen() != before and t.model.page.name == "Text"
    t.press("down")
    assert marked(t, "Layout")


def test_dragging_the_divider_resizes_the_menu():
    t = gallery()
    divider = next(r for target, r in t.app._last.regions if isinstance(target, tuple) and target[1:] == ("divider",))
    t.send(Click(divider.x, divider.y + 3)).send(MouseMove(divider.x + 15, divider.y + 3, "left"))
    t.send(Release(divider.x + 15, divider.y + 3))
    moved = next(r for target, r in t.app._last.regions if isinstance(target, tuple) and target[1:] == ("divider",))
    assert moved.x > divider.x


def divider_x(t: Tester) -> int:
    return next(r.x for target, r in t.app._last.regions if isinstance(target, tuple) and target[1:] == ("divider",))


def test_the_menu_never_takes_more_than_its_share_of_the_width():
    t = gallery()
    x = divider_x(t)
    t.send(Click(x, 5)).send(MouseMove(SIZE[0] - 4, 5, "left")).send(Release(SIZE[0] - 4, 5))
    assert divider_x(t) <= SIZE[0] * demo.app.SIDEBAR_LIMITS[1]  # dragged across the page, stopped at the limit
    assert "Text ·" in t.screen()  # the page still has room for its title
    x = divider_x(t)
    t.send(Click(x, 5)).send(MouseMove(0, 5, "left")).send(Release(0, 5))
    assert divider_x(t) >= SIZE[0] * demo.app.SIDEBAR_LIMITS[0] - 4 and marked(t, "Text")


def test_searchable_page_search_closes_on_enter_and_clears_on_esc():
    t = open_page("Table")
    t.press("/")
    assert t.model.searching and t.focus == ("query",)
    t.type("rust").press("enter")
    assert not t.model.searching and t.model.query.value == "rust"
    t.press("/").send(Key("esc"))
    assert t.model.query.value == ""


def lit(t: Tester, key: str, desc: str) -> bool:
    """True when the footer draws the key brighter than its description."""
    y, line = next((y, line) for y, line in enumerate(t.screen().split("\n")) if f"{key} {desc}" in line)
    x = y * SIZE[0] + line.index(f"{key} {desc}")
    return t.app._last.styles[x] != t.app._last.styles[x + len(key) + 1]


def test_the_footer_lights_the_keys_that_work_from_the_menu():
    t = gallery("Layout").press("up")
    assert t.focus == (demo.app.MENU,)
    assert lit(t, "ctrl+p", "commands") and lit(t, "q", "quit") and lit(t, "ctrl+t", "theme")
    assert not lit(t, "w", "wrap")  # a key of the page: it works once the page is open
    assert "Commands" in t.press("ctrl+p").screen()


def test_the_search_field_of_the_header_opens_the_palette_with_the_pages_in_their_groups():
    t = gallery().click("search")
    assert t.dialog is not None and "Commands" in t.screen() and " Basics " in t.screen()
    t.type("screens").press("enter")
    assert t.model.page.name == "Screens" and t.dialog is None


def test_back_and_forward_walk_the_pages_opened_and_moving_in_the_menu_leaves_no_trail():
    t = gallery("Text").press("down", "down")
    t.press("ctrl+p").type("screens").press("enter")
    t.click("←")
    assert t.model.page.name == "Layout extras" and not t.model.behind  # not Layout, which was only passed by
    t.click("←")
    assert t.model.page.name == "Layout extras"
    t.press("alt+right")
    assert t.model.page.name == "Screens" and not t.model.ahead
    t.click(("nav", section_of("Settings"))).press("alt+left")
    assert t.model.page.name == "Screens"


def test_ctrl_b_folds_the_menu_and_gives_the_focus_to_the_page_and_f6_brings_it_back():
    t = gallery("Drag and drop").press("ctrl+b")
    assert not marked(t, "Drag and drop") and t.focus[:2] == ("states", section_of("Drag and drop"))
    t.press("f6")
    assert marked(t, "Drag and drop") and t.focus == (demo.app.MENU,)
    t.click("◧")
    assert not t.model.sidebar


def test_the_actions_pinned_under_the_menu_run_on_one_click_and_leave_a_short_terminal():
    t = gallery().click(("pinned", "Look"))
    assert t.dialog is not None and "Look" in t.screen()
    t.press("esc").resize(SIZE[0], demo.app.PINNED_ROWS - 1)
    assert "Theme " not in t.screen() and marked(t, "Text")


def test_the_folded_menu_keeps_an_icon_for_each_group_and_action():
    t = gallery("Text").press("ctrl+b")
    screen = t.screen()
    assert all(row in screen for rows in demo.app.BIG_ICONS.values() for row in rows)
    assert "BASICS" not in screen and "Text ·" in screen  # the page has the room
    t.click(("group", "Data"))
    first = next(p for p in demo.PAGES if p.group == "Data")
    assert t.model.page is first and not t.model.sidebar
    t.click(("group", "Data"))
    assert t.model.page is first
    t.click(("pinned", "Look"))
    assert t.dialog is not None and "Look" in t.screen()


@pytest.mark.parametrize("rows", [demo.app.BIG_ROWS, demo.app.PINNED_ROWS, demo.app.BIG_ACTION_ROWS])
def test_the_large_icons_fit_from_the_rows_they_start_at(rows):
    t = gallery("Text").press("ctrl+b").resize(SIZE[0], rows)
    menu = [line[:12] for line in t.screen().splitlines()]
    assert all(any(row in line for line in menu) for name in demo.app.GROUPS for row in demo.app.BIG_ICONS[name])
    if rows >= demo.app.PINNED_ROWS:
        last = demo.app.BIG_ICONS["Help"][1] if rows >= demo.app.BIG_ACTION_ROWS else demo.app.PINNED["Help"]
        assert last in menu[-4]  # over the border, the blank row and the footer


def test_the_look_dialog_sets_the_size_of_the_icons():
    t = gallery("Text").press("ctrl+b", demo.app.LOOK_KEY)
    t.press(*["down"] * len(demo.app.LOOK_ROWS), "right", "esc")
    assert t.model.icons == "small"
    screen = t.screen()
    assert all(icon in screen for icon in (*demo.app.GROUP_ICONS.values(), *demo.app.PINNED.values()))


def test_the_mark_goes_to_the_first_page_from_the_open_and_the_folded_menu():
    assert gallery("Screens").click("home").model.section == 0
    t = gallery("Screens").press("ctrl+b").click("home")
    assert t.model.section == 0 and not t.model.sidebar


def test_the_menu_bar_opens_its_menus_and_runs_an_item():
    t = click_text(gallery(), "File")
    assert "Save an SVG" in t.screen()
    click_text(t, "Quit")
    assert t.dialog is not None
    t.press("esc", "esc")  # the question, then the bar
    assert t.focus == (demo.app.MENU,)
    click_text(click_text(t, "View"), "Theme  ")
    assert t.dialog is not None
    t.press("esc")
    assert t.focus == (demo.app.MENU,)
    click_text(click_text(t, "View"), "Fold the menu")
    assert not t.model.sidebar
    t = gallery("Screens").click("home")
    click_text(click_text(t, "Go"), "Back")
    assert t.model.page.name == "Screens"
    click_text(click_text(t, "Go"), "Home")
    assert t.model.section == 0


def test_the_path_over_the_page_goes_to_its_group_and_to_the_first_page():
    t = gallery("Screens")
    assert "tuitela › App › Screens" in t.screen()
    t.click(text="App ›")
    assert t.model.page is next(p for p in demo.PAGES if p.group == "App")
    t.click(text="tuitela ›")
    assert t.model.section == 0


def test_every_group_has_an_icon():
    assert tuple(demo.app.GROUP_ICONS) == demo.app.GROUPS
    assert set(demo.app.BIG_ICONS) == {*demo.app.GROUPS, *demo.app.PINNED}


@pytest.mark.parametrize("rows", [20, 24, 28, 30, 32, 36])
def test_the_marked_page_is_always_on_screen(rows):
    t = gallery().resize(SIZE[0], rows)
    for page in demo.PAGES:
        assert marked(t, page.name), page.name
        t.press("down")


def test_the_pager_under_the_page_opens_the_previous_and_the_next_page():
    t = gallery("Layout").resize(SIZE[0], demo.app.PAGER_ROWS)
    last = [line for line in t.screen().splitlines() if "← Text" in line]
    assert len(last) == 1 and "Layout extras →" in last[0]
    t.click("next")
    assert t.model.page.name == "Layout extras"
    t.click("previous").press("alt+up")
    assert t.model.page.name == "Text"
    t.press("alt+up")
    assert t.model.section == 0  # nothing before the first page
    t.press("alt+left")
    assert t.model.page.name == "Layout"  # each page opened is in the trail


def test_alt_up_and_alt_down_work_from_inside_a_page_and_stop_at_the_ends():
    at = section_of("Workers")
    assert open_page("Workers").press("alt+up").model.section == at - 1
    assert open_page("Workers").press("alt+down").model.section == at + 1
    last = len(demo.PAGES) - 1
    assert gallery(demo.PAGES[last].name).press("alt+down").model.section == last
    t = gallery("Workers")
    assert click_text(click_text(t, "Go"), "Next page").model.section == at + 1


def test_the_pager_leaves_a_short_terminal_to_the_page():
    t = gallery("Layout").resize(SIZE[0], demo.app.PAGER_ROWS - 1)
    assert "← Text" not in t.screen()
    assert "← Text" in t.resize(SIZE[0], demo.app.PAGER_ROWS).screen()


def test_an_item_of_the_menu_bar_that_opens_a_page_gives_it_the_focus_when_the_menu_is_folded():
    at = section_of("Drag and drop")
    t = gallery(demo.PAGES[at - 1].name).press("ctrl+b")
    click_text(click_text(t, "Go"), "Next page")
    assert t.model.section == at and t.focus is not None and t.focus[:2] == ("states", at)
