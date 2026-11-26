"""Data a live app can produce must not crash the frame: NaN and infinities in charts, options that shrink under a
Select, a calendar at the first and last year a date can hold."""

from datetime import date

import pytest

from tuitela import App, BarChart, Calendar, CalendarState, Heatmap, LineChart, Model, Select, SelectState, Sparkline
from tuitela.render.node import render
from tuitela.testing import Tester

NAN, INF = float("nan"), float("inf")


class Diary(Model):
    day: CalendarState = CalendarState()


def calendar_view(m: Diary) -> Calendar:
    return Calendar(m.day)


def drawn(node, width: int = 12, height: int = 4) -> str:
    return "\n".join(render(node, width, height).lines())


def test_sparkline_draws_values_that_are_not_finite_as_gaps():
    assert drawn(Sparkline((1.0, NAN, 2.0, INF, -INF)), 5, 1).rstrip() == "▄ █"
    assert drawn(Sparkline((1.0, 2.0), maximum=NAN), 2, 1) == "▄█"


def test_line_chart_breaks_the_line_at_a_gap_and_scales_on_finite_values():
    text = drawn(LineChart(((0.0, NAN, 4.0, INF),)), 12, 4)
    assert "4" in text and "0" in text and "inf" not in text and "nan" not in text


def test_bar_chart_and_heatmap_leave_non_finite_values_empty():
    assert "nan" in drawn(BarChart((("a", NAN), ("b", 2.0), ("c", INF))), 30, 3)  # the label tells the value
    heat = drawn(Heatmap(((NAN, 1.0, INF),)), 6, 1)
    assert heat.count("■") == 1


def test_select_state_clamps_its_index_when_the_options_shrink():
    state = SelectState(("a", "b", "c"), index=2, highlighted=2).set(options=("a",))
    assert (state.index, state.highlighted, state.value) == (0, 0, "a")
    assert "a" in drawn(Select(state), 10, 1)
    assert SelectState((), index=3).value is None


@pytest.mark.parametrize(("day", "keys", "edge"), [
    (date(9999, 12, 31), ("pgdn", "}", "right", "down"), date.max),
    (date(9999, 12, 1), ("}",), date.max),
    (date(1, 1, 1), ("pgup", "{", "left", "up"), date.min),
])
def test_calendar_stops_at_the_first_and_last_date(day, keys, edge):
    t = Tester(App(Diary(CalendarState(day)), {}, calendar_view))
    for key in keys:
        assert t.press(key).model.day.value == edge
    assert str(edge.year) in t.screen()
