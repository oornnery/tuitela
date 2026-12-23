"""The examples start, respond to keys and draw (without a terminal)."""

import importlib.util
import sys
from pathlib import Path

from tuitela import App
from tuitela.core.keys import Press
from tuitela.testing import Tester

EXAMPLES = Path(__file__).parents[2] / "examples"


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"example_{name}", EXAMPLES / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_pomodoro_counts_down_and_switches_to_break():
    p = load("pomodoro")
    t = Tester(App(p.Pomodoro(), p.update, p.view, confirm_quit=p.quit_question), (80, 24))
    assert "█" in t.screen() and p.update.timers(t.model) == []  # big clock on screen, stopped: no timer
    t.press("left", " ")  # the focused Slider takes ←; space is the app's shortcut
    assert t.model.minutes == 24 and t.model.running and len(p.update.timers(t.model)) == 1
    t.tick()
    assert t.model.left == 24 * 60 - 1
    t.app.model = t.model.set(left=1)
    t.tick()
    assert t.model.resting and t.model.done == 1 and "time for a break" in t.toasts[-1]
    assert "break" in t.screen()
    t.press("right")  # the length is locked during the break
    assert t.model.minutes == 24
    assert "ctrl+t theme" in t.screen() and "q quit" in t.screen()
    t.press("q")  # running: it asks first
    assert t.running and "The clock is running" in t.screen()
    t.press("esc", "ctrl+c")
    assert t.running and "The clock is running" in t.screen()
    t.press("esc", " ", "q")  # paused: quits at once
    assert not t.running


def test_pomodoro_takes_a_long_break_after_the_fourth_cycle_and_skips_breaks():
    p = load("pomodoro")
    t = Tester(App(p.Pomodoro(), p.update, p.view), (120, 40))  # room for the toast beside the dots
    for cycle in range(1, p.ROUND + 1):
        t.press(" ")
        t.app.model = t.model.set(left=1)
        t.tick()
        long = cycle == p.ROUND
        assert t.model.left == 60 * (p.LONG_PAUSE_MINUTES if long else p.PAUSE_MINUTES)
        assert ("long break" in t.screen()) is long and t.screen().count("●") == cycle
        t.press("s")
        assert not t.model.resting and not t.model.running and t.model.left == 25 * 60


def test_pomodoro_length_changes_only_before_the_clock_starts():
    p = load("pomodoro")
    t = Tester(App(p.Pomodoro(), p.update, p.view), (80, 24))
    assert "length" in t.screen()
    t.press(" ").tick()
    t.press(" ", "left")  # paused in the middle: the time already counted stays
    assert t.model.minutes == 25 and t.model.left == 25 * 60 - 1 and "length" not in t.screen()
    t.press("r")
    assert t.model.left == 25 * 60 and "length" in t.screen()


def test_counter_keys_buttons_and_footer():
    c = load("counter")
    t = Tester(App(c.Counter(), {"+": c.inc, "-": c.dec}, c.view), (60, 12))
    t.press("+", "+", "-")
    assert t.model.count == 1 and "+ add" in t.screen() and "- subtract" in t.screen()
    assert "ctrl+t theme" in t.screen()
    t.click(Press("ctrl+t"))  # the footer's theme shortcut, clicked
    assert t.dialog is not None
    t.press("esc")
    t.press("enter")  # the focused button: "−"
    t.press("tab", " ")  # the "+" button
    assert t.model.count == 1
    t.press("q")
    assert not t.running
