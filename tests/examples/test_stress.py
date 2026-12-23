"""The stress example: every load draws, the keys turn them on and off, the worker streams lines."""

import asyncio
import re

import pytest
import stress as s  # examples/ is on the path (conftest)

from tuitela import App
from tuitela.testing import Tester


def test_every_load_draws_and_the_keys_turn_them_off():
    t = Tester(App(s.Stress(), s.update, s.view, meter=True), (140, 42))
    screen = t.screen()
    assert "row 1 of 100,000" in screen and "markdown" in screen and "charts" in screen and "ms (max" in screen
    t.tick()
    assert t.model.tick == 1 and t.model.table.index == 1 and t.model.doc_offset == 1
    t.press("1", "4")
    t.tick()
    assert t.model.table.index == 1 and t.model.doc_offset == 1 and t.model.tick == 2  # the charts still move
    t.press("3")
    assert not t.model.animating and s.update.timers(t.model) == []  # nothing animates: no timer
    t.press("a")
    assert t.model.on == frozenset(s.LOADS)
    t.press("+", "+", "+")
    assert s.LOG_RATES[t.model.rate] == s.LOG_RATES[-1]


@pytest.mark.parametrize(("width", "gauges"), [(60, 0), (80, 1), (100, 2), (120, 2), (220, 2)])
def test_the_charts_are_readable_at_any_width(width, gauges):
    screen = Tester(App(s.Stress(), s.update, s.view, meter=True), (width, 30)).screen()
    for name in s.BARS:  # a whole label, a bar and its value
        assert re.search(rf"{name} +█+[▁▂▃▄▅▆▇]? \d\.\d\d ", screen), name
    assert len(re.findall(r"(load|queue) \d+%", screen)) == gauges
    for title in ("1 · table · on", "2 · log · on", "3 · charts · 60 fps · on", "4 · markdown · on", "at 5,000/s"):
        assert title in screen
    assert screen.rstrip().endswith("? help · q quit")


def test_the_worker_streams_batches_of_lines_and_a_key_stops_it():
    seen = []

    async def script(pilot):
        await asyncio.sleep(0.3)
        seen.append(pilot.model.lines)
        await pilot.press("2")  # the log off: the worker is cancelled
        await asyncio.sleep(0.1)
        seen.append(pilot.model.lines)
        await asyncio.sleep(0.2)
        seen.append(pilot.model.lines)

    start = s.Stress()
    App(start, s.update, s.view, init=s.start_log(start), meter=True).run(autopilot=script, headless=True,
                                                                          size=(140, 42))
    assert seen[0] > 100 and seen[1] == seen[2]
