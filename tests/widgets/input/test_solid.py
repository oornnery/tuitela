"""`solid=True`: a Button, the marks of a Checkbox and of a RadioGroup, and the active tab drawn as blocks of color."""

from tuitela import App, Button, Checkbox, Model, RadioGroup, Row, Style, Tabs, blend, render
from tuitela.testing import Tester


def colors(buf, y: int, start: int, end: int) -> set:
    return {buf.styles[y * buf.w + x] for x in range(start, end)}


def test_a_button_keeps_its_brackets_unless_it_is_solid():
    plain = render(Row(Button("Save", variant="success").pin(False)), 20, 1)
    solid = render(Row(Button("Save", variant="success", solid=True).pin(False)), 20, 1)
    assert plain.lines()[0] == "[ Save ]" and solid.lines()[0] == "  Save"
    width = Button("Save", solid=True).measure(20)[0]
    assert width == Button("Save").measure(20)[0]  # the same room: a row of buttons does not move
    assert colors(solid, 0, 0, width) == {Style(fg="$bg", bg="$success").cell}
    assert plain.styles[2] == Style(fg="$success").cell  # plain: the label in the variant color, no fill


def test_the_focused_plain_button_is_the_only_one_filled():
    focused = render(Row(Button("Save").pin(True)), 20, 1)
    assert focused.lines()[0] == "  Save" and focused.styles[0] == Style(fg="$bg", bg="$primary", bold=True).cell
    danger = render(Row(Button("Delete", variant="error").pin(True)), 20, 1)
    assert danger.styles[0] == Style(fg="$bg", bg="$error", bold=True).cell


def test_a_solid_default_button_rests_on_the_border_color():
    buf = render(Row(Button("Cancel", solid=True).pin(False)), 20, 1)
    width = Button("Cancel", solid=True).measure(20)[0]
    assert colors(buf, 0, 0, width) == {Style(fg="$fg", bg="$border").cell}


def test_the_focused_solid_button_is_lighter_bold_and_underlined():
    rest = render(Row(Button("Save", variant="error", solid=True).pin(False)), 20, 1).styles[2]
    focused = render(Row(Button("Save", variant="error", solid=True).pin(True)), 20, 1).styles[2]
    lit = blend("$error", "$fg", 0.5)
    assert focused != rest and focused == Style(fg="$bg", bg=lit, bold=True, underline=True).cell
    default = render(Row(Button("Save", solid=True).pin(True)), 20, 1).styles[2]
    assert default == Style(fg="$fg", bg=blend("$border", "$fg", 0.5), bold=True, underline=True).cell


def test_a_solid_button_fills_the_width_it_is_given():
    buf = render(Row(Button("Go", variant="primary", solid=True, width=12).pin(False)), 20, 1)
    assert colors(buf, 0, 0, 12) == {Style(fg="$bg", bg="$primary").cell} and buf.lines()[0] == "     Go"


class Form(Model):
    saved: int = 0
    agree: bool = False
    size: str = "small"
    tab: int = 0


def save(m: Form) -> Form:
    return m.set(saved=m.saved + 1)


def set_agree(m: Form, on: bool) -> Form:
    return m.set(agree=on)


def set_size(m: Form, size: str) -> Form:
    return m.set(size=size)


def set_tab(m: Form, tab: int) -> Form:
    return m.set(tab=tab)


def form_view(m: Form):
    yield Tabs(("One", "Two"), m.tab, on_change=set_tab, solid=True, key="tabs")
    with Row(gap=1):
        yield Button("Cancel", solid=True, key="cancel")
        yield Button("Save", on_click=save, variant="primary", solid=True, key="save")
    yield Checkbox(m.agree, "agree", on_change=set_agree, solid=True, key="agree")
    yield RadioGroup(("small", "large"), m.size, on_change=set_size, solid=True, key="size")


def test_solid_widgets_take_keys_and_clicks_like_the_plain_ones():
    t = Tester(App(Form(), form_view), (40, 8))
    t.click("save")
    assert t.model.saved == 1
    t.click("agree")
    assert t.model.agree
    t.press("tab", "down")
    assert t.model.size == "large"
    t.click("tabs").press("right")
    assert t.model.tab == 1


def test_a_solid_checkbox_is_a_filled_box():
    on = render(Checkbox(True, "agree", solid=True).pin(False), 20, 1)
    off = render(Checkbox(False, "agree", solid=True).pin(False), 20, 1)
    assert on.lines()[0] == " ✓  agree" and off.lines()[0] == "    agree"  # no [ ]: the box is the color
    assert colors(on, 0, 0, 3) == {Style(fg="$bg", bg="$success", bold=True).cell}
    assert colors(off, 0, 0, 3) == {Style(fg="$muted", bg="$border").cell}
    assert Checkbox(True, "agree", solid=True).measure(20) == Checkbox(True, "agree").measure(20)


def test_a_solid_radio_group_fills_the_mark_of_each_option():
    buf = render(RadioGroup(["cash", "card"], 1, solid=True, id="pay").pin(False), 20, 2)
    assert buf.lines() == ["    cash", " ●  card"]
    assert colors(buf, 1, 0, 3) == {Style(fg="$bg", bg="$primary", bold=True).cell}
    assert colors(buf, 0, 0, 3) == {Style(bg="$border").cell}
    assert buf.target_at(1, 1) == ("pay", 1)


def test_solid_tabs_fill_the_active_tab():
    buf = render(Tabs(["one", "two"], 1, solid=True, id="tabs"), 30, 2)
    assert buf.lines()[0].split() == ["one", "two"]
    assert colors(buf, 0, 6, 11) == {Style(fg="$bg", bg="$primary", bold=True).cell}  # " two "
    assert buf.styles[1] == Style(fg="$muted").cell
    assert buf.target_at(7, 0) == ("tabs", 1)
