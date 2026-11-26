"""Form: a multi-select field (FormItem kind="multi") and a form in steps (FormItem page=...)."""

from pathlib import Path

import pytest

from tuitela import App, Model, Update, render_to_string
from tuitela.testing import Tester, assert_snapshot
from tuitela.widgets.input.form import Form, FormItem, FormState

SNAPSHOTS = Path(__file__).parents[2] / "snapshots"
EXTRAS = ("backups", "support", "domain")


class Screen(Model):
    form: FormState
    sent: tuple = ()


def send(m: Screen, values: dict) -> Screen:
    return m.set(sent=(*m.sent, values))


def view(m: Screen):
    return Form(m.form, on_submit=send, id="f")


def run(form: FormState, size=(50, 30)) -> Tester:
    return Tester(App(Screen(form), Update(), view), size)


# ---------------------------------------------------------------- multi


def extras(**kwargs) -> FormState:
    return FormState((FormItem("extras", "Extras", "multi", options=EXTRAS, **kwargs), FormItem("name", "Name")))


def test_a_multi_field_starts_with_its_value_and_draws_a_checkbox_per_option():
    form = extras(value=("support",))
    assert form.values["extras"] == ("support",)
    out = render_to_string(Form(form), 40, 12)
    assert "[ ] backups" in out and "[✓] support" in out and "[ ] domain" in out
    with pytest.raises(ValueError, match="needs options"):
        FormItem("x", "X", "multi")


def test_space_checks_the_marked_option_and_the_arrows_walk_the_options():
    t = run(extras())
    t.press(" ", "down", " ")
    assert t.model.form.values["extras"] == ("backups", "support")
    t.press(" ")
    assert t.model.form.values["extras"] == ("backups",)
    t.press("down", "down")  # past the last option: the next field
    assert t.model.form.current.name == "name"
    t.press("up")
    assert t.model.form.current.name == "extras"


def test_a_click_on_an_option_checks_it():
    t = run(extras())
    t.click((("f", "extras"), 2))
    assert t.model.form.values["extras"] == ("domain",)


def test_a_multi_field_validates_how_many_are_chosen():
    assert extras(required=True).errors == {"extras": "required"}
    assert extras(minimum=2, value=("backups",)).errors == {"extras": "choose at least 2"}
    assert extras(maximum=1, value=EXTRAS[:2]).errors == {"extras": "choose at most 1"}
    assert extras(minimum=1, maximum=2, value=EXTRAS[:2]).valid


def test_the_values_of_a_multi_field_reach_on_submit():
    t = run(extras())
    t.press("down", " ", "ctrl+s")
    assert t.model.sent == ({"extras": ("support",), "name": ""},)


# ---------------------------------------------------------------- steps


def wizard() -> FormState:
    return FormState((
        FormItem("name", "Name", required=True, page="Account"),
        FormItem("email", "E-mail", page="Account"),
        FormItem("plan", "Plan", "choice", options=("free", "pro"), page="Plan"),
        FormItem("extras", "Extras", "multi", options=EXTRAS, required=True, page="Plan"),
    ), submit="Sign up")


def test_pages_are_named_by_the_items_and_kept_together():
    assert wizard().pages == ("Account", "Plan") and extras().pages == ()
    with pytest.raises(ValueError, match="every item"):
        FormState((FormItem("a", "A", page="One"), FormItem("b", "B")))
    with pytest.raises(ValueError, match="together"):
        FormState((FormItem("a", "A", page="One"), FormItem("b", "B", page="Two"), FormItem("c", "C", page="One")))
    with pytest.raises(ValueError, match="invalid form item name"):
        FormItem("back", "Back")


def test_the_first_step_shows_its_fields_the_stepper_and_next():
    out = render_to_string(Form(wizard()), 50, 20)
    assert "● Account" in out and "○ Plan" in out
    assert "Name" in out and "E-mail" in out and "Plan *" not in out and "(●) free" not in out
    assert "Next" in out and "Back" not in out and "Sign up" not in out


def test_next_validates_the_step_before_going_on():
    t = run(wizard())
    t.press("tab", "enter")  # enter on the last field of the step: next
    form = t.model.form
    assert form.page == 0 and form.current.name == "name" and form.shown_error("name") == "required"
    assert "✗ required" in t.screen() and not t.model.sent
    t.type("ada").press("tab", "tab", "enter")  # on Next
    assert t.model.form.page == 1 and t.model.form.current.name == "plan"
    screen = t.screen()
    assert "✓ Account" in screen and "Back" in screen and "Sign up" in screen and "Name" not in screen
    assert t.model.form.shown_error("extras") is None  # the next step starts clean


def test_back_returns_to_the_last_step_keeping_the_values():
    t = run(wizard())
    t.type("ada").press("tab", "enter")
    t.click(("f", "back"))
    assert t.model.form.page == 0 and t.model.form.values["name"] == "ada"
    assert "Name" in t.screen() and "Back" not in t.screen()


def test_the_tab_order_of_a_step_ends_on_back_then_the_main_button():
    t = run(wizard())
    t.type("ada").press("tab", "enter")
    names = []
    for _ in range(4):
        names.append(t.model.form.focus)
        t.press("tab")
    assert names == [2, 3, 5, 4]  # plan, extras, Back (len + 1), Sign up (len)
    t.press("shift+tab", "enter")  # enter on Back
    assert t.model.form.page == 0


def test_on_submit_is_called_only_at_the_end_with_every_value():
    t = run(wizard())
    t.type("ada").press("ctrl+s")  # ctrl+s on a step: next
    assert t.model.form.page == 1 and not t.model.sent
    t.press("ctrl+s")
    assert not t.model.sent and t.model.form.current.name == "extras"  # extras is required
    t.press(" ", "ctrl+s")
    assert t.model.sent == ({"name": "ada", "email": "", "plan": "free", "extras": ("backups",)},)


def test_a_wizard_snapshot():
    t = run(wizard(), (40, 20))
    t.type("ada").press("tab", "enter")
    assert_snapshot(t.app, 40, 20, SNAPSHOTS / "form_steps.txt")
