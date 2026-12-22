"""The App pages of the gallery that run on their own, without the shell around them."""

from tuitela import App, AppKeys, look
from tuitela.demo.pages.app import layers, shell, tools
from tuitela.demo.pages.basics import frame
from tuitela.testing import Tester


def test_layers_draws_the_toasts_stack_in_the_corner_by_hand(open_page):
    lines = open_page(layers.PAGE).screen().splitlines()
    top = next(i for i, line in enumerate(lines) if "─ Saved ─" in line)
    assert "3 files written" in lines[top + 1] and "━━━━" in lines[top + 2]  # bar=True: the time left
    assert "ctrl+z undoes ─┘" in lines[top + 3]
    assert lines[top].rstrip().endswith("┐") and len(lines[top].rstrip()) == 120 - layers.MARGIN[1]


def test_layers_p_moves_the_toasts_stack_through_the_places_of_the_app(open_page):
    t = open_page(layers.PAGE)
    t.press("p", "p")
    assert t.model.place == "top-left" and '"top-left"' in t.screen()
    top = next(i for i, line in enumerate(t.screen().splitlines()) if "─ Saved ─" in line)
    assert top == layers.MARGIN[0] and t.screen().splitlines()[top].startswith(" " * layers.MARGIN[1] + "┌")
    t.press(*"pppp")
    assert t.model.place == "bottom-right"  # around to the first


def test_layers_card_opens_over_the_page_and_esc_closes_it(open_page):
    t = open_page(layers.PAGE)
    assert "─ card ─" not in t.screen()
    t.press("c")
    assert t.model.over == "card" and "─ card ─" in t.screen() and "Layers(page" in t.screen()
    t.press("esc")
    assert t.model.over == "" and "─ card ─" not in t.screen()


def test_layers_window_is_a_modal_closed_by_its_button(open_page):
    t = open_page(layers.PAGE)
    t.press("w")
    assert "─ Modal ─" in t.screen() and "shadow=False" in t.screen()
    t.click("close")
    assert t.model.over == ""


def test_layers_theme_picker_marks_a_theme_and_enter_applies_it(open_page):
    before = look.theme.name
    try:
        t = open_page(layers.PAGE)
        t.press("t")
        assert "─ ThemePicker ─" in t.screen() and "(current)" in t.screen()
        start = t.model.theme
        t.press("down", "enter")
        assert t.model.over == "" and look.theme.name == layers.NAMES[start + 1]
    finally:
        look.set(theme=before)


def test_tools_shows_the_frame_meter_of_an_app_that_keeps_one():
    page = tools.PAGE
    off = Tester(App(page.state, page.update, page.view, keys=AppKeys(quit=())), (120, 30))
    assert "meter off" in off.screen()
    on = Tester(App(page.state, page.update, page.view, keys=AppKeys(quit=()), meter=True), (120, 30))
    on.press("tab")
    assert "meter off" not in on.screen() and " ms" in on.screen() and "fps" in on.screen()


def test_frame_footer_keeps_its_gap_and_help_stays_on_one_line(open_page):
    assert "main    v1.2" in open_page(frame.PAGE).screen()  # Footer(keys, "main", "v1.2", gap=4)
    narrow = open_page(frame.PAGE, (36, 60)).screen().splitlines()
    starts = [line.strip("│ ").split(" ·")[0] for line in narrow]
    assert not any(start in ("/ search", "q quit", "enter open") for start in starts)  # wrap=False: cut, not wrapped


def test_layers_key_menu_is_a_titled_box_with_a_shortcut_per_line(open_page):
    t = open_page(layers.PAGE)
    t.press("k")
    lines = t.screen().splitlines()
    top = next(i for i, line in enumerate(lines) if "─ Space ─" in line)
    assert lines[top + 1].strip("│ ").startswith("f") and "Open file picker" in lines[top + 1]
    assert "Write changes to disk" in lines[top + 2]
    t.press("esc")
    assert "─ Space ─" not in t.screen()


def test_esc_closes_each_layer_in_the_gallery_and_the_focus_goes_back():
    from tuitela import AppKeys, demo
    from tuitela.testing import Tester

    section = next(i for i, p in enumerate(demo.PAGES) if p.name == "Layers")
    for key, layer in (("c", "card"), ("k", "keys"), ("w", "window")):
        t = Tester(App(demo.Demo().go(section), demo.update, demo.view, keys=AppKeys(quit=())), (120, 36))
        t.press("enter", key)
        assert t.app.model.states[section].over == layer
        t.press("esc")
        assert t.app.model.states[section].over == "" and t.focus == ("states", section, layer)


def test_shell_header_has_its_slots_and_the_sidebar_pins_items_at_the_bottom(open_page):
    t = open_page(shell.PAGE)
    lines = t.screen().split("\n")
    bar = next(line for line in lines if "Engine active" in line)
    assert bar.index("◧ ← → Home") < bar.index("Search or call") < bar.index("ctrl+k") < bar.index("● Engine active")
    rows = [y for y, line in enumerate(lines) if "Contacts" in line or "Settings" in line]
    assert rows[1] - rows[0] > 1  # free rows between the places and the pinned items


def test_shell_places_open_and_back_and_forward_walk_the_trail(open_page):
    t = open_page(shell.PAGE)
    t.click(text="History").press("enter")  # a click marks the row, enter opens it
    assert "trail: Home › History" in t.screen()
    t.click(text="←")
    assert "trail: Home › History" not in t.screen() and "trail: Home" in t.screen()
    t.click(text="→")
    assert "trail: Home › History" in t.screen()


def test_shell_search_key_is_kept_while_the_field_has_the_focus_and_the_bell_clears(open_page):
    t = open_page(shell.PAGE)
    t.press("ctrl+k").type("ana")
    assert "search: ana" in t.screen()
    t.press("ctrl+b")  # kept too: the field does not take it
    assert "Platform" not in t.screen()
    assert "♪ 2" in t.screen()
    t.click(text="♪ 2")
    assert "♪ 2" not in t.screen()
