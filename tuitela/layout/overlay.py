"""Layers and modal windows."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from typing import cast

from ..render.buffer import Buffer
from ..render.node import Child, Container, Node, Rect, as_node
from ..render.style import Style
from .box import Panel
from .stack import Align

BACKDROP = "backdrop"  # the click target of the darkened area around a Modal: a click there closes a dialog


class Layers(Container):
    """Draw the children on top of each other, in the same area. The first one sets the size."""

    __slots__ = ("children",)
    children: Sequence[Node]  # a tuple once filled by `with`

    def __init__(self, *children: Child | None, **layout) -> None:
        super().__init__(**layout)
        self.children = [as_node(c) for c in children if c is not None]

    def _held(self) -> bool:
        return bool(self.children)

    def _hold(self, children: tuple[Node, ...]) -> None:
        self.children = children

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.children[0].measure(max_w) if self.children else (0, 0)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        for i, c in enumerate(self.children):
            buf.over += i > 0  # above the first layer a Box is opaque: it takes no color from what is under it
            c.render(buf, rect)
            buf.over -= i > 0


class Modal(Align):
    """Centered window over a darkened background, with a shadow (`shadow=False` removes it): the look of a
    dialog (`push(..., modal=True)`), or a window drawn inside `Layers`.

    A click inside the window arrives as `target=id` ("dialog" by default) and outside it as `target=BACKDROP`.
    """

    __slots__ = ()

    def __init__(self, *children: Child, title: str | None = None, width: int = 60, id: Hashable = "dialog",
                 shadow: bool = True, **panel) -> None:
        window = Panel(*children, title=title, focused=True, style=Style(fg="$fg", bg="$surface"), width=width,
                       padding=(1, 2), id=id, **panel)
        # grow: in the column of a view that yields, the Modal still takes the whole screen to center itself
        super().__init__(window, "center", "middle", margin=1, backdrop=True, shadow=shadow, id=BACKDROP, grow=1)

    # `with Modal(title=...)`: what is yielded inside goes in the window
    def _held(self) -> bool:
        return cast(Panel, self.child).child is not None

    def _hold(self, children: tuple[Node, ...]) -> None:
        cast(Panel, self.child)._hold(children)
