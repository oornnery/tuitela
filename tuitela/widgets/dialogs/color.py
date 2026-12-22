"""Color picker dialog: a swatch grid and a generated palette.

return m, pick_color("#7aa2f7", on_pick=set_color)     # set_color(m, "#rrggbb")
"""

from __future__ import annotations

import colorsys
import re
from collections.abc import Callable

from ...core.effects import FocusOn, Pop, Push, answer, dialog, focus
from ...core.keys import Click, Paste
from ...core.state import Field, Model, clamp
from ...core.update import Update
from ...layout.overlay import Modal
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import Node, Row, Text
from ...render.style import Style
from ...render.theme import current_theme
from ..frame.footer import Help
from ..input.field import Input
from .keys import Keys, KeyTable

# ---------------------------------------------------------------- color

HUES = 12
LIGHTNESS = (0.2, 0.35, 0.5, 0.65, 0.8)
SATURATION = 0.75
THEME_TOKENS = ("$primary", "$secondary", "$success", "$warning", "$error", "$fg", "$muted", "$border",
                "$surface", "$bg")
SWATCH = 3  # columns per swatch: 2 of color + 1 of space
COLOR_DIALOG_WIDTH = HUES * SWATCH + 16
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
HEX_DIGITS = 6
PREVIEW = " " * 4
PALETTE_STEPS = 3  # darker and lighter shades on each side of the color
HUE_STEP = 1 / 24  # 15 degrees
TONE_STEP = 0.05  # saturation and lightness
ADJUST = {"h": (-HUE_STEP, 0, 0), "H": (HUE_STEP, 0, 0), "s": (0, -TONE_STEP, 0), "S": (0, TONE_STEP, 0),
          "l": (0, 0, -TONE_STEP), "L": (0, 0, TONE_STEP)}  # key: (hue, saturation, lightness) change
COLOR_MOVES = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}
COLOR_KEYS = KeyTable((*((k, "move", d) for k, d in COLOR_MOVES.items()),
                       *((k, "adjust", d) for k, d in ADJUST.items()),
                       ("#", "type"), ("enter", "pick"), (" ", "pick")))
SWATCH_TAG = "color"  # the click targets of the swatches: (SWATCH_TAG, row, column)


def _hex(r: float, g: float, b: float) -> str:
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def _hls(color: str) -> tuple[float, float, float]:
    return colorsys.rgb_to_hls(*(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)))


def color_grid() -> tuple[tuple[str, ...], ...]:
    """Color rows: hue x lightness, a row of grays and the theme tokens."""
    hues = tuple(tuple(_hex(*colorsys.hls_to_rgb(h / HUES, light, SATURATION)) for h in range(HUES))
                 for light in LIGHTNESS)
    grays = tuple(_hex(v, v, v) for v in (i / (HUES - 1) for i in range(HUES)))
    return (*hues, grays, THEME_TOKENS)


def resolve_color(color: str) -> str:
    """A theme token ("$primary") becomes the current theme's #rrggbb; #rrggbb stays the same."""
    return current_theme().palette()[color[1:]] if color.startswith("$") else color


def adjust_color(color: str, hue: float = 0, saturation: float = 0, lightness: float = 0) -> str:
    """`color` with its hue turned (fraction of the wheel) and saturation/lightness shifted (clamped to 0..1)."""
    h, light, sat = _hls(resolve_color(color))
    light, sat = min(1, max(0, light + lightness)), min(1, max(0, sat + saturation))
    return _hex(*colorsys.hls_to_rgb((h + hue) % 1, light, sat))


def palette_from(color: str, steps: int = PALETTE_STEPS) -> tuple[str, ...]:
    """Shades of `color`, darkest to lightest (`steps` on each side, the color itself in the middle), then its
    complement. A theme token is resolved first.

        palette_from("#7aa2f7", steps=2)    # (2 darker, "#7aa2f7", 2 lighter, complement)
    """
    base = resolve_color(color).lower()
    if not HEX_COLOR.fullmatch(base):
        raise ValueError(f"palette_from: expected a #rrggbb color or a theme token (got {color!r})")
    if steps < 0:
        raise ValueError(f"palette_from: steps must be >= 0 (got {steps})")
    _, light, _ = _hls(base)
    darker = tuple(adjust_color(base, lightness=-light * k / (steps + 1)) for k in range(steps, 0, -1))
    lighter = tuple(adjust_color(base, lightness=(1 - light) * k / (steps + 1)) for k in range(1, steps + 1))
    return (*darker, base, *lighter, adjust_color(base, hue=0.5))


class _Swatches(Node):
    """Swatch grid; the highlighted one sits between [ ]. Each swatch is a target `(id, row, column)`."""

    __slots__ = ("col", "grid", "row")
    own_targets = True

    def __init__(self, grid: tuple[tuple[str, ...], ...], row: int, col: int, **layout) -> None:
        super().__init__(**layout)
        self.grid, self.row, self.col = grid, row, col

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, max(len(r) for r in self.grid) * SWATCH + 1), len(self.grid)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        mark = Style(fg="$fg", bold=True).cell
        for r, colors in enumerate(self.grid[: rect.h]):
            y = rect.y + r
            for c, color in enumerate(colors):
                x = rect.x + c * SWATCH + 1
                buf.put(x, y, "  ", Style(bg=color).cell, rect)
                if (r, c) == (self.row, self.col):
                    buf.put(x - 1, y, "[", mark, rect)
                    buf.put(x + 2, y, "]", mark, rect)
                if self.id is not None:
                    buf.regions.append(((self.id, r, c), Rect(x, y, 2, 1)))


class ColorPick(Model):
    """The swatch grid plus a last row, `palette_from(base)`. Moving in the grid makes the marked color the base;
    typing a hex value or adjusting hue/saturation/lightness makes a new base and marks it in the palette row."""

    initial: str
    grid: tuple[tuple[str, ...], ...]
    row: int = 0
    col: int = 0
    base: str = ""
    hex: Field | None = None  # the #rrggbb being typed (None: not typing)
    keys: KeyTable = COLOR_KEYS

    @property
    def rows(self) -> tuple[tuple[str, ...], ...]:
        return (*self.grid, palette_from(self.base))

    @property
    def color(self) -> str:
        return resolve_color(self.rows[self.row][self.col])

    @property
    def typing(self) -> bool:
        return self.hex is not None

    def go(self, row: int, col: int) -> ColorPick:
        row = clamp(row, 0, len(self.grid))
        moved = self.set(row=row, col=clamp(col, 0, len(self.rows[row]) - 1))
        return moved if row == len(self.grid) else moved.set(base=moved.color)  # the palette keeps its base

    def with_base(self, color: str) -> ColorPick:
        """New base color, marked in the middle of the palette row."""
        return self.set(base=color.lower(), row=len(self.grid), col=PALETTE_STEPS)


def _moved(c: ColorPick, delta: tuple[int, int]) -> ColorPick:
    return c.go(c.row + delta[0], c.col + delta[1])


def _adjusted(c: ColorPick, change: tuple[float, float, float]) -> ColorPick:
    return c.with_base(adjust_color(c.color, *change))


def _start_typing(c: ColorPick) -> tuple[ColorPick, FocusOn]:
    return c.set(hex=Field(allowed=r"[0-9a-fA-F]", max_length=HEX_DIGITS)), focus("hex")


def _typed(c: ColorPick, text: str) -> ColorPick:
    return c.with_base(f"#{text}") if len(text) == HEX_DIGITS else c


def _stop_typing(c: ColorPick) -> ColorPick:
    return c.set(hex=None)


def _pasted(c: ColorPick, paste: Paste) -> ColorPick | None:
    text = paste.text.strip()
    return c.with_base(text) if HEX_COLOR.fullmatch(text) else None


def _picked(c: ColorPick) -> tuple[ColorPick, Pop]:
    return c, answer("pick", c.color)


def _clicked(c: ColorPick, click: Click) -> tuple[ColorPick, Pop]:
    _, r, col = click.target
    return c, answer("pick", c.go(r, col).color)


_UPDATE = Update()
_UPDATE.on(Paste, unless="typing")(_pasted)
_UPDATE.on(Click, target=(SWATCH_TAG, int, int))(_clicked)


def _hex_line(c: ColorPick) -> Node:
    if c.hex is None:
        return Text(("# ", "bold $primary"), ("type a hex color", "$muted"), wrap=False)
    return Row(Text("# ", style="bold $primary"),
               Input(c.hex, placeholder="rrggbb", width=HEX_DIGITS + 1, on_change=_typed, on_submit=_picked,
                     on_cancel=_stop_typing))


def _view(c: ColorPick) -> Modal:
    color = c.color
    preview = Text(("before ", "$muted"), (PREVIEW, Style(bg=c.initial)), f" {c.initial}   ",
                   ("now ", "$muted"), (PREVIEW, Style(bg=color)), (f" {color}", "bold"), wrap=False)
    keys = ([("enter", "pick"), ("esc", "back")] if c.typing else
            [("←↑↓→", "move"), ("h/H s/S l/L", "hue/sat/light -/+"), ("enter", "pick"), ("esc", "cancel")])
    return Modal(
        _Swatches(c.rows, c.row, c.col, id=SWATCH_TAG),
        Keys(c.keys, on={"move": _moved, "adjust": _adjusted, "type": _start_typing, "pick": _picked}),
        preview,
        _hex_line(c),
        Text(""),
        Help(keys),
        title="Pick a color",
        width=COLOR_DIALOG_WIDTH,
    )


def _find(grid: tuple[tuple[str, ...], ...], color: str) -> tuple[int, int] | None:
    for r, colors in enumerate(grid):
        for c, value in enumerate(colors):
            if resolve_color(value).lower() == color.lower():
                return r, c
    return None


def pick_color(initial: str = "#7aa2f7", *, on_pick: Callable | None = None,
               on_cancel: Callable | None = None) -> Push:
    """Color grid (hue x lightness, grays, theme tokens) and a palette row generated from the marked color.
    `#` types an exact hex value; h/H, s/S and l/L turn hue, saturation and lightness. Calls `on_pick(model, "#rrggbb")`
    or `on_cancel(model)`.
    """
    if not isinstance(initial, str) or not HEX_COLOR.fullmatch(initial):
        raise ValueError(f"pick_color: initial must be a #rrggbb color (got {initial!r})")
    grid, initial = color_grid(), initial.lower()
    found = _find(grid, initial)
    start = ColorPick(initial, grid, base=initial)
    start = start.with_base(initial) if found is None else start.set(row=found[0], col=found[1])
    return dialog(start, _view, _UPDATE, on_pick=on_pick, on_cancel=on_cancel)
