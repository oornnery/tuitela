"""Immutable styles: colors, text attributes and theme color resolution.

    Style(fg="$primary", bold=True)
    Style.parse("bold $primary on $surface")
    base | Style(dim=True)        # merges two styles; the right one wins

Accepted colors: "#rrggbb", "#rgb", ANSI name ("red", "bright_blue"), index 0-255
or a theme token ("$primary", "$muted", ...), resolved at draw time.

The terminal color mode is detected once ("truecolor", "256", "16" or "none")
and #hex colors fall back to the nearest palette. `TUITELA_COLOR` or `set_color_mode` force a mode.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from functools import lru_cache
from typing import Any, Union, cast, get_args

from .options import Border, ColorMode

Color = Union[str, int, None]
CellStyle = tuple[Union[str, None], Union[str, None], int, Union[str, None]]  # (fg_sgr, bg_sgr, flags, link)

BOLD, DIM, ITALIC, UNDERLINE, REVERSE, STRIKE = 1, 2, 4, 8, 16, 32
_FLAG_SGR = ((BOLD, "1"), (DIM, "2"), (ITALIC, "3"), (UNDERLINE, "4"), (REVERSE, "7"), (STRIKE, "9"))

_NAMED = {
    "black": 0, "red": 1, "green": 2, "yellow": 3, "blue": 4, "magenta": 5,
    "cyan": 6, "white": 7, "gray": 8, "grey": 8, "bright_red": 9,
    "bright_green": 10, "bright_yellow": 11, "bright_blue": 12,
    "bright_magenta": 13, "bright_cyan": 14, "bright_white": 15,
}

# lines under text (tabs, an underlined Input): block glyphs low in the cell, so they keep away from the text above
# (a box-drawing line sits in the middle of its cell)
LOW_LINE = "▁"  # thin, at the bottom
LOW_BAR = "▂"  # thicker: its top edge at three quarters of the cell

# (top-left, top-right, bottom-left, bottom-right, horizontal, vertical)
BORDERS: dict[Border, tuple[str, str, str, str, str, str]] = {
    "rounded": ("╭", "╮", "╰", "╯", "─", "│"),
    "square": ("┌", "┐", "└", "┘", "─", "│"),
    "double": ("╔", "╗", "╚", "╝", "═", "║"),
    "heavy": ("┏", "┓", "┗", "┛", "━", "┃"),
    "ascii": ("+", "+", "+", "+", "-", "|"),
    "dashed": ("┌", "┐", "└", "┘", "╌", "╎"),
    "dotted": ("┌", "┐", "└", "┘", "┈", "┊"),
}

_default_border: Border = "square"


def set_border(kind: Border) -> None:
    """Default border of Panel, Modal, FormField, dialogs and `Box(border=True)`."""
    global _default_border
    if kind not in BORDERS:
        raise ValueError(f"unknown border: {kind!r} (options: {', '.join(BORDERS)})")
    _default_border = kind


def default_border() -> Border:
    return _default_border


_default_solid = False


def set_solid(on: bool) -> None:
    """Default look of the widgets that have two: `True` draws blocks of color (a `Button` with no brackets, the
    marks of `Checkbox`, `RadioGroup`, `Switch` and `Stepper`, the active tab, a filled `Slider`, `Header` and
    `Footer` as bars), dialogs included. A widget's own `solid=` wins."""
    global _default_solid
    _default_solid = on


def default_solid() -> bool:
    return _default_solid


def is_solid(solid: bool | None) -> bool:
    """A widget's `solid=`: its own choice, or the library default when left out."""
    return _default_solid if solid is None else solid


TOKENS = ("bg", "surface", "fg", "muted", "border", "primary", "secondary", "success", "warning", "error")
# the token colors of the default theme (tokyo-night), in TOKENS order: tokens resolve before any theme is set
DEFAULT_COLORS = ("#1a1b26", "#24283b", "#c0caf5", "#737aa2", "#3b4261", "#7aa2f7", "#bb9af7", "#9ece6a", "#e0af68",
                  "#f7768e")
DEFAULT_PALETTE = dict(zip(TOKENS, DEFAULT_COLORS, strict=True))
_palette: dict[str, str] = dict(DEFAULT_PALETTE)
_themed: list[Any] = []  # caches elsewhere that hold resolved colors (see `themed`)


def themed(cache: Any) -> Any:
    """Mark an `lru_cache` function whose results hold resolved colors: a new palette or color mode clears it."""
    _themed.append(cache)
    return cache


def _clear_colors() -> None:
    for cache in (color_sgr, cell_style, *_themed):
        cache.cache_clear()


def use_palette(palette: dict[str, str]) -> None:
    """Replace the token colors ($primary, ...). Use `tuitela.set_theme`, not this function."""
    global _palette
    _palette = dict(palette)
    _clear_colors()


COLOR_MODES = get_args(ColorMode)
_TRUECOLOR_TERMS = ("truecolor", "24bit")


def detect_color_mode(env: Mapping[str, str], tty: bool) -> ColorMode:
    """Color mode from the environment. Outside a terminal (tests, pipes) it stays truecolor."""
    forced = env.get("TUITELA_COLOR")
    if forced:
        if forced not in COLOR_MODES:
            raise ValueError(f"invalid TUITELA_COLOR: {forced!r} (options: {', '.join(COLOR_MODES)})")
        return cast(ColorMode, forced)  # checked just above
    if env.get("NO_COLOR"):
        return "none"
    if not tty:
        return "truecolor"
    if env.get("COLORTERM", "").lower() in _TRUECOLOR_TERMS or env.get("WT_SESSION"):
        return "truecolor"  # WT_SESSION: Windows Terminal, which sets neither COLORTERM nor TERM
    term = env.get("TERM", "")
    if "256color" in term:
        return "256"
    if term == "dumb":
        return "none"
    return "16"


def _stdout_is_tty() -> bool:
    try:
        return sys.stdout.isatty()
    except (AttributeError, ValueError):  # stdout replaced or closed
        return False


_color_mode = detect_color_mode(os.environ, _stdout_is_tty())


def color_mode() -> ColorMode:
    """"truecolor", "256", "16" or "none"."""
    return _color_mode


def set_color_mode(mode: ColorMode) -> None:
    """Force the color mode (applies from the next frame)."""
    global _color_mode
    if mode not in COLOR_MODES:
        raise ValueError(f"unknown color mode: {mode!r} (options: {', '.join(COLOR_MODES)})")
    _color_mode = mode
    _clear_colors()


# default xterm colors: basis for the nearest-color lookup and the SVG export
XTERM16 = ((0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0), (0, 0, 238), (205, 0, 205), (0, 205, 205),
           (229, 229, 229), (127, 127, 127), (255, 0, 0), (0, 255, 0), (255, 255, 0), (92, 92, 255),
           (255, 0, 255), (0, 255, 255), (255, 255, 255))
_CUBE = (0, 95, 135, 175, 215, 255)
_CUBE_START, _GRAY_START, _GRAY_STEPS = 16, 232, 24


def xterm_rgb(n: int) -> tuple[int, int, int]:
    """Color (r, g, b) of index n (0-255) of the xterm palette."""
    if n < _CUBE_START:
        return XTERM16[n]
    if n < _GRAY_START:
        n -= _CUBE_START
        return _CUBE[n // 36], _CUBE[n // 6 % 6], _CUBE[n % 6]
    v = 8 + (n - _GRAY_START) * 10
    return v, v, v


def _distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> int:
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=True))


def _nearest_256(rgb: tuple[int, int, int]) -> int:
    idx = [min(range(6), key=lambda i: abs(_CUBE[i] - v)) for v in rgb]
    cube = _CUBE_START + 36 * idx[0] + 6 * idx[1] + idx[2]
    level = min(_GRAY_STEPS - 1, max(0, round((sum(rgb) / 3 - 8) / 10)))
    gray = _GRAY_START + level
    return min((cube, gray), key=lambda n: _distance(xterm_rgb(n), rgb))


def _nearest_16(rgb: tuple[int, int, int]) -> int:
    return min(range(16), key=lambda n: _distance(XTERM16[n], rgb))


def _ansi16(n: int, fg: bool) -> str:
    """Classic SGR code (30-37, 90-97, 40-47, 100-107) of color n from 0 to 15."""
    base = (30 if fg else 40) if n < 8 else (90 if fg else 100)
    return str(base + n % 8)


def ansi16_index(code: str) -> int:
    """Inverse of `_ansi16`: '91' -> 9, '44' -> 4."""
    n = int(code)
    return n % 10 + (8 if n >= 90 else 0)


def hex_rgb(c: str) -> tuple[int, int, int]:
    h = c[1:]
    if len(h) == 3:
        h = "".join(x * 2 for x in h)
    if len(h) != 6:
        raise ValueError(f"invalid color: {c!r}")
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        raise ValueError(f"invalid color: {c!r}") from None


@lru_cache(maxsize=512)
def check_color(c: Color) -> Color:
    """Validate a color without resolving tokens (the theme may change later)."""
    if c is None:
        return c
    if isinstance(c, int):
        if not 0 <= c <= 255:
            raise ValueError(f"invalid color: {c!r} (use 0-255)")
        return c
    if c.startswith("$"):
        if c[1:] not in TOKENS:
            raise ValueError(f"unknown theme token: {c!r} (options: {', '.join('$' + t for t in TOKENS)})")
        return c
    if c.startswith("#"):
        hex_rgb(c)
        return c
    if c not in _NAMED:
        raise ValueError(f"invalid color: {c!r}")
    return c


@lru_cache(maxsize=1024)
def color_sgr(c: Color, fg: bool) -> str | None:
    if c is None or _color_mode == "none":
        return None
    if isinstance(c, str) and c.startswith("$"):
        check_color(c)
        c = _palette.get(c[1:])
        if c is None:
            return None
    if isinstance(c, str) and c.startswith("#"):
        return _hex_sgr(hex_rgb(c), fg)
    if isinstance(c, str):
        if c not in _NAMED:
            raise ValueError(f"invalid color: {c!r}")
        c = _NAMED[c]
    if _color_mode == "16":
        return _ansi16(c if c < _CUBE_START else _nearest_16(xterm_rgb(c)), fg)
    return f"{'38' if fg else '48'};5;{c}"


def _hex_sgr(rgb: tuple[int, int, int], fg: bool) -> str:
    if _color_mode == "16":
        return _ansi16(_nearest_16(rgb), fg)
    base = "38" if fg else "48"
    if _color_mode == "256":
        return f"{base};5;{_nearest_256(rgb)}"
    return f"{base};2;{rgb[0]};{rgb[1]};{rgb[2]}"


@lru_cache(maxsize=4096)
def cell_style(fg: Color, bg: Color, flags: int, link: str | None = None) -> CellStyle:
    return color_sgr(fg, True), color_sgr(bg, False), flags, link


def cell_link(cs: CellStyle) -> str | None:
    """URL (OSC 8) of a cell, if any."""
    return cs[3]


@lru_cache(maxsize=4096)
def sgr(cs: CellStyle) -> str:
    fg, bg, flags = cs[0], cs[1], cs[2]
    parts = ["0"]
    if fg:
        parts.append(fg)
    if bg:
        parts.append(bg)
    for bit, code in _FLAG_SGR:
        if flags & bit:
            parts.append(code)
    return "\x1b[" + ";".join(parts) + "m"


_LINK_SCHEMES = ("http://", "https://", "mailto:")
_CONTROL = dict.fromkeys(list(range(0x20)) + list(range(0x7F, 0xA0)))


def safe_link(url: str) -> str | None:
    """URL without control characters, or None if the scheme is not http, https or mailto."""
    clean = url.translate(_CONTROL).strip()
    return clean if clean.lower().startswith(_LINK_SCHEMES) else None


_FLAG_FIELDS = (("bold", BOLD), ("dim", DIM), ("italic", ITALIC), ("underline", UNDERLINE),
                ("reverse", REVERSE), ("strike", STRIKE))
_ALIASES = {"b": "bold", "i": "italic", "u": "underline", "s": "strike", "d": "dim"}


@dataclass(frozen=True, slots=True)
class Style:
    """Color and text attributes. None fields do not change what is underneath."""

    fg: Color = None
    bg: Color = None
    bold: bool | None = None
    dim: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    reverse: bool | None = None
    strike: bool | None = None
    link: str | None = None

    def __post_init__(self) -> None:
        check_color(self.fg)
        check_color(self.bg)
        if self.link is not None and safe_link(self.link) != self.link:
            raise ValueError(f"invalid link: {self.link!r} (use http://, https:// or mailto:, "
                             "without control characters; tuitela.style.safe_link cleans it)")

    def __or__(self, other: StyleLike) -> Style:
        o = as_style(other)
        if o == EMPTY:
            return self
        if self == EMPTY:
            return o
        return _merge(self, o)

    def __ror__(self, other: StyleLike) -> Style:
        return as_style(other) | self

    @property
    def flags(self) -> int:
        return _flags(self)

    @property
    def cell(self) -> CellStyle:
        return cell_style(self.fg, self.bg, _flags(self), self.link)

    @staticmethod
    def parse(spec: str) -> Style:
        """'bold $primary on $surface', 'dim strike', '#ff0000', 'not bold'."""
        return _parse(spec)


StyleLike = Union[Style, str, None]


@lru_cache(maxsize=2048)
def _flags(s: Style) -> int:
    return sum(bit for name, bit in _FLAG_FIELDS if getattr(s, name))


@lru_cache(maxsize=2048)
def _merge(a: Style, b: Style) -> Style:
    changes = {f.name: getattr(b, f.name) for f in fields(b) if getattr(b, f.name) is not None}
    return replace(a, **changes)


_PREFIXES = {"on": "color", "not": "attribute"}  # a word that changes the next one, and what that one must be


def _prefixed(spec: str, prefix: str, word: str) -> tuple[str, Any]:
    """The Style field and value of `on <color>` (the background) or `not <attribute>` (it turned off)."""
    if prefix == "on":
        return "bg", check_color(word)
    attr = _ALIASES.get(word, word)
    if attr not in dict(_FLAG_FIELDS):
        raise ValueError(f"style {spec!r}: unknown attribute {word!r}")
    return attr, False


@lru_cache(maxsize=1024)
def _parse(spec: str) -> Style:
    kw: dict[str, Any] = {}
    words = spec.split()
    i = 0
    while i < len(words):
        w = words[i]
        name = _ALIASES.get(w, w)
        if name in _PREFIXES:  # "on <color>" and "not <attribute>" take the next word
            if i + 1 >= len(words):
                raise ValueError(f"style {spec!r}: missing {_PREFIXES[name]} after {name!r}")
            field, value = _prefixed(spec, name, words[i + 1])
            kw[field] = value
            i += 2
            continue
        if name in dict(_FLAG_FIELDS):
            kw[name] = True
        else:
            kw["fg"] = check_color(int(w) if w.isdigit() else w)
        i += 1
    return Style(**kw)


def as_style(s: StyleLike) -> Style:
    if s is None:
        return EMPTY
    if isinstance(s, Style):
        return s
    if isinstance(s, str):
        return _parse(s)
    raise TypeError(f"invalid style: {s!r} (use Style, str or None)")


EMPTY = Style()
