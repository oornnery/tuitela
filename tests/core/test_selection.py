"""Mouse text selection inside selectable areas: App(select=True)."""

from __future__ import annotations

from tuitela import App, Button, Key, Panel, Rect, Text, Viewport, col, row
from tuitela.core.app import Resize
from tuitela.core.keys import Click, MouseMove, Release, Scroll
from tuitela.core.selection import area_text
from tuitela.demo.pages.app.selection import PAGE
from tuitela.layout.stack import Col
from tuitela.render.node import render
from tuitela.testing import Tester

SIZE = (40, 10)


def make(view, *, select: bool = True, size=SIZE, log=None) -> Tester:
    def update(m, msg):
        if log is not None and not isinstance(msg, Resize):  # the size at start: not part of these tests
            log.append(msg)
        return m

    return Tester(App(0, update, lambda _: view(), select=select), size)


def two_panels():
    return row(
        Panel(Text("alpha beta\ngamma"), title="a", selectable=True, grow=1),
        Panel(Text("delta\nepsilon"), title="b", selectable=True, grow=1),
    )


def drag(t: Tester, start: tuple[int, int], end: tuple[int, int]) -> Tester:
    return t.send(Click(*start)).send(MouseMove(*end, "left")).send(Release(*end))


def test_drag_copies_text_inside_the_panel_where_it_started():
    t = make(two_panels)
    # panel a: border at x=0, padding 1, text starts at (2, 1); drag far into panel b
    drag(t, (2, 1), (35, 2))
    assert t.app.selected_text == "alpha beta\ngamma"
    assert t.app.copied == "alpha beta\ngamma"
    assert t.toasts == ["16 characters in 2 lines"]


def test_partial_selection_follows_text_flow():
    t = make(two_panels)
    drag(t, (8, 1), (4, 2))
    assert t.app.selected_text == "beta\ngam"  # both end cells are included
    drag(t, (4, 2), (8, 1))  # backwards gives the same text
    assert t.app.selected_text == "beta\ngam"


def test_plain_click_reaches_update_and_selects_nothing():
    log: list = []
    t = make(two_panels, log=log)
    t.send(Click(3, 1)).send(Release(3, 1))
    assert [type(m) for m in log] == [Click, Release]
    assert t.app.selected_text is None and t.app.copied is None


def test_drag_moves_and_release_are_consumed():
    log: list = []
    t = make(two_panels, log=log)
    drag(t, (2, 1), (5, 1))
    assert [type(m) for m in log] == [Click]
    assert t.app.selected_text == "alph"


def test_highlight_is_drawn_and_esc_clears_it():
    log: list = []
    t = make(two_panels, log=log)
    plain = list(t.app._last.styles)
    drag(t, (2, 1), (5, 1))
    styles = t.app._last.styles
    assert styles[1 * SIZE[0] + 2] != plain[1 * SIZE[0] + 2]
    assert styles[1 * SIZE[0] + 6] == plain[1 * SIZE[0] + 6]
    t.press("escape")
    first_row = slice(SIZE[0], 2 * SIZE[0])  # the toast below may still show
    assert t.app._last.styles[first_row] == plain[first_row]
    assert not any(isinstance(m, Key) for m in log)  # esc only cleared the selection
    t.press("x")
    assert any(isinstance(m, Key) for m in log)


def test_select_off_leaves_drags_to_update():
    log: list = []
    t = make(two_panels, select=False, log=log)
    drag(t, (2, 1), (5, 1))
    assert [type(m) for m in log] == [Click, MouseMove, Release]
    assert t.app.selected_text is None


def test_outside_an_area_nothing_is_selected():
    log: list = []
    t = make(lambda: col(Text("plain text"), Panel(Text("inside"), selectable=True)), log=log)
    drag(t, (0, 0), (5, 0))
    assert t.app.selected_text is None and len(log) == 3


def test_click_target_inside_area_keeps_its_drag():
    log: list = []
    t = make(lambda: Panel(Text("text"), Button("Go", id="go"), selectable=True), log=log)
    go = next(r for target, r in t.app._last.regions if target == "go")
    t.click("go")
    t.send(MouseMove(go.x + 3, go.y, "left")).send(Release(go.x + 3, go.y))
    assert log[0].target == "go" and [type(m) for m in log] == [Click, MouseMove, Release]
    assert t.app.selected_text is None


def test_panel_with_id_is_still_selectable():
    t = make(lambda: Panel(Text("hello"), id="box", selectable=True))
    drag(t, (2, 1), (6, 1))
    assert t.app.selected_text == "hello"


def test_innermost_area_wins():
    inner = Panel(Text("inner"), selectable=True)
    t = make(lambda: Panel(Text("outer"), inner, selectable=True))
    # outer content at (2, 1): "outer" on row 1, inner panel rows 2-4, its text at (4, 3)
    drag(t, (4, 3), (30, 9))
    assert t.app.selected_text == "inner"


def test_wide_characters_are_copied_once():
    t = make(lambda: Panel(Text("日本語 ok"), selectable=True))
    drag(t, (3, 1), (5, 1))  # (3, 1) is the second half of 日
    assert t.app.selected_text == "日本"


def test_viewport_area_survives_scrolling():
    lines = Col(*(Text(f"line {i}") for i in range(20)))
    t = make(lambda: Panel(Viewport(lines, 5, id="v", selectable=True), title="log"))
    area = t.app._last.areas[-1][0]
    assert area == Rect(2, 1, 35, 8)  # the scrollbar column is left out
    drag(t, (2, 1), (8, 2))
    assert t.app.selected_text == "line 5\nline 6"


def test_scroll_clears_the_selection():
    t = make(two_panels)
    drag(t, (2, 1), (5, 1))
    t.send(Scroll(2, 1, 1))
    assert t.app._selection.range is None


def test_area_text_of_a_block():
    buf = render(Panel(Text("one  \ntwo"), selectable=True), 20, 6)
    assert area_text(buf, buf.areas[0][0]) == "one\ntwo"


def test_blit_keeps_target_indices_of_areas():
    lines = Col(Text("x"), Button("Go", id="go"), *(Text(f"l{i}") for i in range(20)), selectable=True)
    t = make(lambda: col(Text("top", id="top"), Viewport(lines, 0, id="v")))
    _, first = t.app._last.areas[0]
    assert [target for target, _ in t.app._last.regions[first:]] == ["go"]  # "top" and "v" came before


def test_demo_page_selects_inside_a_panel():
    t = make(lambda: PAGE.view(PAGE.state), size=(100, 30))
    notes = t.app._last.areas[0][0]
    drag(t, (notes.x, notes.y), (notes.x + 3, notes.y))
    assert t.app.selected_text == "Drag"


def test_pilot_frame_skip_counts_the_selection():
    app = App(0, lambda m, msg: m, lambda _: two_panels(), select=True)
    seen: list[str] = []

    async def script(pilot):
        await pilot.send(Click(2, 1), MouseMove(5, 1, "left"))
        seen.append(str(pilot.app._last.styles[1 * 100 + 2]))
        await pilot.send(Release(5, 1))
        await pilot.press("escape")
        seen.append(str(pilot.app._last.styles[1 * 100 + 2]))

    app.run(autopilot=script, headless=True)
    assert app.selected_text == "alph"
    assert seen[0] != seen[1]  # drawn highlighted, then cleared
