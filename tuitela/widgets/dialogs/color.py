"""Color picker dialog: a swatch grid and a generated palette.

return m, pick_color("#7aa2f7", on_pick=set_color)     # set_color(m, "#rrggbb")
"""

from __future__ import annotations

import colorsys
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from ...core.effects import OpenDialog, Reply, answer
from ...core.keys import Click, Key, Paste
from ...core.state import Field, clamp
from ...layout.overlay import Modal
from ...layout.stack import row
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import Node, Text
from ...render.style import Style
from ...render.theme import current_theme
from ..frame.footer import Help
from ..input.field import Input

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


@dataclass(frozen=True)
class ColorDialog:
    """The swatch grid plus a last row, `palette_from(base)`. Moving in the grid makes the marked color the base;
    typing a hex value or adjusting hue/saturation/lightness makes a new base and marks it in the palette row."""

    initial: str
    reply: Reply
    grid: tuple[tuple[str, ...], ...]
    row: int = 0
    col: int = 0
    base: str = ""
    hex: Field | None = None  # the #rrggbb being typed (None: not typing)

    @property
    def rows(self) -> tuple[tuple[str, ...], ...]:
        return (*self.grid, palette_from(self.base))

    @property
    def color(self) -> str:
        return resolve_color(self.rows[self.row][self.col])

    def _go(self, row: int, col: int) -> ColorDialog:
        row = clamp(row, 0, len(self.grid))
        moved = replace(self, row=row, col=clamp(col, 0, len(self.rows[row]) - 1))
        return moved if row == len(self.grid) else replace(moved, base=moved.color)  # the palette keeps its base

    def _with_base(self, color: str) -> ColorDialog:
        """New base color, marked in the middle of the palette row."""
        return replace(self, base=color.lower(), row=len(self.grid), col=PALETTE_STEPS)

    def _typing(self, hex: Field, ev: Any):
        match ev:
            case Key(name="esc"):
                return replace(self, hex=None), []
            case Key(name="enter"):
                return None, answer(self.reply, "pick", self.color)
        if not hex.handles(ev):
            return self, []
        typed = hex.handle(ev)
        done = self._with_base(f"#{typed.value}") if len(typed.value) == HEX_DIGITS else self
        return replace(done, hex=typed), []

    def handle(self, ev: Any):
        if self.hex is not None:
            return self._typing(self.hex, ev)
        match ev:
            case Key(name=name) if name in COLOR_MOVES:
                dr, dc = COLOR_MOVES[name]
                return self._go(self.row + dr, self.col + dc), []
            case Key(name=name) if name in ADJUST:
                return self._with_base(adjust_color(self.color, *ADJUST[name])), []
            case Key(name="#"):
                return replace(self, hex=Field(allowed=r"[0-9a-fA-F]", max_length=HEX_DIGITS)), []
            case Paste(text=text) if HEX_COLOR.fullmatch(text.strip()):
                return self._with_base(text.strip()), []
            case Key(name="enter" | " "):
                return None, answer(self.reply, "pick", self.color)
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, answer(self.reply, "cancel")
            case Click(target=("color", int(r), int(c))):
                return None, answer(self.reply, "pick", self._go(r, c).color)
        return self, []

    def _hex_line(self) -> Node:
        if self.hex is None:
            return Text(("# ", "bold $primary"), ("type a hex color", "$muted"), wrap=False)
        return row(Text("# ", style="bold $primary"), Input(self.hex, placeholder="rrggbb", width=HEX_DIGITS + 1))

    def view(self) -> Node:
        color = self.color
        preview = Text(("before ", "$muted"), (PREVIEW, Style(bg=self.initial)), f" {self.initial}   ",
                       ("now ", "$muted"), (PREVIEW, Style(bg=color)), (f" {color}", "bold"), wrap=False)
        keys = ([("enter", "pick"), ("esc", "back")] if self.hex is not None else
                [("←↑↓→", "move"), ("h/H s/S l/L", "hue/sat/light -/+"), ("enter", "pick"), ("esc", "cancel")])
        return Modal(
            _Swatches(self.rows, self.row, self.col, id="color"),
            Text(""),
            preview,
            self._hex_line(),
            Text(""),
            Help(keys),
            title="Pick a color",
            width=COLOR_DIALOG_WIDTH,
            id="dialog",
        )


def _find(grid: tuple[tuple[str, ...], ...], color: str) -> tuple[int, int] | None:
    for r, colors in enumerate(grid):
        for c, value in enumerate(colors):
            if resolve_color(value).lower() == color.lower():
                return r, c
    return None


def pick_color(initial: str = "#7aa2f7", *, on_pick: Callable | None = None,
               on_cancel: Callable | None = None) -> OpenDialog:
    """Color grid (hue x lightness, grays, theme tokens) and a palette row generated from the marked color.
    `#` types an exact hex value; h/H, s/S and l/L turn hue, saturation and lightness. Calls `on_pick(model, "#rrggbb")`
    or `on_cancel(model)`.
    """
    if not isinstance(initial, str) or not HEX_COLOR.fullmatch(initial):
        raise ValueError(f"pick_color: initial must be a #rrggbb color (got {initial!r})")
    grid, initial = color_grid(), initial.lower()
    found = _find(grid, initial)
    dialog = ColorDialog(initial, Reply(on_pick=on_pick, on_cancel=on_cancel), grid, base=initial)
    return OpenDialog(dialog._with_base(initial) if found is None else replace(dialog, row=found[0], col=found[1]))
