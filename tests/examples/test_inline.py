"""The inline examples (`examples/inline/`): each one answers, cancels and draws its final line."""

import pytest
from inline import checklist, choose, confirm, masked, password, progress, spinner, table, text
from inline.__main__ import EXAMPLES, main

from tuitela import App, ListState, Update
from tuitela.testing import Tester


def inline(model, update, view, script, **options):
    """Run an inline example headless through the real event loop and return its final model."""
    return App(model, update, view, inline=True, background=False, **options).run(
        autopilot=script, headless=True, size=(70, 12))


def driver(model, update, view) -> Tester:
    return Tester(App(model, update, view), (70, 12))


def waiting_for(shown: str):
    async def script(pilot):
        await pilot.wait_for(shown)

    return script


def test_confirm_keys_buttons_and_tab():
    async def answer_no(pilot):
        assert "Install?" in pilot.screen()
        await pilot.press("right", "enter")

    async def tab_to_no_and_back(pilot):
        await pilot.press("tab", "shift+tab", "enter")

    assert inline(confirm.Confirm(question="Install?"), confirm.update, confirm.view, answer_no).answer is False
    assert inline(confirm.Confirm(question="Install?"), confirm.update, confirm.view, tab_to_no_and_back).answer
    t = driver(confirm.Confirm(question="Sure?"), confirm.update, confirm.view)
    t.press("y")
    assert not t.running and t.model.answer and "Sure? yes" in t.screen()


def test_choose_and_checklist():
    async def pick_third(pilot):
        await pilot.press("down", "down", "enter")

    picked = inline(choose.Choose(question="Theme", options=("a", "b", "c")), choose.update, choose.view, pick_third)
    assert picked.chosen == "c"
    t = driver(checklist.Checklist(question="Extras?", marks=ListState(("docs", "tests", "chat"))), checklist.update,
               checklist.view)
    t.press(" ", "down", "down", " ")
    assert "2 of 3" in t.screen()
    t.press("enter")
    assert not t.running and t.model.chosen == ("docs", "chat") and "docs, chat" in t.screen()


def test_text_is_validated_before_it_is_accepted():
    t = driver(text.Ask(question="Name?"), Update(), text.view)
    t.type("9x").press("enter")
    assert t.running and "lowercase letters" in t.screen()
    t.press("backspace", "backspace").type("my-app")
    assert t.model.error == ""
    t.press("enter")
    assert not t.running and t.model.answer == "my-app"


def test_masked_date_and_phone():
    t = driver(masked.Contact(), Update(), masked.view)
    t.type("31023000").press("enter")  # the 31st of February
    assert t.model.born.value == "31/02/3000" and t.focus == ("phone",)
    t.type("5551234567").press("enter")
    assert t.running and "not a real date" in t.screen() and t.focus == ("born",)
    t.press(*["backspace"] * 10).type("01022000").press("tab", "enter")
    assert not t.running and t.model.phone.value == "(555) 123-4567" and "01/02/2000" in t.screen()


def test_password_is_never_drawn():
    t = driver(password.Secret(), Update(), password.view)
    t.type("short").press("enter")
    assert t.running and "at least 8" in t.screen() and "short" not in t.screen().replace("too short", "")
    t.type("Er!9xyz")
    assert "strong" in t.screen()
    t.press("enter")
    assert not t.running and "Er!9" not in t.screen() and "•" * 8 in t.screen()
    assert password.strength("abcdefgh") == "weak"


def test_progress_spinner_and_table(monkeypatch):
    job = inline(progress.Job(), Update(), progress.view, waiting_for("done"), init=progress.fetch())
    assert job.result == f"{progress.STEPS} files" and job.done == 1.0
    monkeypatch.setattr(spinner, "BUILD_SECONDS", 0.05)
    build = inline(spinner.Build(), Update(), spinner.view, waiting_for("built"), init=spinner.start())
    assert build.result.endswith(".tar.gz")
    t = driver(table.Pick(), table.update, table.view)
    t.press("down", "enter")
    assert not t.running and t.model.chosen[0] == "eu-west" and "eu-west" in t.screen()


def test_main_runs_the_named_examples_and_refuses_unknown_ones(monkeypatch, capsys):
    ran = []

    def fake() -> None:
        ran.append("confirm")

    monkeypatch.setitem(EXAMPLES, "confirm", fake)
    assert main(["nope"]) == 2 and "unknown example" in capsys.readouterr().err
    assert main(["confirm"]) == 0 and ran == ["confirm"]
    assert list(EXAMPLES) == ["confirm", "choose", "checklist", "text", "masked", "password", "progress",
                              "spinner", "table"]


@pytest.mark.parametrize(("module", "model"), [(confirm, confirm.Confirm), (choose, choose.Choose),
                                               (checklist, checklist.Checklist), (table, table.Pick)])
def test_escape_cancels(module, model):
    for key in ("esc", "q", "ctrl+c"):
        t = driver(model(), module.update, module.view)
        t.press(key)
        assert not t.running
        if module is not confirm:  # leaving a yes/no question is a no
            assert "cancelled" in t.screen() and len(t.screen().strip().splitlines()) == 1  # what stays: one line


@pytest.mark.parametrize(("module", "model"), [(text, text.Ask), (masked, masked.Contact),
                                               (password, password.Secret)])
def test_leaving_a_field_keeps_one_line_and_not_what_was_typed(module, model):
    for key in ("esc", "ctrl+c"):
        t = driver(model(), module.update, module.view)
        t.type("12").press(key)
        assert not t.running and "cancelled" in t.screen() and len(t.screen().strip().splitlines()) == 1
        assert "12" not in t.screen() and "•" not in t.screen()
