"""Rolagem: Viewport."""

from __future__ import annotations

from ..render.buffer import Buffer
from ..render.node import Child, Node, Rect, as_node
from ..render.style import StyleLike, as_style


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
