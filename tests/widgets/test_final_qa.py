"""Glitches found running the examples and the demo in a real terminal (tmux, 140x42 and 80x24)."""

from tuitela import App, Button, Header, Markdown, Model, Panel, Row, Text, choose, prompt
from tuitela.render.node import render_to_string
from tuitela.testing import Tester


class Empty(Model):
    n: int = 0


def blank(_m: Empty) -> Text:
    return Text("")


def opened(effect) -> Tester:
    def show(m: Empty):
        return m, effect

    t = Tester(App(Empty(), {"o": show}, blank), (100, 14))
    return t.press("o")


def test_markdown_list_item_keeps_its_continuation_lines():
    source = "- **Core:** one line\n  that goes on here\n- next item\n  - nested\n    more\n\nafter"
    assert render_to_string(Markdown(source), 40, 6).splitlines() == [
        " • Core: one line that goes on here",
        " • next item",
        "   • nested more",
        "",
        "after",
    ]


def test_markdown_continuation_stops_at_a_new_block():
    lines = render_to_string(Markdown("- item\n# Title\n- other\n---"), 20, 5).splitlines()
    assert lines[:3] == [" • item", "", "Title"]


def test_a_squeezed_button_keeps_its_label_in_the_middle():
    assert render_to_string(Row(Button("Digits")), 7, 1) == "Digits"
    assert render_to_string(Row(Button("Digits")), 12, 1) == "  Digits"
    assert render_to_string(Row(Button("Digits")), 4, 1) == "Digi"  # too narrow: the label is cut


def test_an_empty_title_draws_a_plain_border():
    assert render_to_string(Panel(Text("x"), title=""), 6, 3).splitlines()[0] == "┌────┐"


def test_prompt_without_title_does_not_repeat_the_question():
    screen = opened(prompt("Duration (minutes:seconds)")).screen()
    assert screen.count("Duration (minutes:seconds)") == 1


def test_choose_widens_to_fit_its_buttons():
    screen = opened(choose("Unsaved changes.", ["Save all and quit", "Quit without saving", "Cancel"])).screen()
    assert "  3. Cancel  " in screen and "Quit without saving" in screen


def test_header_right_side_never_touches_the_title():
    line = render_to_string(Header("tuitela chat", "project", right="read-only"), 30, 1)
    assert "project  read" in line
