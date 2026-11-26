"""Widget options shared by every widget: `focusable=`, an internal `pin()`; `Col`/`Row` skip None; a TextArea
edits as multiline over any Field; `toast(...)` is the `Toast` the App shows."""

from tuitela import (
    App,
    Button,
    Col,
    Field,
    Input,
    Model,
    Row,
    Tabs,
    Text,
    TextArea,
    Toast,
    Update,
    fx,
    render_to_string,
)
from tuitela.testing import Tester


class Form(Model):
    name: Field = Field()
    notes: Field = Field()
    tab: int = 0


def set_tab(m: Form, i: int) -> Form:
    return m.set(tab=i)


def tabbed(m: Form):
    return Col(Tabs(("one", "two"), m.tab, on_change=set_tab, focusable=False, id="tabs"), Input(m.name),
               TextArea(m.notes, height=3))


def test_focusable_false_takes_clicks_but_never_the_focus():
    t = Tester(App(Form(), Update(), tabbed), (30, 8))
    assert t.focus == ("name",)
    t.click(("tabs", 1))
    assert t.model.tab == 1 and t.focus == ("name",)
    t.press("tab")
    assert t.focus == ("notes",)


def test_a_text_area_edits_as_multiline_and_keeps_tab():
    t = Tester(App(Form(), Update(), tabbed), (30, 8)).press("tab")
    t.type("a").press("enter").type("b").press("tab")
    assert t.model.notes.value == "a\nb    " and t.focus == ("notes",)


def test_pin_fixes_the_look_and_unwires_the_widget():
    button = Button("ok", on_click=set_tab).pin(True)
    assert button.focused and not button.wired()
    assert Button("ok", on_click=set_tab).wired()


def test_col_and_row_skip_none():
    assert render_to_string(Col(Text("a"), None, Text("b")), 5, 3) == "a\nb"
    assert render_to_string(Row(None, Text("x")), 5, 1) == "x"


def save(m: Form):
    return m, fx.toast("saved", "success", "Notes")


def plain(m: Form):
    return Text("notes")


def test_toast_is_the_record_the_app_shows():
    assert fx.toast("saved", "success") == Toast("saved", "success")
    update = Update()
    update.key("s")(save)
    t = Tester(App(Form(), update, plain), (40, 8)).press("s")
    assert t.toasts == ["saved"] and t.app._toasts[0].id == 1
