"""Wrap, Padding, Align, Overlay(slide=...), submenus that open to the left and the Layout extras demo page."""

from __future__ import annotations

import pytest

from tuitela import App, Click, Model, Text, Update, layers
from tuitela.demo.page import Ctx, Tick
from tuitela.demo.pages.basics.layout_extra import PAGE, SLIDE_FRAMES
from tuitela.layout.box import Box, Padding
from tuitela.layout.menu import Menu, MenuState
from tuitela.layout.overlay import Overlay
from tuitela.layout.stack import Align, Center, Wrap, wrap
from tuitela.render.node import render, render_to_string
from tuitela.testing import Tester

CHIP = "[ab]"


def chips(n: int, **kw) -> Wrap:
    return Wrap(*(Text(CHIP) for _ in range(n)), **kw)


def lines(node, w: int, h: int) -> list[str]:
    return render_to_string(node, w, h).split("\n")


# ---------------------------------------------------------------- Wrap


def test_wrap_breaks_lines_when_children_do_not_fit():
    out = lines(chips(5, gap=1), 14, 4)
    assert out[0].rstrip() == "[ab] [ab] [ab]"
    assert out[1].rstrip() == "[ab] [ab]"


def test_wrap_measure_matches_render_with_line_gap():
    node = chips(5, gap=1, line_gap=1)
    assert node.measure(14) == (14, 3)
    out = lines(node, 14, 4)
    assert out[1].strip() == "" and out[2].rstrip() == "[ab] [ab]"


def test_wrap_child_wider_than_the_line_gets_the_whole_line():
    node = Wrap(Text("x"), Text("a very long label", wrap=False), Text("y"), gap=1)
    assert node.measure(10) == (10, 3)
    out = lines(node, 10, 3)
    assert out == ["x", "a very lo…", "y"]


def test_wrap_lowercase_alias_and_empty():
    assert wrap is Wrap
    assert Wrap().measure(10) == (0, 0)


# ---------------------------------------------------------------- Padding and Align


def test_padding_matches_box_padding():
    for pad in (1, (1, 2), (0, 1, 2, 3)):
        assert render_to_string(Padding("hi", pad), 10, 6) == render_to_string(Box("hi", padding=pad), 10, 6)
    out = lines(Padding("hi", (1, 2)), 10, 3)
    assert out[1] == "  hi"


@pytest.mark.parametrize(("h", "v", "x", "y"), [
    ("left", "top", 0, 0), ("right", "top", 8, 0), ("center", "center", 4, 2), ("right", "bottom", 8, 4),
])
def test_align_places_the_child(h, v, x, y):
    buf = render(Align(Text("hi", id="t"), h, v), 10, 5)
    rect = next(r for t, r in buf.regions if t == "t")
    assert (rect.x, rect.y) == (x, y)


def test_align_rejects_unknown_values_and_center_still_centers():
    with pytest.raises(ValueError):
        Align("x", "middle")
    assert lines(Center("hi"), 6, 3)[1] == "  hi"


# ---------------------------------------------------------------- Overlay slide


def drawer(slide: float | None, align: str = "left", valign: str = "middle") -> layers:
    panel = Box(Text("menu", id="item"), border=True, width=6)
    return layers(Text("." * 20 + "\n" + "." * 20 + "\n" + "." * 20), Overlay(panel, align=align, valign=valign,
                                                                               margin=0, slide=slide))


def test_overlay_slide_none_and_one_draw_in_place():
    assert render_to_string(drawer(None), 20, 3) == render_to_string(drawer(1.0), 20, 3)
    assert lines(drawer(1.0), 20, 3)[1].startswith("│menu│")


def test_overlay_slide_zero_hides_the_child():
    assert render_to_string(drawer(0.0), 20, 3) == "\n".join(["." * 20] * 3)


def test_overlay_slide_half_from_the_left_is_clipped_and_clicks_hit_it():
    buf = render(drawer(0.5), 20, 3)
    assert buf.lines()[1].startswith("nu│...")
    item = next(r for t, r in buf.regions if t == "item")
    assert item.x == 0 and item.w == 2  # the visible part of "menu"
    assert buf.target_at(0, 1) == "item"


def test_overlay_slide_from_the_right_and_from_the_bottom():
    right = lines(drawer(0.5, "right"), 20, 3)
    assert right[1].endswith("│me")
    bottom = lines(drawer(0.5, "center", "bottom"), 20, 3)
    assert bottom[:2] == ["." * 20] * 2 and "┌────┐" in bottom[2]


# ---------------------------------------------------------------- Menu submenus


def menu_at(align: str) -> list[str]:
    state = MenuState(items=[("Export", ["PNG", "SVG"]), "Quit"], id="m").open()
    return lines(Align(Box(Menu(state), border=True), align), 30, 6)


def test_submenu_opens_right_when_it_fits():
    out = menu_at("left")
    assert out[0] == "┌────────────┐┌─────┐"
    assert out[1] == "│ Export   ▸ ││ PNG │"


def test_submenu_opens_left_near_the_right_edge():
    out = menu_at("right")
    assert out[0] == " " * 9 + "┌─────┐┌────────────┐"
    assert out[1] == " " * 9 + "│ PNG ││ Export   ▸ │"


def test_submenu_click_targets_follow_the_left_side():
    state = MenuState(items=[("Export", ["PNG", "SVG"]), "Quit"], id="m").open()
    buf = render(Align(Box(Menu(state), border=True), "right"), 30, 6)
    assert buf.target_at(11, 1) == ("m", 0, 0)


# ---------------------------------------------------------------- demo page


def page_tester() -> Tester:
    return Tester(App(PAGE.state, PAGE.update, lambda s: PAGE.view(s, Ctx(0, True))), (90, 30))


def test_layout_extra_page_shows_wrap_padding_align_and_table():
    screen = page_tester().screen()
    for text in ("Wrap", "padded (1, 2)", "right, bottom", "write docs", "toggle drawer"):
        assert text in screen


def test_layout_extra_drawer_slides_in_with_ticks_and_out_again():
    t = page_tester().click("drawer")
    assert "Inbox" not in t.screen()
    for _ in range(SLIDE_FRAMES):
        t.send(Tick())
    assert "│ › Inbox" in t.screen()
    t.press("d")
    for _ in range(SLIDE_FRAMES):
        t.send(Tick())
    assert "Inbox" not in t.screen()


def test_layout_extra_table_rows_reorder_by_drag():
    t = page_tester().drag(("tasks", 0), ("tasks", 2))
    assert [r[0] for r in t.model.rows] == ["fix the bug", "ship it", "write docs", "celebrate"]


def test_overlay_slide_in_an_app_click_reaches_the_slid_child():
    class M(Model):
        hits: int = 0

    update = Update()

    @update.on(Click, target="item")
    def hit(m: M) -> M:
        return m.set(hits=m.hits + 1)

    t = Tester(App(M(), update, lambda m: drawer(0.5)), (20, 3)).click("item")
    assert t.model.hits == 1
