from tuitela import BarChart, LineChart, Text, render_to_string
from tuitela.render.node import render

WAVE = [[0.0, 1200.0, 600.0, 1200.0]]


def kilo(value: float) -> str:
    return f"{value / 1000:g}k"


def test_line_chart_format_string_labels_both_ends():
    lines = render_to_string(LineChart(WAVE, format="{:.0f} ms"), 20, 4).splitlines()
    assert lines[0].startswith("1200 ms") and lines[-1].startswith("   0 ms")


def test_line_chart_format_callable_and_measured_width():
    chart = LineChart(WAVE, format=kilo)
    lines = render_to_string(chart, 20, 4).splitlines()
    assert lines[0].startswith("1.2k") and lines[-1].startswith("  0k")
    assert chart._label_w() == len("1.2k") + 1


def test_line_chart_default_labels_unchanged():
    assert render_to_string(LineChart(WAVE), 20, 4).splitlines()[0].startswith("1200")


def test_bar_chart_format_changes_values():
    out = render_to_string(BarChart([("a", 1200.0), ("b", 600.0)], format=kilo), 30, 2)
    assert "1.2k" in out and "0.6k" in out and "1200" not in out


def test_bar_chart_default_value_format_unchanged():
    assert "1200" in render_to_string(BarChart([("a", 1200.0)]), 30, 1)


def test_line_chart_legend_names_series_in_their_colors():
    chart = LineChart([[0, 1, 0], [1, 0, 1]], colors=("$primary", "$secondary"), legend=("cpu", "mem"), labels=False)
    out = render_to_string(chart, 24, 4)
    assert "cpu" in out.splitlines()[-1] and "mem" in out.splitlines()[-1]


def test_line_chart_legend_off_keeps_rows():
    plain, legend = LineChart([[0, 1, 0]]), LineChart([[0, 1, 0]], legend=("cpu",))
    assert plain._measure(20) == (20, 8) and legend._measure(20) == (20, 9)
    assert "cpu" not in render_to_string(plain, 20, 8)


def test_legend_swatch_uses_series_color():
    chart = LineChart([[0, 1, 0], [1, 0, 1]], colors=("$primary", "$secondary"), legend=("cpu", "mem"), labels=False)
    last = render(chart, 24, 4).styles[3 * 24 :]
    first = render(Text("x", style="$primary"), 1, 1).styles[0]
    second = render(Text("x", style="$secondary"), 1, 1).styles[0]
    assert last[0] == first and second in last
