"""The Basics pages of the gallery that run on their own, without the shell around them."""

from tuitela.demo.pages.basics import boxes, custom, frame, scroll


def test_frame_shows_headers_footers_rules_and_the_page_shortcuts(open_page):
    t = open_page(frame.PAGE)
    screen = t.screen()
    assert "app · 3 tasks" in screen and "v1.2" in screen and "● online" in screen
    assert "section" in screen and "═" in screen  # a Rule with a title, another with its own character
    assert "↑/↓ move" in screen  # Footer(pairs) and Help(pairs)
    assert "b busy" in screen  # Footer(): the shortcuts of the running app


def test_frame_busy_follows_the_key_and_the_switch(open_page):
    t = open_page(frame.PAGE)
    assert t.model.busy
    t.press("b")
    assert not t.model.busy
    t.click("busy")
    assert t.model.busy


def test_frame_dock_keeps_the_edges_around_the_body(open_page):
    lines = open_page(frame.PAGE).screen().splitlines()
    body = next(line for line in lines if "body" in line and "Dock(" not in line)
    assert body.index("left") < body.index("body") < body.index("right")
    assert "top" in lines[lines.index(body) - 1] and "bottom" in lines[lines.index(body) + 1]


def test_boxes_show_title_styles_borders_and_a_pinned_highlight(open_page):
    t = open_page(boxes.PAGE)
    screen = t.screen()
    assert screen.count("─ title ─") == 3 and screen.count("─ subtitle ─") == 3  # one box per title style
    assert "╔" in screen and "┏" in screen and "╭" in screen and "+--" in screen  # double, heavy, rounded, ascii
    assert "border=False" in screen and "─ fits ─" in screen and "─ fills ─" in screen
    assert all(f"Col: {side}" in screen for side in boxes.CROSS)


def test_boxes_fitting_panel_is_as_wide_as_its_text_and_the_other_takes_the_row(open_page):
    lines = open_page(boxes.PAGE).screen().splitlines()
    top = next(line for line in lines if "─ fits ─" in line)
    fits, fills = top.index("┐") - top.index("┌") + 1, top.rindex("┐") - top.index("┌", top.index("┐"))
    assert fits == len(boxes.FITS) + 4 and fills > fits * 2


def test_boxes_button_counts_presses_inside_the_panel_that_never_lights_up(open_page):
    t = open_page(boxes.PAGE)
    t.click("press").click("press")
    assert t.model.presses == 2 and "pressed 2" in t.screen()


def test_scrolling_sliders_move_the_viewports_that_read_the_model(open_page):
    t = open_page(scroll.PAGE)
    assert "line 01" in t.screen() and "line 30" in t.screen()  # the top of three, the end of the anchored one
    t.click("offset").press("right", "right", "right")
    assert t.model.offset == 3
    lines = t.screen().splitlines()
    row = next(line for line in lines if "line 04" in line)
    assert "line 01" in row and "line 22" in row  # by itself: at the top; in the model: 3 down; anchored: 3 up
    assert "line 27" in t.screen() and "line 28" not in t.screen()  # the anchored one ends three lines early
    t.click("x").press("right", "right")
    assert t.model.x == 2 and "02 alpha" not in t.screen() and " alpha" in t.screen()


def test_scrolling_split_is_vertical_and_the_tooltip_follows_the_switch(open_page):
    t = open_page(scroll.PAGE)
    assert scroll.TIP in t.screen()
    t.click("tip")
    assert not t.model.tip and scroll.TIP not in t.screen()
    before = t.model.split.ratio
    t.click("top").press("ctrl+down")
    assert t.model.split.vertical and t.model.split.ratio > before


def test_custom_rating_takes_keys_and_clicks_and_the_levels_follow(open_page):
    t = open_page(custom.PAGE)
    assert t.model.taste == 3 and "★ ★ ★ ☆ ☆" in t.screen()
    t.press("right")  # the first Rating has the focus
    assert t.model.taste == 4
    t.click(("service", 0))  # a click on the first star: one star, and the focus
    assert t.model.service == 1 and "★ ☆ ☆ ☆ ☆" in t.screen()
    t.press("left", "left")
    assert t.model.service == 0  # never below zero


def test_custom_level_is_a_node_that_only_draws(open_page):
    t = open_page(custom.PAGE)
    bar = next(line for line in t.screen().splitlines() if "█" in line and "░" in line)
    filled, empty = bar.count("█"), bar.count("░")
    assert abs(filled / (filled + empty) - (3 + 4) / 10) < 0.05  # the mean of the two ratings, out of five stars
