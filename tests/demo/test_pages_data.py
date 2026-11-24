"""The Data pages of the gallery, each run on its own: keyboard and mouse reach every widget."""

from tuitela import Scroll
from tuitela.demo.page import Searched
from tuitela.demo.pages.data import collapsible, files, finder, jsonview, lists, logs, markdown, table, tabs


def test_lists_pick_from_the_list_and_the_tree(open_page):
    t = open_page(lists.PAGE)
    t.press("down", "enter")
    assert t.model.chosen == "Banana"
    t.press("tab", "end", "enter")
    assert t.model.chosen == "README.md"


def test_lists_wheel_moves_the_mark_with_no_code(open_page):
    t = open_page(lists.PAGE)
    t.send(Scroll(3, 3, 1)).press("enter")
    assert t.model.chosen == "Banana"


def test_table_sorts_selects_edits_and_searches(open_page):
    t = open_page(table.PAGE)
    t.press("down", " ")
    assert t.model.note == "on_select: Go (2009)"  # sorted by language: Elixir, Go...
    t.press("right", "enter", "ctrl+a").type("1999").press("enter")
    assert ("Go", "1999", "imperative", "static") in t.model.langs and "on_edit" in t.model.note
    t.press("s")
    assert t.model.table.sort == (1, False)
    t.send(Searched("rust"))
    assert len(t.model.table) == 1 and "1 of 10 languages" in t.screen()
    t.press("right", "enter", "ctrl+a").type("system").press("enter")
    assert t.model.langs[1] == ("Rust", "2015", "system", "static")  # the edit reaches the hidden list
    t.send(Searched(""))
    assert len(t.model.table) == len(table.LANGS)


def test_table_header_click_sorts(open_page):
    t = open_page(table.PAGE)
    header = next(r for target, r in t.app._last.regions if isinstance(target, tuple) and "header" in target)
    t.click(next(target for target, r in t.app._last.regions if r == header))
    assert "on_sort" in t.model.note


def test_tabs_and_paginator(open_page):
    t = open_page(tabs.PAGE)
    t.press("right", "right")
    assert t.model.tab == 2 and "Notes" in t.screen()
    t.press("n", "tab", "right")
    assert t.model.note == 2


def test_files_tree_loads_a_folder_when_it_opens(open_page):
    t = open_page(files.PAGE)
    assert not t.model.tree.loaded
    t.press("right")
    assert t.model.tree.loaded and t.model.tree.current.data.is_dir()
    t.press("down")
    assert t.model.tree.current.data.parent == files.ROOT / t.model.tree.roots[0].data.name


def test_finder_types_picks_and_esc_clears(open_page):
    t = open_page(finder.PAGE, (100, 24))
    t.type("wfind").press("enter")
    assert t.model.opened.startswith("tuitela/widgets/finder") and t.toasts[-1] == t.model.opened
    t.press("esc")
    assert t.model.files.query.value == ""


def test_json_marks_a_path_and_copies(open_page):
    t = open_page(jsonview.PAGE)
    t.press("down", "down")
    assert "path: $.users[0].id" in t.screen()
    t.press("c")
    assert '"Ada Lovelace"' in t.app.copied


def test_markdown_viewport_takes_the_focus_and_scrolls(open_page):
    t = open_page(markdown.PAGE)
    top = t.screen()
    t.press("pgdn")
    assert t.screen() != top
    t.press("home")
    assert t.screen() == top


def test_log_writes_filters_by_level_and_follows(open_page):
    t = open_page(logs.PAGE)
    for _ in range(len(logs.EVENTS)):
        t.tick()
    assert len(t.model.log) == len(logs.EVENTS) and "login attempt failed" in t.screen()
    t.press(" ")  # the writing switch
    assert not t.model.running and not t.app.update.timers(t.model)
    t.press("tab", "tab", "tab", "tab", "tab", "tab", " ")  # the error check box
    assert "error" not in t.model.levels and "login attempt failed" not in t.screen()
    t.press("x")
    assert len(t.model.log) == 0


def test_collapsible_kept_in_the_app_in_the_model_and_as_a_bool(open_page):
    t = open_page(collapsible.PAGE)
    assert "Collapsible(title, body)" not in t.screen()  # kept by the App: starts closed
    t.press("enter")
    assert "Collapsible(title, body)" in t.screen()
    t.press("tab", "enter")
    assert not t.model.details.open
    t.press("tab", "enter")
    assert t.model.advanced and t.model.toggles == 1 and "retries: 3" in t.screen()
