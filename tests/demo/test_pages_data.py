"""The Data pages of the gallery, each run on its own: keyboard and mouse reach every widget."""

import struct
from dataclasses import replace

from tuitela import Scroll, TreeState, file_roots
from tuitela.demo.page import Searched
from tuitela.demo.pages.data import (
    code,
    collapsible,
    extras,
    files,
    finder,
    jsonview,
    lists,
    logs,
    markdown,
    table,
    tabs,
)
from tuitela.graphics.image import Bitmap
from tuitela.graphics.pixels import encode_png
from tuitela.widgets.data.log import Logged

# 2x2: a red row over a blue one (tests/graphics/test_gif.py builds GIFs like it)
TINY_GIF = (b"GIF89a\x02\x00\x02\x00\x81\x00\x00\xff\x00\x00\x00\xff\x00\x00\x00\xff\xff\xff\xff"
            b",\x00\x00\x00\x00\x02\x00\x02\x00\x00\x02\x03\x04$\x05\x00;")


def test_lists_pick_from_the_list_and_the_tree(open_page):
    t = open_page(lists.PAGE)
    t.press("down", "enter")
    assert t.model.chosen == "Banana"
    t.press("tab", "end", "enter")
    assert t.model.chosen == "README.md"


def test_lists_ctrl_g_cycles_the_tree_guides(open_page):
    t = open_page(lists.PAGE)
    assert 'guides="normal"' in t.screen()
    t.press("ctrl+g")
    assert t.model.guides == "bold" and 'guides="bold"' in t.screen()


def test_lists_wheel_moves_the_mark_with_no_code(open_page):
    t = open_page(lists.PAGE)
    t.send(Scroll(3, 3, 1)).press("enter")
    assert t.model.chosen == "Banana"


def test_table_sorts_selects_edits_and_searches(open_page):
    t = open_page(table.PAGE)
    t.press("down", " ")
    assert t.model.note == "on_pick: Go (2009)"  # sorted by language: Elixir, Go...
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


def test_tabs_o_cycles_the_look_and_v_makes_them_vertical(open_page):
    t = open_page(tabs.PAGE)
    assert "┌─────────┐" in t.screen()  # look="box": the active tab is a box
    t.press("o")
    assert t.model.look == "pill" and "▐ Summary ▌" in t.screen() and 'look="pill"' in t.screen()
    t.press("v")
    lines = t.screen().splitlines()
    assert t.model.vertical and "Numbers" in lines[2] and "Notes" in lines[3]  # one tab per line
    t.press("v", "o")
    assert not t.model.vertical and t.model.look == "line" and "▂▂▂" in t.screen()


def test_files_tree_loads_a_folder_when_it_opens(open_page):
    t = open_page(files.PAGE)
    assert not t.model.tree.loaded
    t.press("right")
    assert t.model.tree.loaded and t.model.tree.current.data.is_dir()
    t.press("down")
    assert t.model.tree.current.data.parent == files.ROOT / t.model.tree.roots[0].data.name


def test_files_previews_images_svg_pictures_and_other_binaries(open_page, monkeypatch, tmp_path):
    red, blue = (255, 0, 0), (0, 0, 255)
    (tmp_path / "a.gif").write_bytes(TINY_GIF)
    (tmp_path / "b.png").write_bytes(encode_png(Bitmap.from_rows([[red, red], [blue, blue]])))
    (tmp_path / "c.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><circle cx="4" '
                                    'cy="4" r="4"/></svg>\n')
    (tmp_path / "d.bin").write_bytes(b"\0\1\2")
    huge = TINY_GIF[:6] + struct.pack("<HH", 4000, 4000) + TINY_GIF[10:]  # the header alone says it is too big
    (tmp_path / "e.gif").write_bytes(huge)
    monkeypatch.setattr(files, "ROOT", tmp_path)
    t = open_page(replace(files.PAGE, state=files.State(TreeState(file_roots(tmp_path)))))
    previews = [t.screen()] + [t.press("down").screen() for _ in range(4)]
    assert "▀▀" in previews[0] and "▀▀" in previews[1]  # half blocks: the test terminal draws no pixels
    assert "s: picture or source" in previews[2] and "<circle" not in previews[2]  # drawn, not its text
    assert "<circle" in t.press("up", "up", "s").screen()  # s: its source
    t.press("s", "down", "down")
    assert "binary file (3 bytes)" in previews[3]
    assert "image too large to preview here (16000000 pixels)" in previews[4]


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


def test_markdown_table_of_contents_goes_to_a_heading(open_page):
    t = open_page(markdown.PAGE)
    t.press("t")
    assert "│    Lists     │" in t.screen()
    t.press("down", "down", "enter")  # "Code"
    assert "│ Code " in t.screen().splitlines()[1]


def test_markdown_m_cycles_the_bullets_marker(open_page):
    t = open_page(markdown.PAGE)
    assert "• install" in t.screen()
    t.press("m")
    assert t.model.marker == "1." and "1. install" in t.screen() and 'marker="1."' in t.screen()
    t.press("m", "m")
    assert t.model.marker == "i." and "ii. configure" in t.screen()


def test_log_page_starts_listening_and_shows_logging_records(open_page):
    t = open_page(logs.PAGE)
    t.press("l")
    assert t.model.listening
    t.send(Logged("upload failed", "error", "tuitela.demo.logs"))
    assert "tuitela.demo.logs: upload failed" in t.screen()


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


def test_data_extras_list_and_table_take_their_own_mark_and_looks(open_page):
    t = open_page(extras.PAGE)
    screen = t.screen()
    assert "▸ [ ] apple" in screen and "[✓] banana" in screen  # marker="▸" on a multi List
    assert "apple     fruit" in screen  # gap=4 after the widest name
    t.press(" ")
    assert t.model.last == "List on_change: apple, banana"


def test_data_extras_e_empties_the_table_and_the_tree_and_fills_them_again(open_page):
    t = open_page(extras.PAGE)
    assert "no rows yet" not in t.screen() and "no files" not in t.screen()
    t.press("e")
    assert "no rows yet" in t.screen() and "no files" in t.screen() and "carrot" not in t.screen()  # empty=
    t.press("e")
    assert "carrot" in t.screen() and "README.md" in t.screen()


def test_data_extras_tree_tells_what_opened_and_where_the_mark_went(open_page):
    t = open_page(extras.PAGE)
    t.click("tree")  # a click on the marked row opens it
    assert t.model.last == "Tree on_toggle: src" and "app.py" in t.screen()
    t.press("down")
    assert t.model.last == "Tree on_move: app.py"


def test_data_extras_drawn_only_widgets_and_the_finder_with_its_preview_below(open_page):
    t = open_page(extras.PAGE)
    lines = t.screen().splitlines()
    assert any("One  ×" in line and "Three  ×" in line for line in lines)  # Tabs(closable=True)
    assert any("New" in line and "Save" in line and "Close" in line for line in lines)  # Menu(horizontal=True)
    assert "command…" in t.screen()
    query = next(i for i, line in enumerate(lines) if "command…" in line)
    preview = next(i for i, line in enumerate(lines) if "runs: build" in line)
    assert preview > query + 1  # side=False: under the list, not beside it
    t.click("cmds").type("li").press("enter")
    assert t.model.last == "Finder on_pick: lint"


def test_code_page_numbers_from_a_start_marks_a_line_and_has_a_copy_button(open_page):
    t = open_page(code.PAGE)
    screen = t.screen()
    assert "40 " in screen and "41▌" in screen and "⧉" in screen
    assert '"name"' in screen and "[project]" in screen  # the json and toml blocks


def test_code_page_diff_shows_as_much_context_as_asked(open_page):
    t = open_page(code.PAGE)
    assert t.model.context == 3 and t.screen().count("@@") == 2 and " three" in t.screen()  # one hunk
    t.press("c")
    assert t.model.context == 0 and t.screen().count("@@") == 4  # no context: the two changes are two hunks
    assert " three" not in t.screen()


def test_code_page_marks_the_gutter_and_puts_the_diff_side_by_side(open_page):
    t = open_page(code.PAGE)
    assert "43+" in t.screen() and "44▲" in t.screen()
    t.press("s")
    assert t.model.split
    face = next(line for line in t.screen().splitlines() if "2 - two" in line)
    assert "2 + 2" in face  # the changed line faces its new version
    t.press("s")
    assert "2 - two" not in t.screen() and "-two" in t.screen()


def test_finder_page_switches_to_the_boxed_look_and_back(open_page):
    t = open_page(finder.PAGE)
    assert not t.model.boxed and not t.screen().splitlines()[0].startswith("┌")
    t.press("f2")
    first = t.screen().splitlines()
    assert t.model.boxed and first[0].startswith("┌") and first[2].strip("│ ").startswith("───")
    t.type("app").press("enter")
    assert t.model.opened  # typing and enter work the same in the box


def test_data_extras_tabs_and_menu_bar_answer_clicks(open_page):
    t = open_page(extras.PAGE)
    t.click(("tabs", 2))
    assert t.model.tab == 2 and t.model.last == "Tabs on_change: Three"
    t.click(("tabs", "close", 0))
    assert t.model.tabs == ("Two", "Three") and t.model.last == "Tabs on_close: One"
    t.click(("bar", 0))
    assert t.model.last.startswith("Menu on_pick: ")
