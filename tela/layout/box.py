"""Caixas: Box, Panel, Collapsible e Rule."""

from __future__ import annotations

from functools import lru_cache

from ..render.buffer import Buffer, mix_sgr
from ..render.node import Child, Node, Rect, Text, as_node
from ..render.style import BORDERS, DIM, CellStyle, Style, StyleLike, _rgb, as_style, default_border
from ..render.text import str_width, truncate
from ..render.theme import current_theme
from .stack import Col

FADE = 0.4  # quanto o conteúdo de um Panel(dim=True) se aproxima do fundo


def _box_values(v) -> tuple[int, int, int, int]:
    if isinstance(v, int):
        return (v,) * 4
    if len(v) == 2:
        return (v[0], v[1], v[0], v[1])
    if len(v) == 4:
        return tuple(v)  # type: ignore[return-value]
    raise ValueError("padding: use 1, 2 ou 4 valores (como no CSS)")


def _child(children: tuple[Child, ...]) -> Node | None:
    if not children:
        return None
    if len(children) == 1:
        return as_node(children[0])
    return Col(*children)


class Box(Node):
    """Borda, padding, título e fundo em volta de um filho."""

    __slots__ = ("border", "border_style", "child", "padding", "title", "title_align", "title_style")

    def __init__(
        self,
        *children: Child,
        style: StyleLike = None,
        border: str | bool | None = None,
        border_style: StyleLike = None,
        padding=0,
        title: str | Text | None = None,
        title_style: StyleLike = "bold",
        title_align: str = "left",
        **layout,
    ) -> None:
        super().__init__(style, **layout)
        if border is True:
            border = default_border()
        elif border is False:
            border = None
        if border is not None and border not in BORDERS:
            raise ValueError(f"borda desconhecida: {border!r} (opções: {', '.join(BORDERS)})")
        self.child = _child(children)
        self.border = border
        self.border_style = as_style(border_style)
        self.padding = _box_values(padding)
        self.title = title
        self.title_style = as_style(title_style)
        self.title_align = title_align

    def _extras(self) -> tuple[int, int, int, int]:
        b = 1 if self.border else 0
        top, right, bottom, left = self.padding
        return top + b, right + b, bottom + b, left + b

    def _measure(self, max_w: int) -> tuple[int, int]:
        t, r, b, left = self._extras()
        cw, ch = self.child.measure(max(0, max_w - left - r)) if self.child else (0, 0)
        if self.title is not None and self.border:
            cw = max(cw, self._title_width() + 4)
        return cw + left + r, ch + t + b

    def _title_width(self) -> int:
        t = self.title
        return str_width(t if isinstance(t, str) else t.plain) + 2  # type: ignore[union-attr]

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cell = self.style.cell
        buf.fill(rect, " ", cell)
        if self.border and rect.w >= 2 and rect.h >= 2:
            self._draw_border(buf, rect)
        if self.child is not None:
            self.child.render(buf, rect.inset(*self._extras()))

    def _draw_border(self, buf: Buffer, rect: Rect) -> None:
        tl, tr, bl, br, hz, vt = BORDERS[self.border]  # type: ignore[index]
        bc = (self.style | self.border_style).cell
        x, y, w, h = rect
        buf.put(x, y, tl + hz * (w - 2) + tr, bc, rect)
        buf.put(x, y + h - 1, bl + hz * (w - 2) + br, bc, rect)
        for yy in range(y + 1, y + h - 1):
            buf.put(x, yy, vt, bc, rect)
            buf.put(x + w - 1, yy, vt, bc, rect)
        if self.title is None or w < 6:
            return
        title = self.title if isinstance(self.title, Text) else Text(self.title)
        tw = min(self._title_width() - 2, w - 6)
        free = w - 6 - tw
        tx = x + 3 + {"left": 0, "center": free // 2, "right": free}.get(self.title_align, 0)
        line = Rect(tx - 1, y, tw + 2, 1)
        buf.fill(line, " ", bc)
        Text(title, style=self.style | self.title_style, wrap=False).render(buf, Rect(tx, y, tw, 1))


@lru_cache(maxsize=4096)
def _fade_cell(cs: CellStyle, bg_hex: str) -> CellStyle:
    """Frente da célula misturada com o fundo do tema (mesma conta de `anim.blend`); sem truecolor, ganha DIM."""
    faded = mix_sgr(cs[0], _rgb(bg_hex), FADE)
    if faded is None:
        return (cs[0], cs[1], cs[2] | DIM) + cs[3:]
    return (faded, *cs[1:])


class Panel(Box):
    """Caixa com borda arredondada, título e destaque quando focada.

        Panel(lista, title="Tarefas", focused=True, grow=1)
        Panel(lista, title="Log", dim=True)     # painel inativo: conteúdo apagado

    `dim=True` mistura a cor do texto com `$bg` (40%), como `blend(cor, "$bg", 0.4)`.
    """

    __slots__ = ("dim",)

    def __init__(
        self,
        *children: Child,
        title: str | Text | None = None,
        focused: bool = False,
        dim: bool = False,
        border: str | bool = True,
        padding=(0, 1),
        style: StyleLike = None,
        **kwargs,
    ) -> None:
        kwargs.setdefault("border_style", "$primary" if focused else "$border")
        kwargs.setdefault("title_style", "bold $primary" if focused else "bold $fg")
        super().__init__(*children, style=style, border=border, padding=padding, title=title, **kwargs)
        self.dim = dim

    def _render(self, buf: Buffer, rect: Rect) -> None:
        super()._render(buf, rect)
        if self.dim:
            bg_hex = current_theme().bg
            buf.recolor(rect.inset(*self._extras()), lambda cs: _fade_cell(cs, bg_hex))


class Collapsible(Node):
    """Seção que abre e fecha. O cabeçalho é clicável: `Click(target=id)` (passe `id=`).

        Collapsible("Detalhes", corpo, open=m.aberto, id="detalhes")
    """

    __slots__ = ("body", "open", "summary", "title")

    def __init__(self, title: str | Text, *body: Child, open: bool = False, summary: str | None = None,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.title = title
        self.body = _child(body)
        self.open = open
        self.summary = summary

    def _header(self) -> Text:
        icon = ("▾ " if self.open else "▸ ", "$primary")
        title = self.title if isinstance(self.title, Text) else Text(self.title, style="bold")
        tail = [] if self.open or not self.summary else [(f"  {self.summary}", "$muted")]
        return Text(icon, title, *tail, style=self.style, wrap=False)

    def _measure(self, max_w: int) -> tuple[int, int]:
        hw, hh = self._header().measure(max_w)
        if not self.open or self.body is None:
            return hw, hh
        bw, bh = self.body.measure(max(0, max_w - 2))
        return max(hw, bw + 2), hh + bh

    def render(self, buf: Buffer, rect: Rect) -> None:
        if rect.w <= 0 or rect.h <= 0:
            return
        header = Rect(rect.x, rect.y, rect.w, 1)
        if self.id is not None:
            buf.regions.append((self.id, header))
        self._header().render(buf, header)
        if self.open and self.body is not None and rect.h > 1:
            self.body.render(buf, Rect(rect.x + 2, rect.y + 1, max(0, rect.w - 2), rect.h - 1))


class Rule(Node):
    """Linha horizontal, com título opcional."""

    __slots__ = ("char", "title")

    def __init__(self, title: str | None = None, *, style: StyleLike = "$border", char: str = "─", **layout) -> None:
        super().__init__(style, **layout)
        self.title = title
        self.char = char

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cell = self.style.cell
        buf.put(rect.x, rect.y, self.char * rect.w, cell, rect)
        if self.title:
            t = truncate(f" {self.title} ", max(0, rect.w - 4))
            buf.put(rect.x + 2, rect.y, t, (self.style | Style(bold=True)).cell, rect)


# atalho em minúsculas para montar a view com menos ruído
box = Box
