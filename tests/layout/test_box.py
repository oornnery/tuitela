"""Box and Panel: the title on the top border and the subtitle on the bottom one."""

from tuitela import (
    Align,
    App,
    Box,
    Field,
    Input,
    Layers,
    Model,
    Panel,
    Rain,
    Style,
    Text,
    render,
    render_to_string,
)
from tuitela.testing import Tester


def test_a_subtitle_is_drawn_on_the_bottom_border_at_the_right():
    lines = render_to_string(Box(Text("body"), border=True, title="Tasks", subtitle="3 of 9"), 24, 3).splitlines()
    assert lines[0] == "┌─ Tasks ──────────────┐"
    assert lines[2] == "└───────────── 3 of 9 ─┘"


def test_subtitle_align_puts_it_on_the_left_or_in_the_middle():
    left = render_to_string(Box(Text("x"), border=True, subtitle="note", subtitle_align="left"), 20, 3)
    center = render_to_string(Box(Text("x"), border=True, subtitle="note", subtitle_align="center"), 20, 3)
    assert left.splitlines()[2] == "└─ note ───────────┘"
    assert center.splitlines()[2] == "└────── note ──────┘"


def test_a_box_is_as_wide_as_its_subtitle_needs():
    box = Box(Text("x"), border=True, subtitle="a long subtitle")
    assert box.measure(40)[0] == len("a long subtitle") + 8  # as with a title
    assert Box(Text("x"), border=True, subtitle="").measure(40)[0] == 3  # an empty subtitle: a plain border


def test_a_subtitle_takes_its_own_style_and_a_text():
    buf = render(Box(Text("x"), border=True, subtitle="saved", subtitle_style="$success", width=16), 16, 3)
    start = buf.lines()[2].index("saved")
    assert buf.styles[2 * buf.w + start] == Style(fg="$success").cell
    rich = Box(Text("x"), border=True, subtitle=Text(("3", "bold"), " of 9"), width=16)
    assert "3 of 9" in render_to_string(rich, 16, 3).splitlines()[2]


def test_a_box_without_a_border_draws_no_subtitle():
    assert "note" not in render_to_string(Box(Text("x"), subtitle="note"), 20, 3)


class Notes(Model):
    draft: Field = Field()


def notes_view(m: Notes):
    with Panel(title="Notes", subtitle=f"{len(m.draft.value)} characters"):
        yield Input(m.draft)


def test_a_panel_keeps_its_subtitle_when_the_focus_lights_it_up():
    t = Tester(App(Notes(), notes_view), (30, 3))
    t.type("hello")
    bottom = t.screen().splitlines()[2]
    assert bottom.endswith(" 5 characters ─┘")
    start = bottom.index("5 characters")
    frame = t.app._last
    assert frame.styles[2 * frame.w + start][0] == Style(fg="$muted").cell[0]  # the subtitle keeps its own color
    assert frame.styles[2 * frame.w + 1][0] == Style(fg="$primary").cell[0]  # on the lit border


def chips() -> Text:
    return Text(("chips chips chips", "$bg on $primary"), wrap=False)


def test_a_box_over_another_layer_does_not_take_the_colors_under_it():
    card = Box(Text("menu"), style="on $surface", width=8)
    buf = render(Layers(chips(), Align(card, "left", "top")), 20, 1)
    assert buf.lines()[0] == "menu    ips chips"
    assert buf.styles[0] == Style(bg="$surface").cell  # not the chips' dark text on the card's color
    assert buf.styles[9] == Style(fg="$bg", bg="$primary").cell  # the layer below, where the card is not


def test_a_box_with_no_colors_over_another_layer_hides_what_is_under_it():
    buf = render(Layers(chips(), Align(Box(Text("menu"), width=8), "left", "top")), 20, 1)
    assert buf.styles[0] == Style().cell and buf.styles[6] == Style().cell  # the base colors, not the chips'


def test_a_box_in_the_first_layer_still_takes_the_text_color_around_it():
    buf = render(Box(Box(Text("warm"), style="on $surface"), style="$warning"), 10, 1)
    assert buf.styles[0] == Style(fg="$warning", bg="$surface").cell


def test_the_content_over_an_effect_keeps_its_own_colors():
    card = Box(Text("card"), style="on $surface", width=10)
    buf = render(Rain(content=card, density=1.0), 10, 1)
    assert buf.styles[0] == Style(bg="$surface").cell


def test_a_box_inside_a_box_over_another_layer_keeps_the_outer_colors():
    card = Box(Box(Text("menu"), padding=(0, 1)), style="$warning on $surface", width=8)
    buf = render(Layers(chips(), Align(card, "left", "top")), 20, 1)
    assert buf.styles[1] == Style(fg="$warning", bg="$surface").cell  # the inner box wipes nothing
    assert buf.over == 0
