"""Countdown example: presets, custom durations, several timers, the subscription and the end of a timer."""

import importlib.util
import sys
from pathlib import Path

import pytest

from tuitela import App, Press
from tuitela.testing import Tester

EXAMPLE = Path(__file__).parents[2] / "examples" / "countdown.py"


def load():
    spec = importlib.util.spec_from_file_location("example_countdown", EXAMPLE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def countdown():
    c = load()
    return c, Tester(App(c.Timers(), c.update, c.view, subscriptions=c.subscriptions), (110, 32))


def test_parse_durations():
    c = load()
    assert c.parse("1:30") == 90 and c.parse("5") == 300 and c.parse(" 0:07 ") == 7
    assert c.parse("") is None and c.parse("a:b") is None and c.parse("0:00") is None


def test_ticks_only_while_running_and_counts_down(countdown):
    c, t = countdown
    assert "█" in t.screen() and c.subscriptions(t.model) == []
    t.press(" ")
    assert len(c.subscriptions(t.model)) == 1
    for _ in range(10):
        t.send(c.Step())
    assert t.model.current.clock.remaining == pytest.approx(299) and "04:59" in t.screen()
    assert t.model.focus.elapsed == pytest.approx(1.0)
    t.press(" ")
    assert c.subscriptions(t.model) == []


def test_presets_custom_and_several_timers_at_once(countdown):
    _, t = countdown
    t.press("1").press("n").type("0:07").press("enter")
    assert [x.name for x in t.model.timers] == ["5 min", "1 min", "00:07"] and t.model.sel == 2
    t.press("n").type("soon").press("enter")
    assert "not a duration" in t.toasts[-1] and len(t.model.timers) == 3
    t.press(" ", "up", " ")
    assert [x.clock.running for x in t.model.timers] == [False, True, True]
    t.press("x")
    assert [x.name for x in t.model.timers] == ["5 min", "00:07"]


def test_end_shows_a_toast_and_fireworks_then_stops(countdown):
    c, t = countdown
    t.press(" ")
    t.app.model = t.model.change(lambda k: k.set(remaining=0.05))
    t.send(c.Step())
    assert t.model.current.clock.done and "5 min is done" in t.toasts
    assert t.model.celebrate_until > t.model.frame and c.subscriptions(t.model)
    for _ in range(c.CELEBRATE):
        t.send(c.Step())
    assert c.subscriptions(t.model) == []


def test_mouse_buttons_list_and_footer(countdown):
    _, t = countdown
    t.click(("preset", 0))
    assert t.model.timers[-1].name == "1 min"
    t.click("toggle")
    assert t.model.current.clock.running
    t.click(("timers", 0))
    assert t.model.sel == 0
    t.click("reset").click("delete")
    assert [x.name for x in t.model.timers] == ["1 min"]
    t.click(Press("r"))
    assert not t.model.current.clock.running
    t.click("custom")
    assert t.dialog is not None


def test_clock_face_switches_between_digits_and_arc():
    module = load()
    t = Tester(App(module.Timers(), module.update, module.view, subscriptions=module.subscriptions), (110, 34))
    digits = t.screen()
    t.press("v")
    assert t.model.arc and "elapsed" in t.screen() and t.screen() != digits
    t.click("face")
    assert not t.model.arc and t.screen() == digits
