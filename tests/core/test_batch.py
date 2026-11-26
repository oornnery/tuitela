"""Messages read together (one terminal read): `Tester.batch` goes through the App's own batch handling."""

from tuitela import App, AppKeys, Col, Field, Input, Key, Model, Text, Update, fx
from tuitela.core.app import _Tick
from tuitela.render import node
from tuitela.testing import Tester


class Base(Model):
    closed: tuple = ()


class Child(Model):
    pass


def closed(m: Base, value) -> Base:
    return m.set(closed=(*m.closed, value))


def close(m: Child):
    return m, fx.pop("x")


def opened(m: Base):
    child = Update()
    child.key("esc")(close)
    return m, fx.push(Child(), lambda m: Text("child"), child, on_close=closed)


def screens() -> Tester:
    base = Update()
    base.key("o")(opened)
    return Tester(App(Base(), base, lambda m: Text("base")), (20, 3))


def test_two_escs_read_together_close_one_screen():
    t = screens().press("o")
    t.batch(Key("esc"), Key("esc"))
    assert t.running and t.model == Base(closed=("x",))


def test_two_escs_read_together_close_only_the_top_of_two_screens():
    t = screens().press("o")
    t.app._effect(fx.push(Child(), lambda m: Text("second"), t.app.update))
    t.batch(Key("esc"), Key("esc"))
    assert t.running and "child" in t.screen() and isinstance(t.model, Child)


class Lines(Model):
    lines: tuple = ()
    draft: Field = Field()


def submit(m: Lines, text: str) -> Lines:
    return m.set(lines=(*m.lines, text), draft=Field())


def lines_view(m: Lines):
    return Col(*(Text(line) for line in m.lines), Input(m.draft, on_submit=submit))


def test_inline_keys_read_together_reach_the_input_after_the_view_grew():
    t = Tester(App(Lines(), {}, lines_view, inline=True, keys=AppKeys(quit=())), (40, 20))
    t.batch(*(Key(k) for k in [*"ab", "enter", *"cd", "enter", *"ef"]))
    assert t.model.lines == ("ab", "cd") and t.model.draft.value == "ef"


def test_a_burst_of_keys_into_one_input_builds_one_frame(monkeypatch):
    built = []
    original = node.render
    monkeypatch.setattr("tuitela.core.draw.render", lambda *a, **k: built.append(1) or original(*a, **k))
    t = Tester(App(Lines(), {}, lines_view, keys=AppKeys(quit=())), (40, 5))
    built.clear()
    t.batch(*(Key(k) for k in "hello"))
    assert t.model.draft.value == "hello" and "hello" in t.screen()
    assert len(built) == 1  # the frame after the batch: none was rebuilt before routing


def test_a_key_after_a_submit_in_a_burst_still_rebuilds_first():
    t = Tester(App(Lines(), {}, lines_view, keys=AppKeys(quit=())), (40, 6))
    t.batch(*(Key(k) for k in [*"ab", "enter", *"cd"]))
    assert t.model.lines == ("ab",) and t.model.draft.value == "cd"


class Clock(Model):
    running: bool = True
    left: int = 10


def ticking() -> Update:
    update = Update()
    update.every(1, when="running")(lambda m: m.set(left=m.left - 1))
    update.key("p")(lambda m: m.set(running=False))
    return update


def test_a_tick_read_after_its_timer_turned_off_does_not_run():
    update = ticking()
    t = Tester(App(Clock(), update, lambda m: Text(str(m.left))), (10, 2))
    timer = update.timers(t.model)[0]
    t.batch(Key("p"), _Tick(timer, t.app._token))
    assert t.model == Clock(running=False, left=10)


def test_ctrl_c_closes_any_dialog_then_quits():
    update = Update()
    update.key("p")(lambda m: (m, fx.prompt("Name?")))
    for opener in ("ctrl+t", "p"):
        t = Tester(App(Base(), update, lambda m: Text("x")), (40, 12)).press(opener)
        assert t.dialog is not None
        t.press("ctrl+c")
        assert t.running and t.dialog is None
        assert not t.press("ctrl+c").running


def test_ctrl_c_confirms_the_quit_dialog():
    t = Tester(App(Base(), Update(), lambda m: Text("x"), confirm_quit=lambda m: "Quit?"), (40, 12)).press("ctrl+c")
    assert t.dialog is not None
    assert not t.press("ctrl+c").running
