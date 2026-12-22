"""Chart options, each switched live with a key on one chart: the colors of a Heatmap, a LineChart without its axis
labels, a Plot with its own limits and no legend, the three modes of a Canvas; and the protocol of an Image."""

from __future__ import annotations

import math
from typing import get_args

from .... import Bitmap, Canvas, Col, Heatmap, Image, LineChart, Model, Panel, Plot, Row, Text, Update
from ....render.options import CanvasMode
from ...page import Page

WEEKS = 16  # columns of the heatmap
POINTS = 40
CHART_ROWS = 4
PHASE = math.pi / 2  # the second series of the LineChart
PLOT_ROWS = 6
CANVAS_COLS, CANVAS_ROWS = 18, 3
LEVELS = 5  # values 0 to 4 in the heatmap
PICTURE = 6  # pixels on each side of the picture: three rows of half blocks
CHANNEL = 255
CANVAS_MODES: tuple[CanvasMode, ...] = get_args(CanvasMode)
HEAT_COLORS = (("$surface", "$success"), ("$surface", "$primary"))  # the default, then another pair
XLIM, YLIM = (2.0, 6.0), (-0.5, 1.2)


def heat() -> list[list[int]]:
    """Seven rows (the days of a week), one column per week."""
    return [[(week * 3 + day * day) % LEVELS for week in range(WEEKS)] for day in range(7)]


def wave(phase: float = 0) -> list[float]:
    return [math.sin(i / 3 + phase) for i in range(POINTS)]


def picture() -> Bitmap:
    step = CHANNEL // (PICTURE - 1)
    return Bitmap.from_rows([[(x * step, CHANNEL - y * step, y * step) for x in range(PICTURE)]
                             for y in range(PICTURE)])


class State(Model):
    heat: int = 0  # index into HEAT_COLORS (h)
    labels: bool = True  # the axis labels of the LineChart (a)
    legend: bool = True  # the legend of the LineChart (l)
    zoom: bool = False  # the Plot with its own limits and no legend (z)
    mode: CanvasMode = "braille"  # (m)


def plot(zoom: bool) -> Plot:
    xs = [i / 4 for i in range(POINTS)]
    plot = Plot("sine", xlim=XLIM if zoom else None, ylim=YLIM if zoom else None, legend=not zoom, height=PLOT_ROWS,
                grow=1)
    return plot.line(xs, [math.sin(x) for x in xs], label="sin")


def shapes(mode: CanvasMode) -> Canvas:
    """The same drawing in each mode: a filled square, a circle and a line."""
    w, h = Canvas(CANVAS_COLS, CANVAS_ROWS, mode=mode).resolution
    side = h
    return (Canvas(CANVAS_COLS, CANVAS_ROWS, mode=mode).fill_rect(0, 0, side, side, "$success")
            .circle(w // 2, h // 2, h // 2 - 1, "$warning").line(w - side, h - 1, w - 1, 0, "$primary"))


def charts(s: State):
    colors = HEAT_COLORS[s.heat]
    with Row(gap=1):
        with Panel(title="Heatmap", subtitle=f'colors=("{colors[0]}", "{colors[1]}")  (h)'):
            yield Heatmap(heat(), colors=colors)
        with Panel(title="LineChart", subtitle=f"labels={s.labels}  (a)  legend={s.legend}  (l)", grow=1):
            yield LineChart([wave(), wave(PHASE)], colors=("$primary", "$secondary"), minimum=-1, maximum=1,
                            labels=s.labels, format="{:+.1f}", legend=("sin", "cos") if s.legend else (),
                            height=CHART_ROWS)


def view(s: State):
    zoom = "xlim=(2, 6), ylim=(-0.5, 1.2), legend=False" if s.zoom else "the defaults"
    with Col(gap=1):
        yield from charts(s)
        with Panel(title="Plot", subtitle=f"{zoom}  (z)"):
            yield plot(s.zoom)
        with Row(gap=1):
            with Panel(title="Canvas", subtitle=f'mode="{s.mode}"  (m)', grow=1):
                yield shapes(s.mode)
            with Panel(title="Image", subtitle='protocol="auto"'), Row():
                yield Image(picture(), protocol="auto", width=PICTURE)
                yield Text(" pixels on kitty", style="$muted")


update = Update()


@update.key("h", help="next Heatmap colors")
def next_colors(s: State) -> State:
    return s.set(heat=(s.heat + 1) % len(HEAT_COLORS))


@update.key("a", help="LineChart labels")
def toggle_labels(s: State) -> State:
    return s.set(labels=not s.labels)


@update.key("l", help="LineChart legend")
def toggle_legend(s: State) -> State:
    return s.set(legend=not s.legend)


@update.key("z", help="Plot limits and legend")
def toggle_zoom(s: State) -> State:
    return s.set(zoom=not s.zoom)


@update.key("m", help="next Canvas mode")
def next_mode(s: State) -> State:
    return s.set(mode=CANVAS_MODES[(CANVAS_MODES.index(s.mode) + 1) % len(CANVAS_MODES)])


PAGE = Page("Chart options", "Visual",
            "Heatmap colors, LineChart labels and legend, Plot limits and legend, Canvas modes, "
            "Image protocol", view, '''
Heatmap(grid, colors=("$surface", "$primary"))       # from the least to the most
Plot("zoom", xlim=(2, 6), ylim=(-0.5, 1.2), legend=False).line(xs, ys)
Canvas(18, 3, mode="block").fill_rect(0, 0, 6, 6, "$success")    # "braille", "char"
LineChart([a, b], legend=("a", "b"), format="{:.0f}%")  Image(bitmap, protocol="auto")
''', State(), update)
