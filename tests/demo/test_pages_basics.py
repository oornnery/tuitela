"""The Basics pages of the gallery that run on their own, without the shell around them."""

from tuitela import look
from tuitela.demo.pages.basics import align, boxes, custom, frame, layout, looks, placement, scroll, text


def test_frame_shows_headers_footers_rules_and_the_page_shortcuts(open_page):
    t = open_page(frame.PAGE)
    screen = t.screen()
    assert "app · saving…" in screen and "v1.2" in screen  # one Header: busy, with something at the right
    assert 'border="square", align="left"' in screen  # one Rule, its title naming its options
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


def test_boxes_draw_one_box_of_each_kind_and_its_keys_switch_the_options(open_page):
    t = open_page(boxes.PAGE)
    screen = t.screen()
    assert screen.count("─ title ─") == 1 and 'title_style="bold"' in screen
    assert 'border="square"' in screen and "─ fits ─" in screen and "─ fills ─" in screen
    t.press("t", "b")
    assert t.model.title_style == boxes.TITLE_STYLES[1] and 'title_style="bold $primary"' in t.screen()
    assert t.model.border == "double" and "╔═ border ═" in t.screen()
    t.press(*("b",) * (len(boxes.BORDERS) - 3))  # on to the last one: no border at all
    assert t.model.border is False and "border=False" in t.screen() and "─ border ─" not in t.screen()
    t.press("b")
    assert t.model.border == "rounded" and "╭─ border ─" in t.screen()  # round again, from the first


def test_boxes_highlight_key_pins_the_panel_on_and_off(open_page):
    t = open_page(boxes.PAGE)
    assert t.model.focused is None and "the focus decides" in t.screen()
    t.press("f")
    assert t.model.focused is True and "─ focused=True ─" in t.screen() and "always lit" in t.screen()
    t.press("f")
    assert t.model.focused is False and "never lit" in t.screen()
    t.press("f")
    assert t.model.focused is None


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


def test_looks_page_draws_each_widget_once_and_s_switches_them_to_solid(open_page):
    t = open_page(looks.PAGE)
    screen = t.screen()
    assert "─ solid=False" in screen and "━━● sound" in screen and "(●) small" in screen
    assert "✓ Account ──" in screen and screen.count("sound") == 2  # one Checkbox and one Switch
    t.press("s")
    screen = t.screen()
    assert t.model.solid and not look.solid  # the page's widgets only, not the default
    assert "─ solid=True" in screen and " ON  sound" in screen and " ●  small" in screen
    assert "█" in screen and "░" in screen and " ✓ Account " in screen  # the solid Slider and Stepper
    assert "━━● sound" not in screen and "(●) small" not in screen


def test_looks_page_default_key_sets_look_solid_for_the_page_and_its_dialog(open_page):
    try:
        t = open_page(looks.PAGE)
        assert "[ Ask ]" in t.screen()
        t.press("d")
        assert look.solid and t.model.default and not t.model.solid
        t.press("a")
        assert t.dialog is not None and "[" not in t.screen().split("Confirm")[1]  # the dialog's buttons too
        t.press("esc", "d")
        assert not look.solid
    finally:
        look.set(solid=False)


def test_frame_rule_can_have_its_title_in_the_middle(open_page):
    t = open_page(frame.PAGE).press("a")
    assert t.model.align == "center"
    line = next(row for row in t.screen().splitlines() if 'align="center"' in row)
    left, right = line.split('border="square"')
    assert abs(left.count("─") - right.count("─")) <= 1


def test_frame_header_clock_follows_its_key(open_page):
    t = open_page(frame.PAGE)
    assert t.model.clock is False
    t.press("c")
    assert t.model.clock is True and "clock=True" in t.screen()
    t.press("c")
    assert t.model.clock == "%H:%M" and 'clock="%H:%M"' in t.screen()


def chips_row(t) -> str:
    return next(line for line in t.screen().splitlines() if " a " in line and " c " in line)


def test_alignment_keys_switch_align_and_justify(open_page):
    t = open_page(align.PAGE)
    assert t.model.justify == "between"
    assert chips_row(t).rstrip(" │").endswith("c")  # the last chip at the right end of the row
    t.press(*("j",) * 3)  # between, around, evenly, start
    assert t.model.justify == "start" and 'Row(justify="start")' in t.screen()
    assert " a   b   c " in chips_row(t)  # one column apart: the gap of the row
    t.press("a", "a")
    assert t.model.align == "center" and 'Col(align="center")' in t.screen()
    longer = next(line for line in t.screen().splitlines() if "a longer one" in line)
    assert longer.index("a longer one") > len(longer) // 8  # in the middle of its panel, not at the left


def test_alignment_page_shows_the_height_limits(open_page):
    lines = open_page(align.PAGE).screen().splitlines()
    limited = next(i for i, line in enumerate(lines) if "max_height=6" in line)
    top = next(i for i, line in enumerate(lines) if "─ grow=1 ─" in line)
    assert limited - top + 1 == align.COLUMN_ROWS  # stopped at its max_height, not stretched to the row


def test_boxes_callout_and_badge_go_through_every_kind_and_variant(open_page):
    t = open_page(boxes.PAGE)
    for kind in boxes.KINDS:
        assert t.model.kind == kind and f"─ {kind.capitalize()} ─" in t.screen()
        t.press("k")
    for variant in boxes.BADGES:
        assert t.model.badge == variant and f'  {variant}  Text(label, badge="{variant}")' in t.screen()
        t.press("v")


def test_frame_rule_key_draws_the_line_of_each_border(open_page):
    t = open_page(frame.PAGE)
    drawn = {"heavy": "━━ border", "dashed": "╌╌ border", "double": "══ border"}
    seen = set()
    for _ in frame.RULES:
        t.press("r")
        if t.model.rule in drawn:
            assert drawn[t.model.rule] in t.screen()
            seen.add(t.model.rule)
    assert seen == set(drawn)


def test_layout_align_key_moves_the_box_in_its_row(open_page):
    t = open_page(layout.PAGE)
    assert t.model.align == "center"
    t.press("a")
    assert t.model.align == "end" and 'align="end"' in t.screen()


def test_placement_title_key_moves_the_title_and_the_subtitle(open_page):
    t = open_page(placement.PAGE)
    assert any("┌─ title ─" in line for line in t.screen().splitlines())
    t.press("t", "t")
    assert t.model.side == "right" and any("─ title ─┐" in line for line in t.screen().splitlines())


def test_text_keys_switch_wrapping_and_alignment(open_page):
    t = open_page(text.PAGE)
    assert "日本語" in t.screen()  # wrapped: the whole sentence shows
    t.press("w", "a", "a")
    assert not t.model.wrap and "日本語" not in t.screen() and "wrap=False" in t.screen()
    assert t.model.align == "right"
    assert any(line.rstrip(" │").endswith(" right") for line in t.screen().splitlines())  # at the right edge
