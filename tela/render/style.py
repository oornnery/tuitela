"""Estilos imutáveis: cores, atributos de texto e resolução de cores do tema.

    Style(fg="$primary", bold=True)
    Style.parse("bold $primary on $surface")
    base | Style(dim=True)        # junta dois estilos; o da direita vence

Cores aceitas: "#rrggbb", "#rgb", nome ANSI ("red", "bright_blue"), índice 0-255
ou um token do tema ("$primary", "$muted", ...), resolvido na hora de desenhar.

O modo de cor do terminal é detectado uma vez ("truecolor", "256", "16" ou "none")
e as cores #hex caem para a paleta mais próxima. `TELA_COLOR` ou `set_color_mode` forçam um modo.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from functools import lru_cache
from typing import Union

Color = Union[str, int, None]
CellStyle = tuple  # (fg_sgr | None, bg_sgr | None, flags), mais o link no fim quando houver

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


COLOR_MODES = ("truecolor", "256", "16", "none")
_TRUECOLOR_TERMS = ("truecolor", "24bit")


def detect_color_mode(env: Mapping[str, str], tty: bool) -> str:
    """Modo de cor a partir do ambiente. Fora de um terminal (testes, pipes) fica em truecolor."""
    forced = env.get("TELA_COLOR")
    if forced:
        if forced not in COLOR_MODES:
            raise ValueError(f"TELA_COLOR inválido: {forced!r} (opções: {', '.join(COLOR_MODES)})")
        return forced
    if env.get("NO_COLOR"):
        return "none"
    if not tty:
        return "truecolor"
    if env.get("COLORTERM", "").lower() in _TRUECOLOR_TERMS:
        return "truecolor"
    term = env.get("TERM", "")
    if "256color" in term:
        return "256"
    if term == "dumb":
        return "none"
    return "16"


def _stdout_is_tty() -> bool:
    try:
        return sys.stdout.isatty()
    except (AttributeError, ValueError):  # stdout trocado ou fechado
        return False


_color_mode = detect_color_mode(os.environ, _stdout_is_tty())


def color_mode() -> str:
    """"truecolor", "256", "16" ou "none"."""
    return _color_mode


def set_color_mode(mode: str) -> None:
    """Força o modo de cor (vale para o próximo frame)."""
    global _color_mode
    if mode not in COLOR_MODES:
        raise ValueError(f"modo de cor desconhecido: {mode!r} (opções: {', '.join(COLOR_MODES)})")
    _color_mode = mode
    color_sgr.cache_clear()
    cell_style.cache_clear()


# cores padrão do xterm: base do cálculo da cor mais próxima e da exportação para SVG
XTERM16 = ((0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0), (0, 0, 238), (205, 0, 205), (0, 205, 205),
           (229, 229, 229), (127, 127, 127), (255, 0, 0), (0, 255, 0), (255, 255, 0), (92, 92, 255),
           (255, 0, 255), (0, 255, 255), (255, 255, 255))
_CUBE = (0, 95, 135, 175, 215, 255)
_CUBE_START, _GRAY_START, _GRAY_STEPS = 16, 232, 24


def xterm_rgb(n: int) -> tuple[int, int, int]:
    """Cor (r, g, b) do índice n (0-255) da paleta xterm."""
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
    """Código SGR clássico (30-37, 90-97, 40-47, 100-107) da cor n de 0 a 15."""
    base = (30 if fg else 40) if n < 8 else (90 if fg else 100)
    return str(base + n % 8)


def ansi16_index(code: str) -> int:
    """Inverso de `_ansi16`: '91' -> 9, '44' -> 4."""
    n = int(code)
    return n % 10 + (8 if n >= 90 else 0)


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
    if c is None or _color_mode == "none":
        return None
    if isinstance(c, str) and c.startswith("$"):
        check_color(c)
        c = _palette.get(c[1:])
        if c is None:
            return None
    if isinstance(c, str) and c.startswith("#"):
        return _hex_sgr(_rgb(c), fg)
    if isinstance(c, str):
        if c not in _NAMED:
            raise ValueError(f"cor inválida: {c!r}")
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
    # sem link a célula fica com 3 itens: menos memória e quem desempacota 3 continua valendo
    cs = (color_sgr(fg, True), color_sgr(bg, False), flags)
    return cs if link is None else (*cs, link)


def cell_link(cs: CellStyle) -> str | None:
    """URL (OSC 8) de uma célula, se tiver."""
    return cs[3] if len(cs) > 3 else None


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
    """URL sem caracteres de controle, ou None se o esquema não for http, https ou mailto."""
    clean = url.translate(_CONTROL).strip()
    return clean if clean.lower().startswith(_LINK_SCHEMES) else None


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
    link: str | None = None

    def __post_init__(self) -> None:
        check_color(self.fg)
        check_color(self.bg)
        if self.link is not None and safe_link(self.link) != self.link:
            raise ValueError(f"link inválido: {self.link!r} (use http://, https:// ou mailto:, "
                             "sem caracteres de controle; tela.style.safe_link limpa)")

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
