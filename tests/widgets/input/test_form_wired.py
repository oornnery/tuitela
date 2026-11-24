"""Form wired by the App: `Form(m.signup, on_submit=send)`, one widget in the App's focus; FormField lights up
on its own."""

from tuitela import App, Click, Field, Input, Model, Update, col
from tuitela.testing import Tester
from tuitela.widgets.input.form import Form, FormField, FormItem, FormState


def email_error(value: str) -> str | None:
    return None if "@" in value else "invalid e-mail"


SIGNUP = FormState((
    FormItem("email", "E-mail", required=True, validate=email_error),
    FormItem("plan", "Plan", "choice", options=("free", "pro")),
    FormItem("terms", "I accept the terms", "check", required=True),
))


class Screen(Model):
    signup: FormState = SIGNUP
    note: Field = Field()
    sent: tuple = ()


def send(m: Screen, values: dict) -> Screen:
    return m.set(signup=m.signup.reset(), sent=(*m.sent, values))


def view(m: Screen):
    return col(Form(m.signup, on_submit=send), Input(m.note))


def app() -> Tester:
    return Tester(App(Screen(), Update(), view), (50, 24))


def test_a_valid_submit_calls_on_submit_with_the_values():
    t = app().type("ana@x.io").press("tab", "down", "tab", " ", "ctrl+s")
    assert t.model.sent == ({"email": "ana@x.io", "plan": "pro", "terms": True},)
    assert t.model.signup.values["email"] == ""  # send reset it


def test_an_invalid_submit_shows_the_errors_and_calls_nothing():
    t = app().press("ctrl+s")
    assert t.model.sent == () and "required" in t.screen() and t.model.signup.current.name == "email"


def test_tab_walks_the_fields_then_leaves_the_form_and_shift_tab_comes_back():
    t = app().press("tab", "tab", "tab")
    assert t.model.signup.current is None and t.focus == ("signup",)  # on the button
    t.press("tab")
    assert t.focus == ("note",)
    t.press("shift+tab")
    assert t.focus == ("signup",) and t.model.signup.current is None
    t.press("shift+tab", "shift+tab", "shift+tab", "shift+tab")  # back to the first field, then out
    assert t.focus == ("note",)


def click_text(t: Tester, text: str) -> Tester:
    for y, line in enumerate(t.screen().split("\n")):
        if text in line:
            return t.send(Click(line.index(text), y))
    raise AssertionError(f"{text!r} is not on screen")


def test_clicks_change_an_option_toggle_a_check_and_submit():
    t = app().type("ana@x.io")
    click_text(t, "( ) pro")
    assert t.model.signup.values["plan"] == "pro" and t.model.signup.current.name == "plan"
    click_text(t, "[ ] I accept")
    click_text(t, "Submit")
    assert t.model.sent == ({"email": "ana@x.io", "plan": "pro", "terms": True},)


class Two(Model):
    name: Field = Field()
    mail: Field = Field()


def two_view(m: Two):
    return col(FormField("Name", Input(m.name)), FormField("Mail", Input(m.mail)))


def test_form_field_lights_up_when_its_widget_has_the_focus():
    t = Tester(App(Two(), Update(), two_view), (30, 8))
    buf = t.app._last
    first, second = buf.styles[buf.w * 1], buf.styles[buf.w * 5]  # top-left corner of each box
    assert first != second
    t.press("tab")
    buf = t.app._last
    assert buf.styles[buf.w * 1] == second and buf.styles[buf.w * 5] == first
