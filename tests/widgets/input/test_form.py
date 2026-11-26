"""Declarative Form: FormState built from FormItems, keys, clicks, validation and submit."""

import pytest

from tuitela import App, Click, Key, Model, Paste, Update, render_to_string
from tuitela.demo.pages.input.declarative import PAGE
from tuitela.testing import Tester
from tuitela.widgets.input.form import Form, FormItem, FormState


def email_error(value: str) -> str | None:
    return None if "@" in value else "invalid e-mail"


def signup() -> FormState:
    return FormState((
        FormItem("email", "E-mail", required=True, validate=email_error, placeholder="you@example.com"),
        FormItem("bio", "Bio", "textarea", max_length=40),
        FormItem("plan", "Plan", "choice", options=("free", "pro", "team")),
        FormItem("seats", "Seats", "number", minimum=1, maximum=10),
        FormItem("news", "Newsletter", "switch", value=True),
        FormItem("terms", "I accept the terms", "check", required=True),
    ))


class Screen(Model):
    form: FormState = signup()
    sent: tuple = ()


def send(m: Screen, values: dict) -> Screen:
    return m.set(form=m.form.reset(), sent=(*m.sent, values))


def app(size=(60, 48)) -> Tester:
    return Tester(App(Screen(), Update(), lambda m: Form(m.form, on_submit=send, id="signup")), size)


def test_items_validate_their_options():
    with pytest.raises(ValueError, match="unknown form item kind"):
        FormItem("x", "X", "date")  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError, match="needs options"):
        FormItem("x", "X", "choice")
    with pytest.raises(ValueError, match="maximum"):
        FormItem("x", "X", "number", minimum=5, maximum=5)
    with pytest.raises(ValueError, match="unique names"):
        FormState((FormItem("a", "A"), FormItem("a", "B")))


def test_initial_values_and_errors():
    form = signup()
    assert form.values == {"email": "", "bio": "", "plan": "free", "seats": 1, "news": True, "terms": False}
    assert form.errors == {"email": "required", "terms": "required"} and not form.valid
    assert form.shown_error("email") is None  # nothing touched yet


def test_renders_labels_inputs_and_button():
    out = render_to_string(Form(signup()), 60, 48)
    for text in ("E-mail *", "you@example.com", "Bio", "0/40", "(●) free", "( ) pro", "Seats", "━━● Newsletter",
                 "[ ] I accept the terms", "Submit"):
        assert text in out
    assert "required" not in out


def test_typing_and_tab_order_with_errors_after_leaving_a_field():
    t = app()
    t.type("ana")
    assert t.model.form.values["email"] == "ana" and "invalid e-mail" not in t.screen()
    t.press("tab")
    assert t.model.form.current.name == "bio" and "✗ invalid e-mail" in t.screen()
    t.type("hi").press("enter").type("there")
    assert t.model.form.values["bio"] == "hi\nthere"  # enter is a new line in a textarea
    t.press("tab", "shift+tab", "shift+tab")
    assert t.model.form.current.name == "email"


def test_arrows_move_fields_and_change_choice_and_number():
    t = app()
    t.press("down", "tab")  # down leaves the single-line text; tab leaves the textarea
    assert t.model.form.current.name == "plan"
    t.press("right", "right")
    assert t.model.form.values["plan"] == "team"
    t.press("down", "right", "right", "end")
    assert t.model.form.values["seats"] == 10
    t.press("up", "left")
    assert t.model.form.values["plan"] == "pro"


def test_space_toggles_and_enter_on_the_last_field_submits():
    t = app()
    t.type("ana@example.com").press("tab", "tab", "tab", "tab")
    assert t.model.form.current.name == "news"
    t.press(" ")
    assert t.model.form.values["news"] is False
    t.press("tab", " ", "enter")
    assert t.model.sent == ({"email": "ana@example.com", "bio": "", "plan": "free", "seats": 1, "news": False,
                             "terms": True},)
    assert t.model.form.values["email"] == ""  # the app reset the form


def test_invalid_submit_shows_every_error_and_focuses_the_first():
    t = app()
    t.press("tab", "tab", "ctrl+s")
    assert t.model.sent == () and t.model.form.tried
    assert t.model.form.current.name == "email"
    screen = t.screen()
    assert "✗ required" in screen and screen.count("required") >= 2


def test_submits_only_for_submit_messages():
    form = signup()
    ready = form.set(inputs=(form.inputs[0].set_text("a@b.c"), *form.inputs[1:5], True))
    assert ready.valid and ready.submits(Key("ctrl+s"))
    assert not ready.submits(Key("x")) and not ready.submits(Paste("x"))
    assert ready.submits(Click(0, 0, target=("signup", "submit")), "signup")
    assert not ready.submits(Click(0, 0, target=("other", "submit")), "signup")
    assert not form.valid


def test_clicks_focus_fields_pick_options_toggle_and_submit():
    t = app()
    t.click(("signup", "terms"))
    assert t.model.form.values["terms"] is True and t.model.form.current.name == "terms"
    t.click((("signup", "plan"), 1))
    assert t.model.form.values["plan"] == "pro"
    t.click(("signup", "email")).type("x@y.z")
    t.click(("signup", "submit"))
    assert t.model.sent and t.model.sent[0]["email"] == "x@y.z" and t.model.sent[0]["plan"] == "pro"


def test_paste_goes_to_the_focused_text_and_foreign_messages_are_ignored():
    form = signup()
    assert form.handles(Paste("a@b.c"))
    assert form.handle(Paste("a@b.c")).values["email"] == "a@b.c"
    on_plan = form.go(2)
    assert not on_plan.handles(Paste("x")) and not on_plan.handles(Key("x"))
    assert not form.handles(Click(0, 0, target="elsewhere")) and not form.handles(object())


def test_max_length_and_allowed_filter_typing():
    form = FormState((FormItem("zip", "Postal code", allowed=r"[0-9]", max_length=3),))
    for ch in "1a234":
        form = form.handle(Key(ch))
    assert form.values == {"zip": "123"}
    assert "3/3" in render_to_string(Form(form), 30, 6)


def test_password_hides_the_text():
    form = FormState((FormItem("pw", "Password", password=True, value="secret"),))
    out = render_to_string(Form(form), 30, 6)
    assert "••••••" in out and "secret" not in out


# ---------------------------------------------------------------- demo page (not registered in the gallery)


def demo_app() -> Tester:
    return Tester(App(PAGE.state, PAGE.update, PAGE.view), (112, 34))


def test_demo_form_validates_and_shows_the_submitted_values():
    t = demo_app()
    t.press("ctrl+s")
    assert "✗ required" in t.screen() and not t.model.sent
    t.type("Ada").press("tab").type("ada@example.com").press("enter", "right", "tab", " ", "tab", " ", "enter")
    assert t.model.sent == "name=Ada, email=ada@example.com, plan=pro, extras=backups, terms=True"
    assert "sent: name=Ada" in t.screen() and t.model.form.values["name"] == ""


def test_choice_options_are_reachable_with_the_arrow_keys_alone():
    plan = FormItem("plan", "Plan", "choice", options=("free", "pro", "team"))
    form = FormState((FormItem("email", "E-mail"), plan, FormItem("terms", "Terms", "check")))
    form = form.handle(Key("down"))  # onto the choice
    assert getattr(form.current, "name", None) == "plan" and form.values["plan"] == "free"
    form = form.handle(Key("down")).handle(Key("down"))
    assert getattr(form.current, "name", None) == "plan" and form.values["plan"] == "team"  # ↓ walks the options first
    form = form.handle(Key(" "))
    assert form.values["plan"] == "free"  # space goes to the next one, wrapping
    assert getattr(form.handle(Key("up")).current, "name", None) == "email"  # at the first option ↑ leaves the field
    form = form.handle(Key("down")).handle(Key("down")).handle(Key("down"))
    # at the last option ↓ leaves it
    assert getattr(form.current, "name", None) == "terms" and form.values["plan"] == "team"
