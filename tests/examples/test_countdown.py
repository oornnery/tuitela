"""Countdown example: presets, custom durations, several timers, the timer and the end of a timer."""

import importlib.util
import sys
from pathlib import Path

import pytest

from tuitela import App
from tuitela.core.keys import Press
from tuitela.testing import Tester

EXAMPLE = Path(__file__).parents[2] / "examples" / "countdown.py"


def load():
    spec = importlib.util.spec_from_file_location("example_countdown", EXAMPLE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def countdown():
    c = load()
    return c, Tester(App(c.Timers(), c.update, c.view, confirm_quit=c.quit_question), (110, 32))


def names(t: Tester) -> list[str]:
    return [x.name for x in t.model.timers.items]


def test_parse_durations():
    c = load()
    assert c.parse("1:30") == 90 and c.parse("5") == 300 and c.parse(" 0:07 ") == 7
    assert c.parse("") is None and c.parse("a:b") is None and c.parse("0:00") is None


def test_a_custom_timer_can_carry_a_name():
    c = load()
    tea = c.parse_alarm(" green tea 3:00 ")
    assert (tea.name, tea.clock.length) == ("green tea", 180) and c.parse_alarm("0:07").name == "00:07"
    assert c.parse_alarm("tea") is None and c.parse_alarm("") is None


def test_a_timer_that_ended_starts_again(countdown):
    c, t = countdown
    ended = c.Alarm("tea", c.TimerState(60, counted=60))
    t.app.model = t.model.set(timers=t.model.timers.with_items((ended,)))
    t.resize(*t.size)
    assert "Again" in t.screen()
    t.press(" ")
    clock = t.model.timers.current.clock
    assert clock.running and clock.left() > 59


def test_ticks_only_while_running_and_the_stopwatch_follows(countdown):
    c, t = countdown
    assert "█" in t.screen() and c.update.timers(t.model) == [] and t.focus == ("timers",)
    t.press(" ")
    assert len(c.update.timers(t.model)) == 1 and t.model.worked.running
    t.press(" ")
    assert c.update.timers(t.model) == [] and not t.model.worked.running


def test_presets_custom_and_several_timers_at_once(countdown):
    _, t = countdown
    t.press("1").press("n").type("0:07").press("enter")
    assert names(t) == ["5 min", "1 min", "00:07"] and t.model.timers.index == 2
    t.press("n").type("soon").press("enter")
    assert "not a duration" in t.toasts[-1] and len(t.model.timers) == 3
    t.press(" ", "up", " ")
    assert [x.clock.running for x in t.model.timers.items] == [False, True, True]
    t.press("x")
    assert names(t) == ["5 min", "00:07"]


def test_end_shows_a_toast_and_fireworks_then_stops(countdown):
    c, t = countdown
    t.press(" ")
    clock = t.model.timers.current.clock
    assert clock.running
    t.app.model = t.model.set(timers=t.model.timers.replace(
        t.model.timers.current.set(clock=clock.set(since=clock.since - 300))))
    t.tick()
    assert t.model.timers.current.clock.finished() and "5 min is done" in t.toasts
    assert t.model.celebrating and c.update.timers(t.model) == [] and not t.model.worked.running


def test_mouse_buttons_list_and_footer(countdown):
    _, t = countdown
    t.click(("preset", 0))
    assert names(t)[-1] == "1 min" and t.focus == ("timers",)
    t.click("toggle")
    assert t.model.timers.current.clock.running
    t.click(("timers", 0))
    assert t.model.timers.index == 0
    t.click("reset").click("delete")
    assert names(t) == ["1 min"]
    t.click(Press("r"))
    assert not t.model.timers.current.clock.running
    t.click("custom")
    assert t.dialog is not None


def test_clock_face_switches_between_digits_and_arc():
    c = load()
    t = Tester(App(c.Timers(), c.update, c.view), (110, 34))
    digits = t.screen()
    t.press("v")
    assert t.model.arc and "elapsed" in t.screen() and t.screen() != digits
    t.click("face")
    assert not t.model.arc and "elapsed" not in t.screen() and digits.count("█") == t.screen().count("█")


def test_quit_asks_while_a_timer_runs_and_the_theme_key_shows(countdown):
    _c, t = countdown
    assert "ctrl+t theme" in t.screen()
    t.click(Press("ctrl+t"))
    assert t.dialog is not None
    t.press("esc", " ", "ctrl+c")
    assert t.running and "A timer is running" in t.screen()
    t.press("esc", " ", "q")
    assert not t.running
