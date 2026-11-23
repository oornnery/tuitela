"""Estilos imutáveis: cores, atributos de texto e resolução de cores do tema.

    Style(fg="$primary", bold=True)
    Style.parse("bold $primary on $surface")
    base | Style(dim=True)        # junta dois estilos; o da direita vence

Cores aceitas: "#rrggbb", "#rgb", nome ANSI ("red", "bright_blue"), índice 0-255
ou um token do tema ("$primary", "$muted", ...), resolvido na hora de desenhar.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from functools import lru_cache
from typing import Union

Color = Union[str, int, None]
CellStyle = tuple  # (fg_sgr | None, bg_sgr | None, flags)

BOLD, DIM, ITALIC, UNDERLINE, REVERSE, STRIKE = 1, 2, 4, 8, 16, 32
_FLAG_SGR = ((BOLD, "1"), (DIM, "2"), (ITALIC, "3"), (UNDERLINE, "4"), (REVERSE, "7"), (STRIKE, "9"))

_NAMED = {
    "black": 0, "red": 1, "green": 2, "yellow": 3, "blue": 4, "magenta": 5,
    "cyan": 6, "white": 7, "gray": 8, "grey": 8, "bright_red": 9,
    "bright_green": 10, "bright_yellow": 11, "bright_blue": 12,
    "bright_magenta": 13, "bright_cyan": 14, "bright_white": 15,
}

# (topo-esq, topo-dir, base-esq, base-dir, horizontal, vertical)
BORDERS = {
    "rounded": ("╭", "╮", "╰", "╯", "─", "│"),
    "square": ("┌", "┐", "└", "┘", "─", "│"),
    "double": ("╔", "╗", "╚", "╝", "═", "║"),
    "heavy": ("┏", "┓", "┗", "┛", "━", "┃"),
    "ascii": ("+", "+", "+", "+", "-", "|"),
}

_default_border = "rounded"


def set_border(kind: str) -> None:
    """Borda padrão de Panel, Modal, FormField, diálogos e `Box(border=True)`."""
    global _default_border
    if kind not in BORDERS:
        raise ValueError(f"borda desconhecida: {kind!r} (opções: {', '.join(BORDERS)})")
    _default_border = kind


def default_border() -> str:
    return _default_border


TOKENS = ("bg", "surface", "fg", "muted", "border", "primary", "secondary", "success", "warning", "error")
_palette: dict[str, str] = {}


def use_palette(palette: dict[str, str]) -> None:
    """Troca as cores dos tokens ($primary, ...). Use `tela.set_theme`, não esta função."""
    global _palette
    _palette = dict(palette)
    color_sgr.cache_clear()
    cell_style.cache_clear()


def _rgb(c: str) -> tuple[int, int, int]:
    h = c[1:]
    if len(h) == 3:
        h = "".join(x * 2 for x in h)
    if len(h) != 6:
        raise ValueError(f"cor inválida: {c!r}")
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        raise ValueError(f"cor inválida: {c!r}") from None


@lru_cache(maxsize=512)
def check_color(c: Color) -> Color:
    """Valida uma cor sem resolver tokens (o tema pode mudar depois)."""
    if c is None:
        return c
    if isinstance(c, int):
        if not 0 <= c <= 255:
            raise ValueError(f"cor inválida: {c!r} (use 0-255)")
        return c
    if c.startswith("$"):
        if c[1:] not in TOKENS:
            raise ValueError(f"token de tema desconhecido: {c!r} (opções: {', '.join('$' + t for t in TOKENS)})")
        return c
    if c.startswith("#"):
        _rgb(c)
        return c
    if c not in _NAMED:
        raise ValueError(f"cor inválida: {c!r}")
    return c


@lru_cache(maxsize=1024)
def color_sgr(c: Color, fg: bool) -> str | None:
    if c is None:
        return None
    if isinstance(c, str) and c.startswith("$"):
        check_color(c)
        c = _palette.get(c[1:])
        if c is None:
            return None
    base = "38" if fg else "48"
    if isinstance(c, int):
        return f"{base};5;{c}"
    if c.startswith("#"):
        r, g, b = _rgb(c)
        return f"{base};2;{r};{g};{b}"
    if c in _NAMED:
        return f"{base};5;{_NAMED[c]}"
    raise ValueError(f"cor inválida: {c!r}")


@lru_cache(maxsize=4096)
def cell_style(fg: Color, bg: Color, flags: int) -> CellStyle:
    return (color_sgr(fg, True), color_sgr(bg, False), flags)


@lru_cache(maxsize=4096)
def sgr(cs: CellStyle) -> str:
    fg, bg, flags = cs
    parts = ["0"]
    if fg:
        parts.append(fg)
    if bg:
        parts.append(bg)
    for bit, code in _FLAG_SGR:
        if flags & bit:
            parts.append(code)
    return "\x1b[" + ";".join(parts) + "m"


_FLAG_FIELDS = (("bold", BOLD), ("dim", DIM), ("italic", ITALIC), ("underline", UNDERLINE),
                ("reverse", REVERSE), ("strike", STRIKE))
_ALIASES = {"b": "bold", "i": "italic", "u": "underline", "s": "strike", "d": "dim"}


@dataclass(frozen=True, slots=True)
class Style:
    """Cor e atributos de texto. Campos None não mudam o que está embaixo."""

    fg: Color = None
    bg: Color = None
    bold: bool | None = None
    dim: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    reverse: bool | None = None
    strike: bool | None = None

    def __post_init__(self) -> None:
        check_color(self.fg)
        check_color(self.bg)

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
        return cell_style(self.fg, self.bg, _flags(self))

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


@lru_cache(maxsize=1024)
def _parse(spec: str) -> Style:
    kw: dict[str, object] = {}
    words = spec.split()
    i = 0
    while i < len(words):
        w = words[i]
        name = _ALIASES.get(w, w)
        if name == "on":
            if i + 1 >= len(words):
                raise ValueError(f"estilo {spec!r}: falta a cor depois de 'on'")
            kw["bg"] = check_color(words[i + 1])
            i += 2
            continue
        if name == "not":
            if i + 1 >= len(words):
                raise ValueError(f"estilo {spec!r}: falta o atributo depois de 'not'")
            attr = _ALIASES.get(words[i + 1], words[i + 1])
            if attr not in dict(_FLAG_FIELDS):
                raise ValueError(f"estilo {spec!r}: atributo desconhecido {words[i + 1]!r}")
            kw[attr] = False
            i += 2
            continue
        if name in dict(_FLAG_FIELDS):
            kw[name] = True
        else:
            kw["fg"] = check_color(int(w) if w.isdigit() else w)
        i += 1
    return Style(**kw)  # type: ignore[arg-type]


def as_style(s: StyleLike) -> Style:
    if s is None:
        return EMPTY
    if isinstance(s, Style):
        return s
    if isinstance(s, str):
        return _parse(s)
    raise TypeError(f"estilo inválido: {s!r} (use Style, str ou None)")


EMPTY = Style()
