"""Indicators: timers, Gauge, Heatmap and Stepper."""

from datetime import date

import pytest

from tuitela import (
    render_to_string,
)
from tuitela.widgets.feedback.gauge import Gauge
from tuitela.widgets.feedback.heatmap import Heatmap
from tuitela.widgets.feedback.stepper import Stepper
from tuitela.widgets.feedback.timers import format_duration


def test_stepper_shows_done_current_pending():
    out = render_to_string(Stepper(["Account", "Address", "Payment"], 1), 60, 1)
    assert out.index("✓ Account") < out.index("● Address") < out.index("○ Payment")
    with pytest.raises(ValueError):
        Stepper(["a"], 3)


def test_format_duration():
    assert format_duration(0) == "00:00"
    assert format_duration(65.9) == "01:05"
    assert format_duration(3723) == "1:02:03"
    with pytest.raises(ValueError):
        format_duration(-1)


def test_gauge_draws_braille_arc_and_label():
    out = render_to_string(Gauge(0.5, label="cpu"), 20, 6)
    assert any("⠀" < ch <= "⣿" for ch in out)
    assert "cpu 50%" in out
    with pytest.raises(ValueError):
        Gauge(2)


def test_heatmap_grid_and_days():
    out = render_to_string(Heatmap([[0, 1, 2], [3, 4, 5]]), 10, 2).split("\n")
    assert out[0].count("■") == 3 and out[1].count("■") == 3
    days = {date(2024, 1, 1): 3, date(2024, 1, 10): 1}  # a monday and the wednesday of the following week
    out = render_to_string(Heatmap(days), 20, 7).split("\n")
    assert len(out) == 7 and out[0].count("■") == 2
