"""Second looks of the base widgets: `solid=True` (blocks of color), the library-wide default `set_solid`, a Rule
with its title in the middle or at the right, and the dashed and dotted borders."""

import pytest

from tuitela import (
    App,
    Box,
    Button,
    Footer,
    Header,
    Model,
    Row,
    Rule,
    Slider,
    Stepper,
    Style,
    Switch,
    Text,
    Update,
    confirm,
    default_solid,
    render,
    render_to_string,
    set_solid,
)
from tuitela.testing import Tester


@pytest.fixture
def solid_default():
    set_solid(True)
    yield
    set_solid(False)


def cells(buf, start: int, end: int, y: int = 0) -> set:
    return {buf.styles[y * buf.w + x] for x in range(start, end)}


def test_a_solid_switch_is_a_block_that_says_on_or_off():
    on = render(Switch(True, "sound", solid=True).pin(False), 20, 1)
    off = render(Switch(False, "sound", solid=True).pin(False), 20, 1)
    assert on.lines()[0] == " ON  sound" and off.lines()[0] == " OFF sound"
    assert cells(on, 0, 4) == {Style(fg="$bg", bg="$success", bold=True).cell}
    assert cells(off, 0, 4) == {Style(fg="$fg", bg="$border").cell}
    assert render_to_string(Switch(True, "sound").pin(False), 20, 1) == "━━● sound"  # the plain one stays


def test_a_solid_slider_is_a_filled_bar_with_no_knob():
    line = render_to_string(Slider(50, label=False, solid=True, width=10).pin(False), 10, 1)
    assert line == "█████░░░░░"
    assert "●" in render_to_string(Slider(50, label=False, width=10).pin(False), 10, 1)


def go_to(m: Model, _step: int) -> Model:
    return m


def test_a_solid_stepper_draws_each_step_as_a_block():
    buf = render(Stepper(("Account", "Profile", "Review"), 1, solid=True, on_change=go_to, id="steps"), 50, 1)
    assert buf.lines()[0] == " ✓ Account   ● Profile   ○ Review"
    assert buf.styles[1] == Style(fg="$bg", bg="$success").cell  # done
    assert buf.styles[13] == Style(fg="$bg", bg="$primary", bold=True).cell  # current
    assert buf.styles[25] == Style(fg="$fg", bg="$border").cell  # still to come
    assert buf.target_at(13, 0) == ("steps", 1) and buf.target_at(25, 0) == ("steps", 2)


def test_a_solid_header_and_footer_are_bars_with_the_title_as_a_block():
    head = render(Header("app", "3 tasks", right="v1.2", solid=True), 40, 1)
    assert head.lines()[0].startswith(" app  · 3 tasks") and head.lines()[0].endswith("v1.2")
    assert cells(head, 0, 5) == {Style(fg="$bg", bg="$primary", bold=True).cell}
    assert head.styles[20][1] == Style(bg="$surface").cell[1]  # the bar goes from edge to edge
    foot = render(Footer((("q", "quit"),), "v1", solid=True), 40, 1)
    assert foot.styles[20][1] == Style(bg="$surface").cell[1] and "q quit" in foot.lines()[0]
    assert render(Header("app"), 40, 1).styles[20][1] is None  # plain: no bar


def test_set_solid_is_the_default_for_every_widget_that_has_the_look(solid_default):
    assert default_solid()
    assert render_to_string(Row(Button("Save").pin(False)), 20, 1) == "  Save"
    assert render_to_string(Switch(True).pin(False), 20, 1) == " ON"
    assert render_to_string(Row(Button("Save", solid=False).pin(False)), 20, 1) == "[ Save ]"  # said per widget


class Notes(Model):
    asked: int = 0


def ask(m: Notes):
    return m.set(asked=m.asked + 1), confirm("Delete?")


def notes_view(m: Notes):
    return Text(f"asked {m.asked}")


def test_set_solid_reaches_the_buttons_of_a_dialog_and_redraws_the_screen(solid_default):
    t = Tester(App(Notes(), Update.from_keys({"c": ask}), notes_view), (40, 10))
    t.press("c")
    assert "[" not in t.screen() and "Cancel" in t.screen()
    set_solid(False)
    t.resize(40, 10)
    assert "[" in t.screen() and "]" in t.screen()  # the default changed: a new frame, with brackets


def test_a_rule_puts_its_title_where_align_says():
    assert render_to_string(Rule("part", align="center"), 20, 1) == "─────── part ───────"
    assert render_to_string(Rule("part", align="right"), 20, 1) == "──────────── part ──"
    assert render_to_string(Rule("part"), 20, 1) == "── part ────────────"
    with pytest.raises(ValueError):
        Rule("part", align="middle")


def test_dashed_and_dotted_borders():
    assert render_to_string(Box(Text("x"), border="dashed"), 5, 3).splitlines() == ["┌╌╌╌┐", "╎x  ╎", "└╌╌╌┘"]
    assert render_to_string(Box(Text("x"), border="dotted"), 5, 3).splitlines() == ["┌┈┈┈┐", "┊x  ┊", "└┈┈┈┘"]
