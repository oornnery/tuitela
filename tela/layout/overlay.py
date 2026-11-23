"""Camadas, sobreposição e modal."""

from __future__ import annotations

from collections.abc import Hashable

from ..render.buffer import Buffer
from ..render.node import Child, Node, Rect, as_node
from ..render.style import Style
from .box import Panel, _box_values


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

    __slots__ = ("align", "backdrop", "child", "margin", "shadow", "valign")

    def __init__(self, child: Child, *, align: str = "center", valign: str = "middle",
                 backdrop: bool = False, margin=1, shadow: bool = False, **layout) -> None:
        super().__init__(**layout)
        if align not in ("left", "center", "right") or valign not in ("top", "middle", "bottom"):
            raise ValueError("align: left/center/right; valign: top/middle/bottom")
        self.child = as_node(child)
        self.align = align
        self.valign = valign
        self.backdrop = backdrop
        self.margin = _box_values(margin)
        self.shadow = shadow

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.backdrop:
            buf.shade(rect)
        area = rect.inset(*self.margin)
        w, h = self.child.measure(area.w)
        h = min(h, area.h)
        free_x, free_y = area.w - w, area.h - h
        x = area.x + {"left": 0, "center": free_x // 2, "right": free_x}[self.align]
        y = area.y + {"top": 0, "middle": free_y // 2, "bottom": free_y}[self.valign]
        if self.shadow:
            buf.shadow(Rect(x, y, w, h))
        self.child.render(buf, Rect(x, y, w, h))


class Modal(Overlay):
    """Janela centralizada com fundo escurecido e sombra (`shadow=False` tira). Use dentro de `layers`.

    Com `id="x"`, clique dentro chega como `target="x"` e fora como `target=("x", "backdrop")`.
    """

    __slots__ = ()

    def __init__(self, *children: Child, title: str | None = None, width: int = 60, id: Hashable | None = None,
                 shadow: bool = True, **panel) -> None:
        window = Panel(*children, title=title, focused=True, style=Style(bg="$surface"), width=width,
                       padding=(1, 2), id=id, **panel)
        super().__init__(window, backdrop=True, shadow=shadow, id=None if id is None else (id, "backdrop"))


# atalho em minúsculas para montar a view com menos ruído
layers = Layers
