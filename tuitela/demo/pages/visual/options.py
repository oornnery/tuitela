"""Chart options: the colors of a Heatmap, a LineChart without its axis labels, a Plot with its own limits and no
legend, the three modes of a Canvas and the protocol of an Image."""

from __future__ import annotations

import math

from .... import Bitmap, Canvas, Col, Heatmap, Image, LineChart, Panel, Plot, Row, Text
from ....render.options import CanvasMode
from ...page import Page

WEEKS = 16  # columns of the heatmaps
POINTS = 40
CHART_ROWS = 4
PLOT_ROWS = 6
CANVAS_COLS, CANVAS_ROWS = 18, 3
LEVELS = 5  # values 0 to 4 in the heatmap
PICTURE = 6  # pixels on each side of the picture: three rows of half blocks
CHANNEL = 255
CANVAS_MODES: tuple[CanvasMode, ...] = ("braille", "block", "char")
XLIM, YLIM = (2.0, 6.0), (-0.5, 1.2)


def heat() -> list[list[int]]:
    """Seven rows (the days of a week), one column per week."""
    return [[(week * 3 + day * day) % LEVELS for week in range(WEEKS)] for day in range(7)]


def wave() -> list[float]:
    return [math.sin(i / 3) for i in range(POINTS)]


def picture() -> Bitmap:
    step = CHANNEL // (PICTURE - 1)
    return Bitmap.from_rows([[(x * step, CHANNEL - y * step, y * step) for x in range(PICTURE)]
                             for y in range(PICTURE)])


def plot(title: str, **options) -> Plot:
    xs = [i / 4 for i in range(POINTS)]
    return Plot(title, height=PLOT_ROWS, grow=1, **options).line(xs, [math.sin(x) for x in xs], label="sin")


def shapes(mode: CanvasMode) -> Canvas:
    """The same drawing in each mode: a filled square, a circle and a line."""
    w, h = Canvas(CANVAS_COLS, CANVAS_ROWS, mode=mode).resolution
    side = h
    return (Canvas(CANVAS_COLS, CANVAS_ROWS, mode=mode).fill_rect(0, 0, side, side, "$success")
            .circle(w // 2, h // 2, h // 2 - 1, "$warning").line(w - side, h - 1, w - 1, 0, "$primary"))


def charts():
    with Row(gap=1):
        with Panel(title="Heatmap(values)"):
            yield Heatmap(heat())
        with Panel(title="Heatmap", subtitle="colors="):
            yield Heatmap(heat(), colors=("$surface", "$primary"))
        with Col(grow=1):
            with Panel(title="LineChart"):
                yield LineChart([wave()], minimum=-1, maximum=1, height=CHART_ROWS - 2)
            with Panel(title="LineChart", subtitle="labels=False"):
                yield LineChart([wave()], labels=False, colors=("$secondary",), height=CHART_ROWS - 2)


def view(_state):
    with Col(gap=1):
        yield from charts()
        with Row(gap=1):
            with Panel(title="Plot", grow=1):
                yield plot("sine")
            with Panel(title="Plot", subtitle="xlim=, ylim=, legend=False", grow=1):
                yield plot("a part of it", xlim=XLIM, ylim=YLIM, legend=False)
        with Row(gap=1):
            for mode in CANVAS_MODES:
                with Panel(title=f'mode="{mode}"', grow=1):
                    yield shapes(mode)
            with Panel(title="Image", subtitle='protocol="auto"'), Row():
                yield Image(picture(), protocol="auto", width=PICTURE)
                yield Text(" pixels on kitty", style="$muted")


PAGE = Page("Chart options", "Visual", "Heatmap colors, LineChart labels, Plot limits and legend, Canvas modes, Image "
            "protocol", view, '''
Heatmap(grid, colors=("$surface", "$primary"))       # from the least to the most
Plot("zoom", xlim=(2, 6), ylim=(-0.5, 1.2), legend=False).line(xs, ys)
Canvas(18, 3, mode="block").fill_rect(0, 0, 6, 6, "$success")    # "braille", "char"
LineChart([cpu], labels=False)      Image(bitmap, protocol="auto")   # pixels on kitty
''')
