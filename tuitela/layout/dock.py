"""Dock: a body with edges around it (a header, a footer, sidebars), each edge as big as its content."""

from __future__ import annotations

from ..render.buffer import Buffer
from ..render.node import NOTHING, Child, Container, Node, Rect, as_node, one_node
from ..render.style import StyleLike


def _edge(child: Child | None) -> Node | None:
    return None if child is None else as_node(child)


class Dock(Container):
    """The body fills what the edges leave. `top` and `bottom` take the whole width and their own height; `left`
    and `right` sit between them, as wide as their content (give them `width=` to fix it). An edge can be None.

        Dock(page, top=Header("app"), bottom=Footer(), left=sidebar, gap=(0, 1))

    `gap` is one number, or (between the rows: top, middle, bottom; between the columns: left, body, right).
    """

    __slots__ = ("body", "bottom", "col_gap", "left", "right", "row_gap", "top")

    def __init__(self, body: Child | None = None, *, top: Child | None = None, bottom: Child | None = None,
                 left: Child | None = None, right: Child | None = None, gap: int | tuple[int, int] = 0,
                 style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.body = NOTHING if body is None else as_node(body)
        self.top, self.bottom, self.left, self.right = _edge(top), _edge(bottom), _edge(left), _edge(right)
        self.row_gap, self.col_gap = (gap, gap) if isinstance(gap, int) else gap

    def _held(self) -> bool:
        return self.body is not NOTHING

    def _hold(self, children: tuple[Node, ...]) -> None:
        self.body = one_node(children)

    def _side(self, w: int) -> tuple[int, int]:
        """Columns of the left and right edges (with their gaps) at width `w`."""
        left = self.left.measure(w)[0] + self.col_gap if self.left is not None else 0
        right = self.right.measure(max(0, w - left))[0] + self.col_gap if self.right is not None else 0
        return left, right

    def _ends(self, w: int) -> tuple[int, int]:
        """Rows of the top and bottom edges (with their gaps) at width `w`."""
        top = self.top.measure(w)[1] + self.row_gap if self.top is not None else 0
        bottom = self.bottom.measure(w)[1] + self.row_gap if self.bottom is not None else 0
        return top, bottom

    def _measure(self, max_w: int) -> tuple[int, int]:
        top, bottom = self._ends(max_w)
        left, right = self._side(max_w)
        middle = [self.body.measure(max(0, max_w - left - right))[1]]
        middle += [edge.measure(max_w)[1] for edge in (self.left, self.right) if edge is not None]
        return max_w, top + max(middle) + bottom

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.style.bg is not None:
            buf.fill(rect, " ", self.style.cell)
        top, bottom = self._ends(rect.w)
        h = max(0, rect.h - top - bottom)
        if self.top is not None:
            self.top.render(buf, Rect(rect.x, rect.y, rect.w, top - self.row_gap))
        if self.bottom is not None:
            self.bottom.render(buf, Rect(rect.x, rect.y + top + h + self.row_gap, rect.w, bottom - self.row_gap))
        left, right = self._side(rect.w)
        y = rect.y + top
        if self.left is not None:
            self.left.render(buf, Rect(rect.x, y, left - self.col_gap, h))
        if self.right is not None:
            self.right.render(buf, Rect(rect.x + rect.w - right + self.col_gap, y, right - self.col_gap, h))
        self.body.render(buf, Rect(rect.x + left, y, max(0, rect.w - left - right), h))
