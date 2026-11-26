"""Wrap, padding, Align (slide, margin, backdrop), submenus that open to the left and the Layout extras demo page."""

from __future__ import annotations

from functools import partial

import pytest

from tuitela import App, Click, Layers, List, ListState, Model, Text, Tween, Update
from tuitela.demo.pages.basics.placement import PAGE
from tuitela.layout.box import Box
from tuitela.layout.menu import Menu, MenuState
from tuitela.layout.stack import Align, Center, Wrap
from tuitela.render.node import render, render_to_string
from tuitela.render.options import Horizontal, Vertical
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


def test_an_empty_wrap_takes_no_room():
    assert Wrap().measure(10) == (0, 0)


# ---------------------------------------------------------------- padding and Align


def test_box_padding_puts_space_around_the_child():
    assert lines(Box("hi", padding=(1, 2)), 10, 3)[1] == "  hi"
    assert Box("hi", padding=(0, 1, 2, 3)).measure(10) == (6, 3)


@pytest.mark.parametrize(("h", "v", "x", "y"), [
    ("left", "top", 0, 0), ("right", "top", 8, 0), ("center", "center", 4, 2), ("right", "bottom", 8, 4),
])
def test_align_places_the_child(h, v, x, y):
    buf = render(Align(Text("hi", id="t"), h, v), 10, 5)
    rect = next(r for t, r in buf.regions if t == "t")
    assert (rect.x, rect.y) == (x, y)


def test_align_takes_center_and_middle_on_both_axes():
    for h, v in (("center", "center"), ("middle", "middle"), ("center", "middle")):
        assert lines(Align("hi", h, v), 6, 3)[1] == "  hi"
    assert lines(Center("hi"), 6, 3)[1] == "  hi"
    with pytest.raises(ValueError):
        Align("x", "top")  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError):
        Align("x", "left", "right")  # ty: ignore[invalid-argument-type]


def test_align_margin_keeps_the_child_off_the_edges_and_counts_in_its_size():
    buf = render(Align(Text("hi", id="t"), "right", "bottom", margin=(1, 2)), 10, 5)
    rect = next(r for t, r in buf.regions if t == "t")
    assert (rect.x, rect.y) == (6, 3)
    assert Align("hi", margin=(1, 2), shadow=True).measure(10) == (6, 4)


# ---------------------------------------------------------------- Align slide


def drawer(slide: float | None, align: Horizontal = "left", valign: Vertical = "middle") -> Layers:
    panel = Box(Text("menu", id="item"), border=True, width=6)
    return Layers(Text("." * 20 + "\n" + "." * 20 + "\n" + "." * 20), Align(panel, align, valign, slide=slide))


def test_align_slide_none_and_one_draw_in_place():
    assert render_to_string(drawer(None), 20, 3) == render_to_string(drawer(1.0), 20, 3)
    assert lines(drawer(1.0), 20, 3)[1].startswith("│menu│")


def test_align_slide_zero_hides_the_child():
    assert render_to_string(drawer(0.0), 20, 3) == "\n".join(["." * 20] * 3)


def test_align_slide_half_from_the_left_is_clipped_and_clicks_hit_it():
    buf = render(drawer(0.5), 20, 3)
    assert buf.lines()[1].startswith("nu│...")
    item = next(r for t, r in buf.regions if t == "item")
    assert item.x == 0 and item.w == 2  # the visible part of "menu"
    assert buf.target_at(0, 1) == "item"


def test_align_slide_from_the_right_and_from_the_bottom():
    right = lines(drawer(0.5, "right"), 20, 3)
    assert right[1].endswith("│me")
    bottom = lines(drawer(0.5, "center", "bottom"), 20, 3)
    assert bottom[:2] == ["." * 20] * 2 and "┌────┐" in bottom[2]


# ---------------------------------------------------------------- Menu submenus


def menu_at(align: Horizontal) -> list[str]:
    state = MenuState(items=[("Export", ["PNG", "SVG"]), "Quit"]).expand()
    return lines(Align(Box(Menu(state, id="m"), border=True), align), 30, 6)


def test_submenu_opens_right_when_it_fits():
    out = menu_at("left")
    assert out[0] == "┌────────────┐┌─────┐"
    assert out[1] == "│ Export   ▸ ││ PNG │"


def test_submenu_opens_left_near_the_right_edge():
    out = menu_at("right")
    assert out[0] == " " * 9 + "┌─────┐┌────────────┐"
    assert out[1] == " " * 9 + "│ PNG ││ Export   ▸ │"


def test_submenu_click_targets_follow_the_left_side():
    state = MenuState(items=[("Export", ["PNG", "SVG"]), "Quit"]).expand()
    buf = render(Align(Box(Menu(state, id="m"), border=True), "right"), 30, 6)
    assert buf.target_at(11, 1) == ("m", 0, 0)


# ---------------------------------------------------------------- demo page


def page_tester() -> Tester:
    return Tester(App(PAGE.state, PAGE.update, page_view), (90, 30))


def page_view(s):
    return PAGE.view(s)


def test_layout_extra_page_shows_wrap_padding_align_and_table():
    screen = page_tester().screen()
    for text in ("─ wrap ─", "padded (1, 2)", "right, bottom", "write docs", "toggle drawer"):
        assert text in screen


def test_layout_extra_drawer_opens_with_the_focus_and_closes():
    t = page_tester().press("d")
    assert t.model.drawer and t.focus == ("places",)
    t.press("esc")
    assert not t.model.drawer and t.focus == ("tasks",)


def test_overlay_with_a_tween_slides_by_itself_and_its_widgets_take_the_focus_while_it_opens():
    opening = Tween(0.0, 1.0, frames=10**9).started()  # stays near 0 for the whole test
    t = Tester(App(M(), update_none, partial(slid_list, opening)), (30, 6))
    assert any(key == ("items",) for key, *_ in t.app._last.widgets) and "apple" not in t.screen()
    assert "apple" in render_to_string(slid_list(Tween(0.0, 1.0).started(), M()), 30, 6)  # no App: the end value
    closed = Tween(1.0, 0.0, frames=1)
    assert "apple" not in render_to_string(slid_list(closed, M()), 30, 6)


class M(Model):
    items: ListState = ListState(("apple", "pear"))


def update_none(m: M, msg) -> M:
    return m


def slid_list(slide: Tween, m: M):
    return Layers(Text("base"), Align(Box(List(m.items), border=True), "left", "middle", slide=slide))


def test_layout_extra_table_rows_reorder_by_drag():
    t = page_tester().drag(("tasks", 0), ("tasks", 2))
    assert [r[0] for r in t.model.tasks.rows] == ["fix the bug", "ship it", "write docs", "celebrate"]


def test_align_slide_in_an_app_click_reaches_the_slid_child():
    class M(Model):
        hits: int = 0

    update = Update()

    @update.on(Click, target="item")
    def hit(m: M) -> M:
        return m.set(hits=m.hits + 1)

    t = Tester(App(M(), update, lambda m: drawer(0.5)), (20, 3)).click("item")
    assert t.model.hits == 1
