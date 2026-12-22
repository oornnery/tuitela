"""pick_color: exact hex values, hue/saturation/lightness keys and the generated palette row."""

import colorsys

import pytest

from tuitela import App, Paste, Text, Update
from tuitela.testing import Tester
from tuitela.widgets.dialogs.color import PALETTE_STEPS, adjust_color, color_grid, palette_from, pick_color


def hls(color: str) -> tuple[float, float, float]:
    return colorsys.rgb_to_hls(*(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)))


GOT: list = []  # what the dialog answered: ("pick", value), ("cancel", None)...


def picked(m, value):
    GOT.append(("pick", value))
    return m


def cancelled(m):
    GOT.append(("cancel", None))
    return m


CALLS = {"on_pick": picked, "on_cancel": cancelled}


def open_dialog(initial: str = "#336699"):
    GOT.clear()
    update = Update()
    update.key("o")(lambda m: (m, pick_color(initial, **CALLS)))
    t = Tester(App(0, update, lambda m: Text("background")), (80, 24))
    return t.press("o"), GOT


def test_palette_from_goes_dark_to_light_around_the_color_then_complement():
    colors = palette_from("#336699", steps=2)
    assert len(colors) == 2 * 2 + 2 and colors[2] == "#336699"
    shades = [hls(c)[1] for c in colors[:-1]]
    assert shades == sorted(shades) and len(set(shades)) == len(shades)
    hue, _, _ = hls(colors[-1])
    assert abs(((hue - hls("#336699")[0]) % 1) - 0.5) < 0.01


def test_palette_from_validates_and_resolves_tokens():
    assert palette_from("$primary")[PALETTE_STEPS].startswith("#")
    assert palette_from("#ABCDEF", steps=0)[0] == "#abcdef"
    with pytest.raises(ValueError, match="#rrggbb"):
        palette_from("blue")
    with pytest.raises(ValueError, match="steps"):
        palette_from("#000000", steps=-1)


def test_adjust_color_turns_hue_and_clamps_tones():
    assert adjust_color("#ff0000", hue=1 / 3) == "#00ff00"
    assert adjust_color("#808080", lightness=2) == "#ffffff"
    assert adjust_color("#ff0000", saturation=-1) == "#808080"


def test_color_not_in_grid_opens_marked_in_the_palette_row():
    t, got = open_dialog("#336699")
    assert "#336699" in t.screen()
    t.press("enter")
    assert got == [("pick", "#336699")]


def test_palette_row_is_navigable_and_clickable():
    t, got = open_dialog("#336699")
    t.press("right", "enter")
    assert got[-1] == ("pick", palette_from("#336699")[PALETTE_STEPS + 1])
    t.press("o").click(("color", len(color_grid()), 0))
    assert got[-1] == ("pick", palette_from("#336699")[0])


def test_moving_in_the_grid_rebuilds_the_palette():
    t, got = open_dialog("#336699")
    t.press("up")  # into the theme tokens row: the marked token becomes the base
    base = t.dialog.color
    t.press("down", "enter")
    assert got[-1] == ("pick", palette_from(base)[PALETTE_STEPS])


def test_typing_a_hex_value_picks_the_exact_color():
    t, got = open_dialog("#336699")
    t.press("#")
    assert "rrggbb" in t.screen()
    t.type("C0FFEE")
    assert "#c0ffee" in t.screen()
    t.press("enter")
    assert got == [("pick", "#c0ffee")]


def test_hex_entry_ignores_non_hex_keys_and_esc_leaves_it():
    t, got = open_dialog("#336699")
    t.press("#").type("zz12")
    assert t.dialog.hex.value == "12" and t.dialog.color == "#336699"
    t.press("esc")
    assert t.dialog is not None and t.dialog.hex is None
    t.press("esc")
    assert got == [("cancel", None)]


def test_hsl_keys_adjust_the_marked_color():
    t, got = open_dialog("#336699")
    t.press("L")
    lighter = t.dialog.color
    assert hls(lighter)[1] > hls("#336699")[1]
    t.press("H", "s", "enter")
    assert got[-1][1] not in ("#336699", lighter)


def test_pasting_a_hex_value_sets_the_color():
    t, got = open_dialog("#336699")
    t.send(Paste("#123456")).press("enter")
    assert got == [("pick", "#123456")]


def test_help_line_lists_the_adjust_keys():
    t, _ = open_dialog()
    assert "h/H s/S l/L" in t.screen()


def test_the_keys_belong_to_a_widget_that_takes_the_focus_back_after_typing():
    t, got = open_dialog("#336699")
    assert t.focus == ("keys",)
    t.press("#")
    assert t.focus == ("hex",)
    t.press("esc")
    assert t.focus == ("keys",)
    t.press("right", "enter")
    assert got == [("pick", palette_from("#336699")[PALETTE_STEPS + 1])]
