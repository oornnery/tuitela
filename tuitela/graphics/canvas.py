"""Canvas: immutable drawing surface, with three resolutions.

    c = Canvas(20, 5).line(0, 0, 39, 19, "$primary").circle(20, 10, 8, "$warning")
    c = c.text(1, 0, "peak", "$muted")            # each method returns a new Canvas

Modes (coordinates in the mode's "pixels"; `resolution` gives the size):
  braille  2x4 dots per cell; two drawings of different colors in the same cell: the last one wins
  block    half-block (▀▄█), 1x2 per cell; foreground and background carry two colors in one cell
  char     one character per cell, the `char` of each drawing

Shapes become tuples of points when they are created; `_render` only paints the cells.
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from typing import NamedTuple

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node
from ..render.style import Color, Style, StyleLike, as_style, cell_style, check_color
from ..widgets.feedback.charts import BrailleCanvas

MODES = ("braille", "block", "char")
DEFAULT_CHAR = "•"
UPPER, LOWER, FULL = "▀", "▄", "█"
BRAILLE_BASE = 0x2800
DOTS_X, DOTS_Y = 2, 4  # braille dots per cell
HALVES = 2  # pixels per cell in block mode (top and bottom)

Point = tuple[int, int]


class Shape(NamedTuple):
    """Precomputed pixels of a shape, with the color and the character (char mode)."""

    points: tuple[Point, ...]
    color: Color
    char: str


class Label(NamedTuple):
    """Text in cell coordinates; drawn on top of the shapes."""

    x: int
    y: int
    text: str
    style: Style


def half_block(top: Color, bottom: Color) -> tuple[str, Color, Color] | None:
    """(character, foreground, background) for the two halves of a cell; None if both are empty."""
    if top is None and bottom is None:
        return None
    if top == bottom:
        return FULL, top, None
    if bottom is None:
        return UPPER, top, None
    if top is None:
        return LOWER, bottom, None
    return UPPER, top, bottom


def line_points(x0: float, y0: float, x1: float, y1: float) -> tuple[Point, ...]:
    """Points of a straight line (Bresenham), both ends included."""
    x0, y0, x1, y1 = round(x0), round(y0), round(x1), round(y1)
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    out = []
    while True:
        out.append((x0, y0))
        if x0 == x1 and y0 == y1:
            return tuple(out)
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def circle_points(cx: float, cy: float, r: float) -> tuple[Point, ...]:
    """Outline of a circle (midpoint algorithm), without repeated points."""
    cx, cy, r = round(cx), round(cy), round(r)
    pts: set[Point] = set()
    x, y, err = r, 0, 1 - r
    while x >= y:
        for dx, dy in ((x, y), (y, x), (-y, x), (-x, y), (-x, -y), (-y, -x), (y, -x), (x, -y)):
            pts.add((cx + dx, cy + dy))
        y += 1
        if err < 0:
            err += 2 * y + 1
        else:
            x -= 1
            err += 2 * (y - x) + 1
    return tuple(sorted(pts))


def polygon_points(points: Sequence[Point]) -> tuple[Point, ...]:
    """Closed outline joining the vertices in order."""
    closed = zip(points, (*points[1:], points[0]), strict=True)
    return tuple(p for (x0, y0), (x1, y1) in closed for p in line_points(x0, y0, x1, y1))


def _check_size(w: int, h: int, who: str) -> None:
    if not (isinstance(w, int) and isinstance(h, int)) or w <= 0 or h <= 0:
        raise ValueError(f"{who}: width and height must be integers > 0 (got {w!r}, {h!r})")


class Canvas(Node):
    """Free drawing in braille, half-block or characters. Each method returns a new Canvas.

        Canvas(20, 5).line(0, 0, 39, 19, "$primary").circle(20, 10, 8, "#ff8800")
        Canvas(10, 4, mode="block").fill_rect(0, 0, 10, 4, "$success")
    """

    __slots__ = ("cols", "mode", "rows", "shapes")

    def __init__(self, width: int, height: int, *, mode: str = "braille", **layout) -> None:
        super().__init__(**layout)
        _check_size(width, height, "Canvas")
        if mode not in MODES:
            raise ValueError(f"Canvas: mode must be one of {', '.join(MODES)} (got {mode!r})")
        self.cols, self.rows, self.mode = width, height, mode
        self.shapes: tuple[Shape | Label, ...] = ()

    @property
    def resolution(self) -> tuple[int, int]:
        """(width, height) in the mode's pixels: braille 2x4, block 1x2 and char 1x1 per cell."""
        if self.mode == "braille":
            return self.cols * DOTS_X, self.rows * DOTS_Y
        if self.mode == "block":
            return self.cols, self.rows * HALVES
        return self.cols, self.rows

    def _with(self, item: Shape | Label) -> Canvas:
        new = copy.copy(self)
        new.shapes = (*self.shapes, item)
        return new

    def _shape(self, points: tuple[Point, ...], color: Color, char: str) -> Canvas:
        check_color(color)
        if not isinstance(char, str) or len(char) != 1:
            raise ValueError(f"Canvas: char must be a single character (got {char!r})")
        return self._with(Shape(points, color, char))

    def point(self, x: float, y: float, color: Color, *, char: str = DEFAULT_CHAR) -> Canvas:
        return self._shape(((round(x), round(y)),), color, char)

    def points(self, points: Sequence[Point], color: Color, *, char: str = DEFAULT_CHAR) -> Canvas:
        """Many points in a single shape (good for long series: one new Canvas instead of one per point)."""
        return self._shape(tuple((round(x), round(y)) for x, y in points), color, char)

    def line(self, x0: float, y0: float, x1: float, y1: float, color: Color, *, char: str = DEFAULT_CHAR) -> Canvas:
        return self._shape(line_points(x0, y0, x1, y1), color, char)

    def rect(self, x: int, y: int, w: int, h: int, color: Color, *, char: str = DEFAULT_CHAR) -> Canvas:
        """Outline of a w x h pixel rectangle starting at (x, y)."""
        _check_size(w, h, "Canvas.rect")
        corners = ((x, y), (x + w - 1, y), (x + w - 1, y + h - 1), (x, y + h - 1))
        return self._shape(polygon_points(corners), color, char)

    def fill_rect(self, x: int, y: int, w: int, h: int, color: Color, *, char: str = DEFAULT_CHAR) -> Canvas:
        _check_size(w, h, "Canvas.fill_rect")
        return self._shape(tuple((x + i, y + j) for j in range(h) for i in range(w)), color, char)

    def circle(self, cx: float, cy: float, r: float, color: Color, *, char: str = DEFAULT_CHAR) -> Canvas:
        if r < 0:
            raise ValueError(f"Canvas.circle: radius cannot be negative (got {r})")
        return self._shape(circle_points(cx, cy, r), color, char)

    def polygon(self, points: Sequence[Point], color: Color, *, char: str = DEFAULT_CHAR) -> Canvas:
        if len(points) < 2:
            raise ValueError("Canvas.polygon: pass at least 2 vertices")
        return self._shape(polygon_points(tuple(points)), color, char)

    def text(self, x: int, y: int, s: str, style: StyleLike = None) -> Canvas:
        """Text at column x, row y (in cells, not pixels); drawn on top of the shapes."""
        return self._with(Label(x, y, s, as_style(style)))

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(self.cols, max_w), self.rows

    def _render(self, buf: Buffer, rect: Rect) -> None:
        shapes = [s for s in self.shapes if isinstance(s, Shape)]
        if self.mode == "braille":
            self._render_braille(buf, rect, shapes)
        elif self.mode == "block":
            self._render_block(buf, rect, shapes)
        else:
            self._render_char(buf, rect, shapes)
        for label in self.shapes:
            if isinstance(label, Label):
                buf.put(rect.x + label.x, rect.y + label.y, label.text, label.style.cell, rect)

    def _inside(self, shapes: list[Shape]):
        w, h = self.resolution
        for shape in shapes:
            for x, y in shape.points:
                if 0 <= x < w and 0 <= y < h:
                    yield x, y, shape

    def _render_braille(self, buf: Buffer, rect: Rect, shapes: list[Shape]) -> None:
        dots = BrailleCanvas(self.cols, self.rows)
        colors: dict[Point, Color] = {}
        for x, y, shape in self._inside(shapes):
            dots.set(x, y)
            colors[(x // DOTS_X, y // DOTS_Y)] = shape.color  # the last shape paints the cell
        for (c, r), color in colors.items():
            ch = chr(BRAILLE_BASE + dots.cells[r][c])
            buf.put(rect.x + c, rect.y + r, ch, cell_style(color, None, 0), rect)

    def _render_block(self, buf: Buffer, rect: Rect, shapes: list[Shape]) -> None:
        pixels: dict[Point, Color] = {(x, y): shape.color for x, y, shape in self._inside(shapes)}
        for r in range(self.rows):
            for c in range(self.cols):
                cell = half_block(pixels.get((c, r * HALVES)), pixels.get((c, r * HALVES + 1)))
                if cell is not None:
                    ch, fg, bg = cell
                    buf.put(rect.x + c, rect.y + r, ch, cell_style(fg, bg, 0), rect)

    def _render_char(self, buf: Buffer, rect: Rect, shapes: list[Shape]) -> None:
        cells = {(x, y): shape for x, y, shape in self._inside(shapes)}
        for (x, y), shape in cells.items():
            buf.put(rect.x + x, rect.y + y, shape.char, cell_style(shape.color, None, 0), rect)
