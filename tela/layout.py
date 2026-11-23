"""Nós de layout: caixas, painéis, linhas/colunas, grid, camadas, modal e rolagem."""

from __future__ import annotations

from collections.abc import Hashable

from .buffer import Buffer
from .node import Child, Node, Rect, Text, as_node
from .style import BORDERS, Style, StyleLike, as_style, default_border
from .text import str_width, truncate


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
        t, r, bo, l = self.padding
        return t + b, r + b, bo + b, l + b

    def _measure(self, max_w: int) -> tuple[int, int]:
        t, r, b, l = self._extras()
        cw, ch = self.child.measure(max(0, max_w - l - r)) if self.child else (0, 0)
        if self.title is not None and self.border:
            cw = max(cw, self._title_width() + 4)
        return cw + l + r, ch + t + b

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


class Panel(Box):
    """Caixa com borda arredondada, título e destaque quando focada.

        Panel(lista, title="Tarefas", focused=True, grow=1)
    """

    __slots__ = ()

    def __init__(
        self,
        *children: Child,
        title: str | Text | None = None,
        focused: bool = False,
        border: str | bool = True,
        padding=(0, 1),
        style: StyleLike = None,
        **kwargs,
    ) -> None:
        kwargs.setdefault("border_style", "$primary" if focused else "$border")
        kwargs.setdefault("title_style", "bold $primary" if focused else "bold $fg")
        super().__init__(*children, style=style, border=border, padding=padding, title=title, **kwargs)


CROSS = ("stretch", "start", "center", "end")


class Stack(Node):
    """Linha ou coluna. Filhos com grow dividem o espaço que sobra.

    `align` posiciona os filhos no outro eixo: "stretch" (ocupam tudo, padrão), "start", "center" ou "end".
    """

    __slots__ = ("align", "children", "gap", "horizontal")

    def __init__(self, children, horizontal: bool, gap: int = 0, style: StyleLike = None, *,
                 align: str = "stretch", **layout) -> None:
        super().__init__(style, **layout)
        if align not in CROSS:
            raise ValueError(f"align: {', '.join(CROSS)}")
        self.children = [as_node(c) for c in children]
        self.horizontal = horizontal
        self.gap = gap
        self.align = align

    def _measure(self, max_w: int) -> tuple[int, int]:
        kids = self.children
        gaps = self.gap * max(0, len(kids) - 1)
        w = h = 0
        if self.horizontal:
            # como no _sizes: filhos fixos primeiro; os com grow dividem o que sobra
            remaining = max_w - gaps
            for c in kids:
                if not c.grow:
                    cw, ch = c.measure(max(0, remaining))
                    w, h, remaining = w + cw, max(h, ch), remaining - cw
            total_grow = sum(c.grow for c in kids)
            free = max(0, remaining)
            for c in kids:
                if c.grow:
                    cw, ch = c.measure(free * c.grow // total_grow)
                    w, h = w + cw, max(h, ch)
            return w + gaps, h
        for c in kids:
            cw, ch = c.measure(max_w)
            w = max(w, cw)
            h += ch
        return w, h + gaps

    def _sizes(self, rect: Rect) -> list[int]:
        main = rect.w if self.horizontal else rect.h
        kids = self.children
        gaps = self.gap * max(0, len(kids) - 1)
        sizes: list[int] = []
        used = total_grow = 0
        remaining = main - gaps
        for c in kids:
            if c.grow:
                sizes.append(-c.grow)
                total_grow += c.grow
                continue
            if self.horizontal:
                n = c.measure(max(0, remaining))[0]
                remaining -= n
            else:
                n = c.measure(rect.w)[1]
            sizes.append(n)
            used += n
        if total_grow:
            free = max(0, main - gaps - used)
            last = max(i for i, s in enumerate(sizes) if s < 0)
            given = 0
            for i, s in enumerate(sizes):
                if s < 0:
                    share = free - given if i == last else free * (-s) // total_grow
                    if self.horizontal and kids[i].max_width is not None:
                        share = min(share, kids[i].max_width)
                    sizes[i] = share
                    given += share
        return sizes

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        pos = rect.x if self.horizontal else rect.y
        end = pos + (rect.w if self.horizontal else rect.h)
        for c, size in zip(self.children, self._sizes(rect)):
            n = min(size, end - pos)
            if n <= 0:
                break
            c.render(buf, self._cross(c, rect, pos, n))
            pos += size + self.gap

    def _cross(self, c: Node, rect: Rect, pos: int, n: int) -> Rect:
        """Área do filho: o eixo principal já foi decidido; aqui entra o `align` no outro eixo."""
        if self.horizontal:
            if self.align == "stretch":
                return Rect(pos, rect.y, n, rect.h)
            h = min(c.measure(n)[1], rect.h)
            off = {"start": 0, "center": (rect.h - h) // 2, "end": rect.h - h}[self.align]
            return Rect(pos, rect.y + off, n, h)
        if self.align == "stretch":
            return Rect(rect.x, pos, rect.w, n)
        w = min(c.measure(rect.w)[0], rect.w)
        off = {"start": 0, "center": (rect.w - w) // 2, "end": rect.w - w}[self.align]
        return Rect(rect.x + off, pos, w, n)


class Row(Stack):
    """Filhos lado a lado. `row(...)` é o atalho."""

    __slots__ = ()

    def __init__(self, *children: Child, gap: int = 0, style: StyleLike = None, align: str = "stretch",
                 **layout) -> None:
        super().__init__(children, True, gap, style, align=align, **layout)


class Col(Stack):
    """Filhos um embaixo do outro. `col(...)` é o atalho."""

    __slots__ = ()

    def __init__(self, *children: Child, gap: int = 0, style: StyleLike = None, align: str = "stretch",
                 **layout) -> None:
        super().__init__(children, False, gap, style, align=align, **layout)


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


class Spacer(Node):
    __slots__ = ()

    def __init__(self, grow: int = 1) -> None:
        super().__init__(grow=grow)


class Center(Node):
    """Centraliza o filho na horizontal e na vertical."""

    __slots__ = ("child",)

    def __init__(self, child: Child, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.child = as_node(child)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        w, h = self.child.measure(rect.w)
        h = min(h, rect.h)
        self.child.render(buf, Rect(rect.x + (rect.w - w) // 2, rect.y + (rect.h - h) // 2, w, h))


class Grid(Node):
    """Grade de colunas iguais. Com altura sobrando (grow/height), as linhas esticam por igual.

        Grid(a, b, c, d, columns=2, gap=1)
    """

    __slots__ = ("children", "col_gap", "columns", "row_gap")

    def __init__(self, *children: Child, columns: int = 2, gap: int | tuple[int, int] = 1,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        if columns < 1:
            raise ValueError("columns precisa ser >= 1")
        self.children = [as_node(c) for c in children]
        self.columns = columns
        self.row_gap, self.col_gap = (gap, gap) if isinstance(gap, int) else gap

    def _cell_w(self, w: int) -> int:
        return max(0, (w - self.col_gap * (self.columns - 1)) // self.columns)

    def _rows(self) -> list[list[Node]]:
        c = self.columns
        return [self.children[i : i + c] for i in range(0, len(self.children), c)]

    def _heights(self, w: int) -> list[int]:
        cw = self._cell_w(w)
        return [max(n.measure(cw)[1] for n in r) for r in self._rows()]

    def _measure(self, max_w: int) -> tuple[int, int]:
        hs = self._heights(max_w)
        return max_w, sum(hs) + self.row_gap * max(0, len(hs) - 1)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        hs = self._heights(rect.w)
        if not hs:
            return
        extra = rect.h - sum(hs) - self.row_gap * (len(hs) - 1)
        if extra > 0:
            hs = [h + extra // len(hs) + (1 if i < extra % len(hs) else 0) for i, h in enumerate(hs)]
        cw = self._cell_w(rect.w)
        y = rect.y
        for r, h in zip(self._rows(), hs):
            x = rect.x
            for n in r:
                n.render(buf, Rect(x, y, cw, min(h, rect.y + rect.h - y)))
                x += cw + self.col_gap
            y += h + self.row_gap


class Layers(Node):
    """Desenha os filhos um por cima do outro, na mesma área. O primeiro define o tamanho."""

    __slots__ = ("children",)

    def __init__(self, *children: Child | None, **layout) -> None:
        super().__init__(**layout)
        self.children = [as_node(c) for c in children if c is not None]

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.children[0].measure(max_w) if self.children else (0, 0)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        for c in self.children:
            c.render(buf, rect)


class Overlay(Node):
    """Posiciona um filho dentro da área (para usar em `layers`).

    `margin` afasta das bordas (1, 2 ou 4 valores, como padding). Com `backdrop=True`
    o fundo escurece; com `id`, a área toda vira alvo de clique (clique fora do filho).
    """

    __slots__ = ("align", "backdrop", "child", "margin", "valign")

    def __init__(self, child: Child, *, align: str = "center", valign: str = "middle",
                 backdrop: bool = False, margin=1, **layout) -> None:
        super().__init__(**layout)
        if align not in ("left", "center", "right") or valign not in ("top", "middle", "bottom"):
            raise ValueError("align: left/center/right; valign: top/middle/bottom")
        self.child = as_node(child)
        self.align = align
        self.valign = valign
        self.backdrop = backdrop
        self.margin = _box_values(margin)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.backdrop:
            buf.dim(rect)
        area = rect.inset(*self.margin)
        w, h = self.child.measure(area.w)
        h = min(h, area.h)
        free_x, free_y = area.w - w, area.h - h
        x = area.x + {"left": 0, "center": free_x // 2, "right": free_x}[self.align]
        y = area.y + {"top": 0, "middle": free_y // 2, "bottom": free_y}[self.valign]
        self.child.render(buf, Rect(x, y, w, h))


class Modal(Overlay):
    """Janela centralizada com fundo escurecido. Use dentro de `layers`.

    Com `id="x"`, clique dentro chega como `target="x"` e fora como `target=("x", "backdrop")`.
    """

    __slots__ = ()

    def __init__(self, *children: Child, title: str | None = None, width: int = 60, id: Hashable | None = None,
                 **panel) -> None:
        window = Panel(*children, title=title, focused=True, style=Style(bg="$surface"), width=width,
                       padding=(1, 2), id=id, **panel)
        super().__init__(window, backdrop=True, id=None if id is None else (id, "backdrop"))


class Viewport(Node):
    """Área com rolagem vertical. O deslocamento (`offset`) fica no seu model.

    `offset` maior que o possível é ajustado na hora de desenhar. Com `anchor="bottom"`
    o offset conta a partir do fim (0 = mostra o final, como num chat ou log).
    """

    __slots__ = ("anchor", "child", "offset", "scrollbar")

    def __init__(self, child: Child, offset: int = 0, *, scrollbar: bool = True, anchor: str = "top",
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        if anchor not in ("top", "bottom"):
            raise ValueError("anchor: top ou bottom")
        self.child = as_node(child)
        self.offset = max(0, offset)
        self.scrollbar = scrollbar
        self.anchor = anchor

    def _measure(self, max_w: int) -> tuple[int, int]:
        w, h = self.child.measure(max_w - (1 if self.scrollbar else 0))
        return w + (1 if self.scrollbar else 0), h

    def _render(self, buf: Buffer, rect: Rect) -> None:
        cw = rect.w - (1 if self.scrollbar else 0)
        _, ch = self.child.measure(cw)
        limit = max(0, ch - rect.h)
        offset = min(self.offset, limit)
        if self.anchor == "bottom":
            offset = limit - offset
        tmp = Buffer(cw, max(ch, rect.h))
        self.child.render(tmp, Rect(0, 0, cw, max(ch, rect.h)))
        buf.blit(tmp, rect.x, rect.y, offset, rect.h, rect)
        if self.scrollbar and ch > rect.h:
            self._draw_scrollbar(buf, rect, offset, ch)

    def _draw_scrollbar(self, buf: Buffer, rect: Rect, offset: int, ch: int) -> None:
        x = rect.x + rect.w - 1
        thumb = max(1, rect.h * rect.h // ch)
        top = (rect.h - thumb) * offset // max(1, ch - rect.h)
        track, bar = as_style("$border").cell, as_style("$primary").cell
        for i in range(rect.h):
            on = top <= i < top + thumb
            buf.put(x, rect.y + i, "┃" if on else "│", bar if on else track, rect)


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


# atalhos em minúsculas para montar a view com menos ruído
row, col, box, center, spacer, layers = Row, Col, Box, Center, Spacer, Layers
