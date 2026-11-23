"""Draw a `Graph`: boxes, routed edges and labels, with clickable nodes."""

from __future__ import annotations

from collections.abc import Hashable
from itertools import pairwise

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node
from ..render.style import BORDERS, Style, as_style
from ..render.text import str_width
from .graph import EdgeRoute, Graph, GraphNode, layout_graph

# ---------------------------------------------------------------- line characters

N, E, S, W = 1, 2, 4, 8  # directions leaving a cell
STEP = {N: (0, -1), E: (1, 0), S: (0, 1), W: (-1, 0)}
OPPOSITE = {N: S, S: N, E: W, W: E}
LIGHT = {
    N | S: "│", E | W: "─", S | E: "┌", S | W: "┐", N | E: "└", N | W: "┘",
    E | W | S: "┬", E | W | N: "┴", N | S | E: "├", N | S | W: "┤", N | E | S | W: "┼",
    N: "│", S: "│", E: "─", W: "─",
}
HEAVY = {
    N | S: "┃", E | W: "━", S | E: "┏", S | W: "┓", N | E: "┗", N | W: "┛",
    E | W | S: "┳", E | W | N: "┻", N | S | E: "┣", N | S | W: "┫", N | E | S | W: "╋",
    N: "┃", S: "┃", E: "━", W: "━",
}
DOTTED = {**LIGHT, N | S: "┆", E | W: "┄", N: "┆", S: "┆", E: "┄", W: "┄"}
LINE_CHARS = {"arrow": LIGHT, "line": LIGHT, "dotted": DOTTED, "thick": HEAVY}
ARROWS = {N: "▲", E: "▶", S: "▼", W: "◀"}

# (top-left, top-right, bottom-left, bottom-right, horizontal, vertical) of each node shape
SHAPE_BORDERS = {
    "box": BORDERS["square"],
    "round": BORDERS["rounded"],
    "diamond": ("╱", "╲", "╲", "╱", "─", "│"),
    "circle": BORDERS["double"],
}
# junction on the border an edge leaves from (or arrives at without an arrow): box side -> character
JUNCTIONS = {"top": "┴", "bottom": "┬", "left": "┤", "right": "├"}
DOUBLE_JUNCTIONS = {"top": "╧", "bottom": "╤", "left": "╢", "right": "╟"}

EDGE_STYLE = Style(fg="$muted")
LABEL_STYLE = Style(fg="$fg", italic=True)
BORDER_STYLE = Style(fg="$border")
SELECTED_STYLE = Style(fg="$primary", bold=True)


def _direction(a: tuple[int, int], b: tuple[int, int]) -> int:
    if a[0] == b[0]:
        return S if b[1] > a[1] else N
    return E if b[0] > a[0] else W


def _side(rect: Rect, x: int, y: int) -> str | None:
    """Side of the box the point (x, y) sits on, or None if it is not on the border."""
    if y == rect.y:
        return "top"
    if y == rect.y + rect.h - 1:
        return "bottom"
    if x == rect.x:
        return "left"
    if x == rect.x + rect.w - 1:
        return "right"
    return None


def _centered(buf: Buffer, rect: Rect, lines: list[str], cell: tuple, clip: Rect) -> None:
    top = rect.y + (rect.h - len(lines)) // 2
    for i, line in enumerate(lines):
        buf.put(rect.x + (rect.w - str_width(line)) // 2, top + i, line, cell, clip)


class _Lines:
    """Line sketch: collects the directions of each cell and picks the junction character at the end."""

    def __init__(self) -> None:
        self.masks: dict[tuple[int, int], int] = {}
        self.kinds: dict[tuple[int, int], set[str]] = {}
        self.styles: dict[tuple[int, int], tuple] = {}

    def _mark(self, cell: tuple[int, int], bit: int, kind: str, style: tuple) -> None:
        self.masks[cell] = self.masks.get(cell, 0) | bit
        self.kinds.setdefault(cell, set()).add(kind)
        self.styles.setdefault(cell, style)

    def segment(self, a: tuple[int, int], b: tuple[int, int], kind: str, style: tuple) -> None:
        d = _direction(a, b)
        dx, dy = STEP[d]
        x, y = a
        while (x, y) != b:
            self._mark((x, y), d, kind, style)
            x, y = x + dx, y + dy
            self._mark((x, y), OPPOSITE[d], kind, style)

    def char(self, cell: tuple[int, int]) -> str:
        kinds = self.kinds[cell]
        table = LINE_CHARS[next(iter(kinds))] if len(kinds) == 1 else LIGHT
        return table.get(self.masks[cell], "┼")


# ---------------------------------------------------------------- GraphView


class GraphView(Node):
    """Drawing of a `Graph`: boxes, orthogonal edges with junctions, arrows and labels.

        GraphView(Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b")), selected="a", id="g")

    Each node is a click target `(id, node_id)`; `selected` is highlighted with `$primary`. It does not scroll
    on its own: for graphs larger than the screen, use `Viewport`.
    """

    __slots__ = ("graph", "selected")

    def __init__(self, graph: Graph, *, selected: str | None = None, id: Hashable | None = None, **layout) -> None:
        super().__init__(id=id, **layout)
        if not isinstance(graph, Graph):
            raise TypeError(f"GraphView: expected a Graph, got {type(graph).__name__}")
        self.graph = graph
        self.selected = selected

    def _measure(self, max_w: int) -> tuple[int, int]:
        lay = layout_graph(self.graph)
        return min(lay.width, max_w), lay.height

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lay = layout_graph(self.graph)
        ox, oy = rect.x, rect.y
        lines = _Lines()
        for route in lay.routes:
            style = (EDGE_STYLE | route.edge.style).cell
            pts = [(x + ox, y + oy) for x, y in route.points]
            for a, b in pairwise(pts):
                lines.segment(a, b, route.edge.kind, style)
        for cell in lines.masks:
            buf.put(cell[0], cell[1], lines.char(cell), lines.styles[cell], rect)
        for route in lay.routes:
            self._decorate(buf, rect, route)
        boxes = dict(lay.boxes)
        nodes = {n.id: n for n in self.graph.nodes}
        for node in self.graph.nodes:
            self._box(buf, rect, node, boxes[node.id])
        for route in lay.routes:
            self._ends(buf, rect, nodes, boxes, route)

    def _decorate(self, buf: Buffer, clip: Rect, route: EdgeRoute) -> None:
        """Arrow near the target and label over the line."""
        style = (EDGE_STYLE | route.edge.style).cell
        pts = route.points
        if route.edge.kind != "line" and len(pts) >= 2:
            a, b = pts[-2], pts[-1]
            d = _direction(a, b)
            dx, dy = STEP[d]
            buf.put(clip.x + b[0] - dx, clip.y + b[1] - dy, ARROWS[d], style, clip)
        if route.label is not None:
            area = Rect(clip.x + route.label.x, clip.y + route.label.y, route.label.w, route.label.h)
            buf.fill(area, " ", Style().cell)
            label_cell = (LABEL_STYLE | route.edge.style).cell
            _centered(buf, area, route.edge.label.split("\n"), label_cell, clip)

    def _box(self, buf: Buffer, clip: Rect, node: GraphNode, box: Rect) -> None:
        tl, tr, bl, br, hz, vt = SHAPE_BORDERS[node.shape]
        selected = node.id == self.selected
        border = (BORDER_STYLE | node.style | (SELECTED_STYLE if selected else None)).cell
        text = (as_style(node.style) | (SELECTED_STYLE if selected else None)).cell
        x, y, w, h = clip.x + box.x, clip.y + box.y, box.w, box.h
        area = Rect(x, y, w, h)
        buf.fill(Rect(x + 1, y + 1, w - 2, h - 2), " ", Style().cell)
        buf.put(x, y, tl + hz * (w - 2) + tr, border, clip)
        buf.put(x, y + h - 1, bl + hz * (w - 2) + br, border, clip)
        for yy in range(y + 1, y + h - 1):
            buf.put(x, yy, vt, border, clip)
            buf.put(x + w - 1, yy, vt, border, clip)
        _centered(buf, area.inset(1, 1, 1, 1), list(node.lines), text, clip)
        if self.id is not None:
            buf.regions.append(((self.id, node.id), area))

    def _ends(self, buf: Buffer, clip: Rect, nodes: dict[str, GraphNode], boxes: dict[str, Rect],
              route: EdgeRoute) -> None:
        """Junction on the border the edge leaves from (and arrives at, if it has no arrow)."""
        ends = [(route.edge.source, route.points[0])]
        if route.edge.kind == "line":
            ends.append((route.edge.target, route.points[-1]))
        for node_id, (x, y) in ends:
            node = nodes[node_id]
            side = _side(boxes[node_id], x, y)
            if side is None:
                continue
            table = DOUBLE_JUNCTIONS if node.shape == "circle" else JUNCTIONS
            selected = node.id == self.selected
            border = (BORDER_STYLE | node.style | (SELECTED_STYLE if selected else None)).cell
            buf.put(clip.x + x, clip.y + y, table[side], border, clip)
