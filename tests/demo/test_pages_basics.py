"""The Basics pages of the gallery that run on their own, without the shell around them."""

from tuitela import look
from tuitela.demo.pages.basics import align, boxes, custom, frame, looks, scroll


def test_frame_shows_headers_footers_rules_and_the_page_shortcuts(open_page):
    t = open_page(frame.PAGE)
    screen = t.screen()
    assert "app · 3 tasks" in screen and "v1.2" in screen and "● online" in screen
    assert "centered" in screen and "═" in screen  # a Rule with a title, another with its own character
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


def test_looks_page_shows_each_widget_plain_and_solid(open_page):
    screen = open_page(looks.PAGE).screen()
    assert "[ Save ]" in screen or " Save " in screen
    assert "━━● sound" in screen and " ON  sound" in screen  # the Switch, both ways
    assert "(●) small" in screen and " ●  small" in screen
    assert "█" in screen and "░" in screen  # the solid Slider
    assert " ✓ Account " in screen and "✓ Account ──" in screen


def test_looks_page_switch_sets_the_default_for_the_page_and_its_dialog(open_page):
    try:
        t = open_page(looks.PAGE)
        assert "[ Ask ]" in t.screen() or "[" in t.screen()
        t.press("s")
        assert look.solid and t.model.solid
        t.press("a")
        assert t.dialog is not None and "[" not in t.screen().split("Confirm")[1]  # the dialog's buttons too
        t.press("esc", "s")
        assert not look.solid
    finally:
        look.set(solid=False)


def test_frame_rule_can_have_its_title_in_the_middle(open_page):
    line = next(row for row in open_page(frame.PAGE).screen().splitlines() if "centered" in row)
    left, right = line.split("centered")
    assert abs(left.count("─") - right.count("─")) <= 1


def test_alignment_page_shows_align_justify_and_the_height_limits(open_page):
    lines = open_page(align.PAGE).screen().splitlines()
    assert all(any(f"align: {side}" in line for line in lines) for side in align.CROSS)
    between = next(line for line in lines if line.lstrip("│ ").startswith("between"))
    assert between.rstrip(" │").endswith("c")  # the last chip at the right end of the row
    start = next(line for line in lines if line.lstrip("│ ").startswith("start"))
    assert " a   b   c " in start  # one column apart: the gap of the row
    limited = next(i for i, line in enumerate(lines) if "max_height=6" in line)
    top = next(i for i, line in enumerate(lines) if "─ grow=1 ─" in line)
    assert limited - top + 1 == align.COLUMN_ROWS  # stopped at its max_height, not stretched to the row


def test_boxes_show_a_callout_per_kind_and_a_badge_per_variant(open_page):
    screen = open_page(boxes.PAGE).screen()
    assert all(f"─ {kind.capitalize()} ─" in screen for kind in boxes.KINDS)
    assert "badge=variant):  default   primary   success   warning   error" in screen


def test_frame_rules_draw_the_lines_of_the_borders(open_page):
    screen = open_page(frame.PAGE).screen()
    assert "━━ heavy ━━" in screen and "╌╌ dashed ╌╌" in screen and "══ char ══" in screen
