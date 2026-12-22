"""Input(look=...): plain (the default), box (its own border, the label as title), underline and filled."""

from pathlib import Path

import pytest

from tuitela import App, Col, Field, Input, Model, Style, render, render_to_string
from tuitela.testing import Tester, assert_snapshot

LOOK_ROWS = {"plain": 1, "underline": 2, "filled": 1}
SNAPSHOTS = Path(__file__).parents[2] / "snapshots"


def fg(color: str):
    return Style(fg=color).cell[0]


def test_plain_is_the_default_look():
    assert Input("hi").measure(20) == (20, 1) == Input("hi", look="plain").measure(20)
    assert render_to_string(Input("hi").pin(False), 6, 1) == "hi"


def test_box_draws_its_own_border_with_the_label_as_title():
    field = Input("ls -la", look="box", label="Shell").pin(False)
    assert field.measure(20) == (20, 3)
    assert render_to_string(field, 20, 3).splitlines() == [
        "┌─ Shell ──────────┐",
        "│ ls -la           │",
        "└──────────────────┘",
    ]
    assert render(field, 20, 3).styles[0][0] == fg("$border")
    assert render(Input("", look="box").pin(True), 20, 3).styles[0][0] == fg("$primary")


def test_underline_draws_a_line_under_the_field_lit_by_the_focus():
    field = Input("name", look="underline")
    assert field.measure(10) == (10, 2)
    assert render_to_string(field.pin(False), 8, 2).splitlines() == ["name", "▁▁▁▁▁▁▁▁"]
    assert render(Input("", look="underline").pin(False), 8, 2).styles[8][0] == fg("$border")
    assert render(Input("", look="underline").pin(True), 8, 2).styles[8][0] == fg("$primary")


def test_filled_paints_the_whole_line_on_surface():
    buf = render(Input("x", look="filled").pin(False), 8, 1)
    assert Input("x", look="filled").measure(8) == (8, 1)
    assert all(buf.styles[i][1] == Style(bg="$surface").cell[1] for i in range(8))


def test_an_unknown_look_is_refused():
    with pytest.raises(ValueError, match="look"):
        Input("", look="fancy")  # ty: ignore[invalid-argument-type]


class Screen(Model):
    cmd: Field = Field()
    name: Field = Field()
    note: Field = Field()


def view(m: Screen):
    return Col(Input(m.cmd, look="box", label="Shell", placeholder="command"),
               Input(m.name, look="underline", placeholder="name"),
               Input(m.note, look="filled", placeholder="note"))


def test_each_look_types_and_takes_the_focus_through_the_app():
    t = Tester(App(Screen(), view), (24, 7))
    t.type("ls")
    assert t.model.cmd.value == "ls" and t.screen().splitlines()[1].startswith("│ ls")
    t.press("tab").type("ada").press("tab").type("hi")
    assert (t.model.name.value, t.model.note.value) == ("ada", "hi")
    assert_snapshot(App(Screen(), view), 24, 7, SNAPSHOTS / "input_looks.txt")


@pytest.mark.parametrize("look", ["plain", "underline", "filled"])
def test_the_label_leads_the_text_in_the_looks_without_a_border(look):
    field = Input("ls", look=look, label="Shell").pin(False)
    assert render_to_string(field, 12, LOOK_ROWS[look]).splitlines()[0] == "Shell ls"
    assert render(field, 12, 1).styles[0][0] == Style(fg="$muted").cell[0]
    assert render(field, 12, 1).styles[6][0] != Style(fg="$muted").cell[0]


def test_the_label_comes_before_the_prefix():
    field = Input("5", label="Price", prefix="$").pin(False)
    assert render_to_string(field, 14, 1) == "Price $5"
