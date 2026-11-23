"""Layers, overlay and modal."""

from __future__ import annotations

from collections.abc import Hashable

from ..render.buffer import Buffer
from ..render.node import Child, Node, Rect, as_node
from ..render.style import Style
from .box import Panel, _box_values
from .stack import place


class Layers(Node):
    """Draw the children on top of each other, in the same area. The first one sets the size."""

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
    """Position a child inside the area (for use in `layers`).

    `margin` keeps it away from the edges (1, 2 or 4 values, like padding). With `backdrop=True`
    the background darkens; with `id`, the whole area becomes a click target (click outside the child).

    `slide` (0.0 to 1.0, driven by your app, e.g. a `Tween`) slides the child in from the edge it is
    anchored to: left/right by `align`, else top/bottom by `valign` (from the bottom when centered).
    At 0 it is fully outside the area, at 1 in place; None (default) draws it in place.

        Overlay(Panel(menu, title="Menu"), align="left", margin=0, slide=tween.value(m.frame))
    """

    __slots__ = ("align", "backdrop", "child", "margin", "shadow", "slide", "valign")

    def __init__(self, child: Child, *, align: str = "center", valign: str = "middle",
                 backdrop: bool = False, margin=1, shadow: bool = False, slide: float | None = None,
                 **layout) -> None:
        super().__init__(**layout)
        if align not in ("left", "center", "right") or valign not in ("top", "middle", "bottom"):
            raise ValueError("align: left/center/right; valign: top/middle/bottom")
        self.child = as_node(child)
        self.align = align
        self.valign = valign
        self.backdrop = backdrop
        self.margin = _box_values(margin)
        self.shadow = shadow
        self.slide = None if slide is None else min(1.0, max(0.0, slide))

    def _slid(self, rect: Rect, at: Rect) -> Rect:
        """`at` moved toward its edge of `rect` by the part of the slide still missing."""
        hidden = 1.0 - (1.0 if self.slide is None else self.slide)
        if self.align == "left":
            return Rect(at.x - round(hidden * (at.x + at.w - rect.x)), at.y, at.w, at.h)
        if self.align == "right":
            return Rect(at.x + round(hidden * (rect.x + rect.w - at.x)), at.y, at.w, at.h)
        if self.valign == "top":
            return Rect(at.x, at.y - round(hidden * (at.y + at.h - rect.y)), at.w, at.h)
        return Rect(at.x, at.y + round(hidden * (rect.y + rect.h - at.y)), at.w, at.h)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.backdrop:
            buf.shade(rect)
        if self.slide == 0.0:
            return
        area = rect.inset(*self.margin)
        w, h = self.child.measure(area.w)
        at = self._slid(rect, place(area, w, h, self.align, self.valign))
        if self.shadow:
            buf.shadow(at)
        inside = rect.x <= at.x and rect.y <= at.y and at.x + at.w <= rect.x + rect.w \
            and at.y + at.h <= rect.y + rect.h
        if inside:
            self.child.render(buf, at)
            return
        # partly outside the area: draw it whole off screen and copy the visible part (regions are clipped too)
        tmp = Buffer(at.w, at.h)
        self.child.render(tmp, Rect(0, 0, at.w, at.h))
        buf.blit(tmp, at.x, at.y, 0, at.h, rect)


class Modal(Overlay):
    """Centered window with a darkened background and a shadow (`shadow=False` removes it). Use inside `layers`.

    With `id="x"`, a click inside arrives as `target="x"` and outside as `target=("x", "backdrop")`.
    """

    __slots__ = ()

    def __init__(self, *children: Child, title: str | None = None, width: int = 60, id: Hashable | None = None,
                 shadow: bool = True, **panel) -> None:
        window = Panel(*children, title=title, focused=True, style=Style(fg="$fg", bg="$surface"), width=width,
                       padding=(1, 2), id=id, **panel)
        super().__init__(window, backdrop=True, shadow=shadow, id=None if id is None else (id, "backdrop"))


# lowercase alias to build the view with less noise
layers = Layers
