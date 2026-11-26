"""Rule in the borders' lines and Panel as a callout colored by its kind."""

import pytest

from tuitela import App, Field, Input, Model, Panel, Rule, Style, Text, render, render_to_string
from tuitela.testing import Tester


def fg(color: str):
    return Style(fg=color).cell[0]


@pytest.mark.parametrize(("border", "line"), [
    ("square", "─"), ("heavy", "━"), ("double", "═"), ("dashed", "╌"), ("dotted", "┈"), ("ascii", "-"),
])
def test_a_rule_draws_the_line_of_a_border(border, line):
    assert render_to_string(Rule(border=border), 6, 1) == line * 6


def test_a_rule_keeps_its_square_line_and_its_own_char_by_default():
    assert render_to_string(Rule(), 4, 1) == "────"
    assert render_to_string(Rule(char="~"), 4, 1) == "~~~~"
    assert render_to_string(Rule("hi", border="heavy"), 10, 1) == "━━ hi ━━━━"
    with pytest.raises(ValueError, match="border"):
        Rule(border="wavy")  # ty: ignore[invalid-argument-type]


@pytest.mark.parametrize(("kind", "color"), [
    ("info", "$primary"), ("success", "$success"), ("warning", "$warning"), ("error", "$error"),
])
def test_a_panel_kind_colors_its_border_and_title(kind, color):
    panel = Panel(Text("disk almost full"), title="Note", kind=kind)
    buf = render(panel, 24, 3)
    title = render_to_string(panel, 24, 3).splitlines()[0].index("Note")
    assert buf.styles[0][0] == fg(color)  # the corner
    assert buf.styles[title][0] == fg(color) and buf.styles[title][2] & Style(bold=True).flags


def test_a_panel_without_kind_keeps_its_plain_border():
    assert render(Panel(Text("x"), title="Note"), 12, 3).styles[0][0] == fg("$border")
    with pytest.raises(ValueError, match="kind"):
        Panel(Text("x"), kind="danger")  # ty: ignore[invalid-argument-type]


class Screen(Model):
    note: Field = Field()


def callout(m: Screen):
    return Panel(Input(m.note), title="Note", kind="warning")


def test_a_callout_keeps_its_color_while_the_focus_is_inside():
    t = Tester(App(Screen(), callout), (20, 3))
    assert t.focus == ("note",)
    assert t.app._last.styles[0][0] == fg("$warning")
