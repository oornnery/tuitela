"""Quitting: `keys=AppKeys(quit=...)` and `confirm_quit=fn(model) -> question | None`."""

from __future__ import annotations

from tuitela import App, AppKeys, Col, Footer, Model, Quit, Text, Update, fx
from tuitela.testing import Tester


class Clock(Model):
    running: bool = False
    stopped: int = 0


def question(m: Clock) -> str | None:
    return "The clock is running. Quit anyway?" if m.running else None


def view(m: Clock):
    return Col(Text("running" if m.running else "idle"), Footer())


def app(update: Update | None = None, **options) -> Tester:
    return Tester(App(Clock(), update or Update(), view, confirm_quit=question, **options), (60, 12))


def test_a_quit_key_quits_at_once_when_the_model_has_no_question():
    assert not app().press("q").running
    assert not app().press("ctrl+c").running


def test_a_quit_key_asks_the_models_question_first():
    t = app()
    t.app.model = t.model.set(running=True)
    t.press("q")
    assert t.running and "The clock is running. Quit anyway?" in t.screen()
    t.press("esc")
    assert t.running and t.dialog is None
    t.press("ctrl+c", "q")  # the quit keys answer yes in the question
    assert not t.running


def test_quit_and_raise_quit_ask_first_while_quit_with_a_model_ends_at_once():
    update = Update()
    update.key("x")(fx.quit)
    update.key("z")(stop_now)
    t = app(update)
    t.app.model = t.model.set(running=True)
    t.press("x")
    assert t.running and t.dialog is not None
    t.press("y")
    assert not t.running
    t = app(update)
    t.app.model = t.model.set(running=True)
    assert not t.press("z").running and t.model.stopped == 1


def stop_now(m: Clock):
    raise Quit(m.set(stopped=1))


def test_an_active_shortcut_takes_a_quit_key_before_the_app():
    update = Update()
    update.key("ctrl+c", when="running")(stop)
    t = app(update)
    t.app.model = t.model.set(running=True)
    t.press("ctrl+c")
    assert t.running and t.model == Clock(stopped=1)
    assert not t.press("ctrl+c").running  # not running: the app quits


def stop(m: Clock) -> Clock:
    return m.set(running=False, stopped=m.stopped + 1)


def test_catch_all_handlers_do_not_trap_the_quit_keys():
    update = Update()
    update.fallback(stop)
    assert not app(update).press("ctrl+c").running


def test_quit_keys_choose_the_keys_and_the_footer_shows_the_first():
    t = app(keys=AppKeys(quit=("ctrl+q",)))
    assert "ctrl+q quit" in t.screen()
    assert t.press("q", "ctrl+c").running
    assert not t.press("ctrl+q").running
    t = app(keys=AppKeys(quit=()))
    assert "quit" not in t.screen() and t.press("q", "ctrl+c").running


def test_a_dialog_on_yes_quit_asks_the_model_question_too():
    update = Update()
    update.key("d")(ask_done)
    t = app(update)
    assert not t.press("d", "y").running  # no question for an idle clock: quits


def ask_done(m: Clock):
    return m, fx.confirm("Done?", on_yes=fx.quit)


def test_quit_as_a_cmd_keeps_the_model_then_asks():
    update = Update()
    update.key("x")(count_and_quit)
    t = app(update)
    t.app.model = t.model.set(running=True)
    t.press("x")
    assert t.running and t.model.stopped == 1 and "Quit anyway?" in t.screen()
    t.press("esc", "x")
    assert t.model.stopped == 2
    t.press("y")
    assert not t.running


def count_and_quit(m: Clock):
    return m.set(stopped=m.stopped + 1), fx.quit


def choose_question(m: Clock):
    return fx.choose("Stop it?", ["Quit", "Cancel"], title="Quit", on_pick=picked) if m.running else None


def picked(m: Clock, choice: str):
    if choice == "Quit":
        raise Quit(m.set(stopped=1))
    return m


def test_the_question_can_be_a_dialog_with_its_own_choices():
    t = Tester(App(Clock(running=True), Update(), view, confirm_quit=choose_question), (60, 12))
    t.press("q")
    assert t.running and "Stop it?" in t.screen()
    t.press("esc")
    assert t.running and t.dialog is None
    t.press("q").click(("option", 1))  # cancel
    assert t.running
    t.press("q").click(("option", 0))
    assert not t.running and t.model.stopped == 1
