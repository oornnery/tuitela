"""A screen captured by tuitela (`save_frame` to .svg, `to_svg`) drawn back as its cells: each `<rect>` is a run of
background on the cell grid and each `<text>` a run of characters, so the preview is the terminal frame itself."""

from __future__ import annotations

from dataclasses import dataclass
from xml.etree.ElementTree import Element  # nosec B405 - the tree comes from read.parse

from ...render.buffer import Buffer
from ...render.export import CELL_H, CELL_W
from ...render.geometry import Rect
from ...render.style import Style
from ...render.text import str_width
from .read import length, tag

BASELINE = 0.75  # where `to_svg` puts the text baseline inside a cell (a fraction of its height)
GRID_SLACK = 0.05  # how far from the cell grid a coordinate may be (in cells) and still be on it
MONOSPACE = "monospace"
Cell = tuple[str, str | None, str | None, bool]  # character, foreground, background, bold


@dataclass(frozen=True, slots=True)
class Screen:
    width: int
    height: int
    rows: tuple[tuple[Cell, ...], ...]


def _on_grid(value: float, size: float) -> int | None:
    cells = value / size
    near = round(cells)
    return near if abs(cells - near) <= GRID_SLACK else None


def read_screen(root: Element) -> Screen | None:
    """The cells of a tuitela capture, or None when the SVG is something else (drawn as a picture instead)."""
    if MONOSPACE not in (root.get("font-family") or ""):
        return None
    w = _on_grid(length(root.get("width")), CELL_W)
    h = _on_grid(length(root.get("height")), CELL_H)
    if not w or not h:
        return None
    grid: list[list[list]] = [[[" ", None, None, False] for _ in range(w)] for _ in range(h)]
    for el in root.iter():
        name = tag(el)
        if name == "rect" and not _fill_rect(grid, el):
            return None
        if name == "text" and not _put_text(grid, el):
            return None
    return Screen(w, h, tuple(tuple((c[0], c[1], c[2], c[3]) for c in row) for row in grid))


def _fill_rect(grid: list[list[list]], el: Element) -> bool:
    fill = el.get("fill")
    if el.get("width") == "100%":  # the screen's background
        for row in grid:
            for cell in row:
                cell[2] = fill
        return True
    x, y = _on_grid(length(el.get("x")), CELL_W), _on_grid(length(el.get("y")), CELL_H)
    n = _on_grid(length(el.get("width")), CELL_W)
    if x is None or y is None or n is None:
        return False
    if 0 <= y < len(grid):
        for cell in grid[y][max(0, x):x + n]:
            cell[2] = fill
    return True


def _put_text(grid: list[list[list]], el: Element) -> bool:
    x = _on_grid(length(el.get("x")), CELL_W)
    y = _on_grid(length(el.get("y")) - CELL_H * BASELINE, CELL_H)
    if x is None or y is None:
        return False
    if not 0 <= y < len(grid):
        return True
    row, fg, bold = grid[y], el.get("fill"), el.get("font-weight") == "bold"
    for ch in el.text or "":
        width = max(1, str_width(ch))
        if 0 <= x < len(row):
            row[x][0], row[x][1], row[x][3] = ch, fg, bold
        if width > 1 and 0 <= x + 1 < len(row):
            row[x + 1][0] = ""  # the right half of a wide character: nothing of its own to draw
        x += width
    return True


def draw_screen(buf: Buffer, rect: Rect, screen: Screen) -> None:
    """The captured cells at the top left of `rect`, clipped to it."""
    for y, row in enumerate(screen.rows[:rect.h]):
        for x, (ch, fg, bg, bold) in enumerate(row[:rect.w]):
            if ch:  # "" is the right half of the wide character before it
                buf.put(rect.x + x, rect.y + y, ch, Style(fg=fg, bg=bg, bold=bold).cell, rect)
