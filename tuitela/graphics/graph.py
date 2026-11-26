"""Graphs: immutable model and layered layout, in character cells.

    g = Graph().add(GraphNode("a", "Start"), GraphNode("b", "End"), GraphEdge("a", "b"))
    layout = layout_graph(g)
    layout.box("a")          # Rect of the node's box
    layout.routes[0].points  # edge points: only vertical and horizontal stretches

The layout follows the classic steps of a layered drawing: (1) cycle breaking, (2) longest-path layering,
(3) dummy nodes on edges that skip layers, (4) layer ordering by barycenter and (5) cell coordinates with
orthogonal routes. Everything is computed on an "abstract" axis (layers going down) and rotated at the end.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Union, get_args

from ..render.geometry import Rect
from ..render.options import Direction, EdgeKind, NodeShape
from ..render.style import StyleLike, as_style
from ..render.text import str_width

SHAPES = get_args(NodeShape)
EDGE_KINDS = get_args(EdgeKind)
DIRECTIONS = get_args(Direction)

BOX_PAD = 1  # space between the border and the node text
LABEL_PAD = 1  # space on each side of an edge label
RANK_GAP = 3  # rows (or columns) between two layers
NODE_GAP = 2  # space between neighbouring nodes in the same layer
ORDER_SWEEPS = 6  # barycenter sweeps (down and up) when reducing crossings
PLACE_PASSES = 4  # coordinate alignment passes
SELF_LOOP_SPAN = 2  # cells a self-loop takes beside the node
LAYOUT_CACHE = 64  # cached layouts (the layout runs every frame)

Key = Union[str, tuple[int, int]]  # node id or (edge, layer) of a dummy node
Cell = tuple[int, int]  # (cross, layer) on the abstract axis; (x, y) in the result
Box4 = tuple[int, int, int, int]  # (c, r, cross extent, layer extent)


def _check_text(value: object, what: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{what} must be a non-empty text (got {value!r})")


@dataclass(frozen=True)
class GraphNode:
    """Graph node: id, text (may span several lines) and shape.

        GraphNode("db", "Database\\nPostgres", shape="round")

    Shapes: "box" (square corners), "round" (rounded), "diamond" (decision) and "circle" (double border).
    Without `label`, the text is the id itself.
    """

    id: str
    label: str = ""
    shape: NodeShape = "box"
    style: StyleLike = None

    def __post_init__(self) -> None:
        _check_text(self.id, "GraphNode: the id")
        if self.shape not in SHAPES:
            raise ValueError(f"unknown shape: {self.shape!r} (options: {', '.join(SHAPES)})")
        as_style(self.style)
        if not self.label:
            object.__setattr__(self, "label", self.id)

    @property
    def lines(self) -> tuple[str, ...]:
        return tuple(self.label.split("\n"))


@dataclass(frozen=True)
class GraphEdge:
    """Edge from `source` to `target`, with an optional label.

        GraphEdge("a", "b", "yes", kind="dotted")

    Kinds: "arrow" (line with arrow), "line" (no arrow), "dotted" (dotted with arrow), "thick" (thick with arrow).
    """

    source: str
    target: str
    label: str = ""
    kind: EdgeKind = "arrow"
    style: StyleLike = None

    def __post_init__(self) -> None:
        _check_text(self.source, "GraphEdge: the source")
        _check_text(self.target, "GraphEdge: the target")
        if self.kind not in EDGE_KINDS:
            raise ValueError(f"unknown edge kind: {self.kind!r} (options: {', '.join(EDGE_KINDS)})")
        as_style(self.style)


@dataclass(frozen=True)
class Graph:
    """Immutable graph: nodes, edges and the drawing direction.

        g = Graph(direction="right")
        g = g.add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b", "ok"))   # returns a new graph

    Directions: "down", "right", "up" and "left". Repeated edges, self-loops and cycles are accepted.
    """

    nodes: tuple[GraphNode, ...] = ()
    edges: tuple[GraphEdge, ...] = ()
    direction: Direction = "down"

    def __post_init__(self) -> None:
        object.__setattr__(self, "nodes", tuple(self.nodes))
        object.__setattr__(self, "edges", tuple(self.edges))
        if self.direction not in DIRECTIONS:
            raise ValueError(f"unknown direction: {self.direction!r} (options: {', '.join(DIRECTIONS)})")
        ids = [n.id for n in self.nodes]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            raise ValueError(f"repeated node in the graph: {', '.join(repeated)}")
        known = set(ids)
        for e in self.edges:
            for end in (e.source, e.target):
                if end not in known:
                    raise ValueError(f"edge {e.source!r} → {e.target!r}: node {end!r} does not exist in the graph")

    def add(self, *items: GraphNode | GraphEdge) -> Graph:
        """New graph with the nodes and edges added (in the given order)."""
        for item in items:
            if not isinstance(item, (GraphNode, GraphEdge)):
                raise TypeError(f"Graph.add: expected GraphNode or GraphEdge, got {type(item).__name__}")
        nodes = tuple(i for i in items if isinstance(i, GraphNode))
        edges = tuple(i for i in items if isinstance(i, GraphEdge))
        return replace(self, nodes=self.nodes + nodes, edges=self.edges + edges)

    def node(self, node_id: str) -> GraphNode:
        for n in self.nodes:
            if n.id == node_id:
                return n
        raise ValueError(f"node {node_id!r} does not exist in the graph")


@dataclass(frozen=True)
class EdgeRoute:
    """Drawing of an edge: (x, y) points joined by straight stretches and the label area, if any."""

    edge: GraphEdge
    points: tuple[Cell, ...]
    label: Rect | None = None


@dataclass(frozen=True)
class Layout:
    """Result of `layout_graph`: node boxes and edge routes, in cells.

        layout = layout_graph(g)
        layout.box("a"), layout.width, layout.height
    """

    width: int
    height: int
    boxes: tuple[tuple[str, Rect], ...]
    routes: tuple[EdgeRoute, ...]

    def box(self, node_id: str) -> Rect:
        for i, rect in self.boxes:
            if i == node_id:
                return rect
        raise ValueError(f"node {node_id!r} is not in the layout")


# ---------------------------------------------------------------- steps 1 and 2: cycles and layers


def back_edges(ids: tuple[str, ...], pairs: dict[int, tuple[str, str]]) -> frozenset[int]:
    """Edges that point back to a node still on the depth-first search stack (they close cycles)."""
    succ: dict[str, list[tuple[str, int]]] = {i: [] for i in ids}
    for k, (s, t) in pairs.items():
        if s != t:
            succ[s].append((t, k))
    state: dict[str, bool] = {}  # True: on the stack; False: finished
    back = set()
    for root in ids:
        if root in state:
            continue
        state[root] = True
        stack = [(root, iter(succ[root]))]
        while stack:
            node, pending = stack[-1]
            step = next(pending, None)
            if step is None:
                state[node] = False
                stack.pop()
                continue
            target, k = step
            if state.get(target) is True:
                back.add(k)
            elif target not in state:
                state[target] = True
                stack.append((target, iter(succ[target])))
    return frozenset(back)


def assign_layers(ids: tuple[str, ...], dag: tuple[tuple[str, str], ...]) -> dict[str, int]:
    """Layer of each node by the longest path from the sources (the graph must be acyclic)."""
    succ: dict[str, list[str]] = {i: [] for i in ids}
    indegree = dict.fromkeys(ids, 0)
    for s, t in dag:
        succ[s].append(t)
        indegree[t] += 1
    layer = dict.fromkeys(ids, 0)
    queue = deque(i for i in ids if indegree[i] == 0)
    while queue:
        u = queue.popleft()
        for v in succ[u]:
            layer[v] = max(layer[v], layer[u] + 1)
            indegree[v] -= 1
            if indegree[v] == 0:
                queue.append(v)
    return layer


def components(ids: tuple[str, ...], pairs: tuple[tuple[str, str], ...]) -> tuple[tuple[str, ...], ...]:
    """Disconnected parts of the graph, each with its nodes in the original order."""
    near: dict[str, list[str]] = {i: [] for i in ids}
    for s, t in pairs:
        near[s].append(t)
        near[t].append(s)
    order = {i: n for n, i in enumerate(ids)}
    seen: set[str] = set()
    parts = []
    for root in ids:
        if root in seen:
            continue
        seen.add(root)
        found, queue = [root], deque([root])
        while queue:
            for v in near[queue.popleft()]:
                if v not in seen:
                    seen.add(v)
                    found.append(v)
                    queue.append(v)
        parts.append(tuple(sorted(found, key=order.__getitem__)))
    return tuple(parts)


# ---------------------------------------------------------------- steps 3 and 4: dummy nodes and order


def chain(k: int, pair: tuple[str, str], layer: dict[str, int]) -> tuple[Key, ...]:
    """Path of edge k layer by layer: source, one dummy node per skipped layer, target."""
    s, t = pair
    return (s, *((k, n) for n in range(layer[s] + 1, layer[t])), t)


def group_layers(ids: tuple[str, ...], chains: dict[int, tuple[Key, ...]],
                 layer: dict[str, int]) -> tuple[tuple[Key, ...], ...]:
    """Nodes of each layer: the real ones in the original order, then the dummies."""
    count = max(layer.values(), default=-1) + 1
    buckets: list[list[Key]] = [[] for _ in range(count)]
    for i in ids:
        buckets[layer[i]].append(i)
    for path in chains.values():
        for dummy in path[1:-1]:
            if isinstance(dummy, tuple):  # always: the middle of the path only has dummy nodes
                buckets[dummy[1]].append(dummy)
    return tuple(tuple(b) for b in buckets)


def crossings(layers: tuple[tuple[Key, ...], ...], links: tuple[tuple[Key, Key], ...]) -> int:
    """How many pairs of links cross between neighbouring layers."""
    where = {k: (n, i) for n, layer in enumerate(layers) for i, k in enumerate(layer)}
    by_gap: dict[int, list[tuple[int, int]]] = {}
    for u, v in links:
        n, i = where[u]
        by_gap.setdefault(n, []).append((i, where[v][1]))
    total = 0
    for pairs in by_gap.values():
        for a, (u1, v1) in enumerate(pairs):
            total += sum(1 for u2, v2 in pairs[a + 1:] if (u1 - u2) * (v1 - v2) < 0)
    return total


def _reorder(layer: tuple[Key, ...], ref: tuple[Key, ...], neighbors: dict[Key, list[Key]]) -> tuple[Key, ...]:
    """Sorts the layer by the barycenter of the neighbours in layer `ref`; without neighbours, it stays put."""
    index = {k: i for i, k in enumerate(ref)}

    def barycenter(item: tuple[int, Key]) -> tuple[float, int]:
        i, k = item
        near = [index[n] for n in neighbors.get(k, ()) if n in index]
        return (sum(near) / len(near) if near else float(i), i)

    return tuple(k for _, k in sorted(enumerate(layer), key=barycenter))


def order_layers(layers: tuple[tuple[Key, ...], ...],
                 links: tuple[tuple[Key, Key], ...]) -> tuple[tuple[Key, ...], ...]:
    """Reduces crossings with barycenter sweeps, keeping the best order seen."""
    up: dict[Key, list[Key]] = {}
    down: dict[Key, list[Key]] = {}
    for u, v in links:
        down.setdefault(u, []).append(v)
        up.setdefault(v, []).append(u)
    best, best_count = layers, crossings(layers, links)
    current = list(layers)
    for _ in range(ORDER_SWEEPS):
        for i in range(1, len(current)):
            current[i] = _reorder(current[i], current[i - 1], up)
        for i in range(len(current) - 2, -1, -1):
            current[i] = _reorder(current[i], current[i + 1], down)
        count = crossings(tuple(current), links)
        if count < best_count:
            best, best_count = tuple(current), count
    return best


# ---------------------------------------------------------------- step 5: sizes, coordinates and routes


@dataclass(frozen=True)
class _Plan:
    """Already ordered layers of a component, with the path of each edge."""

    dag: dict[int, tuple[str, str]]  # edge -> (upper, lower), cycles already removed
    back: frozenset[int]  # edges reversed to break cycles
    loops: tuple[int, ...]  # self-loops (source == target)
    layers: tuple[tuple[Key, ...], ...]
    labels: dict[int, Key]  # edge -> dummy node that carries the label
    links: tuple[tuple[Key, Key, tuple[int, int]], ...]  # (upper, lower, (edge, stretch))
    labeled: bool  # with labels, each edge gets a layer just for them


def _plan(graph: Graph, ids: tuple[str, ...], edge_ids: tuple[int, ...]) -> _Plan:
    pairs = {k: (graph.edges[k].source, graph.edges[k].target) for k in edge_ids}
    back = back_edges(ids, pairs)
    dag = {k: (t, s) if k in back else (s, t) for k, (s, t) in pairs.items()}
    loops = tuple(k for k, (s, t) in dag.items() if s == t)
    straight = tuple(k for k in edge_ids if k not in loops)
    labeled = any(graph.edges[k].label for k in straight)
    scale = 2 if labeled else 1  # odd layers are left for the labels
    base = assign_layers(ids, tuple(dag[k] for k in straight))
    layer = {n: v * scale for n, v in base.items()}
    chains = {k: chain(k, dag[k], layer) for k in straight}
    labels = {k: chains[k][1] for k in straight if graph.edges[k].label}
    links = tuple((path[j], path[j + 1], (k, j)) for k, path in chains.items() for j in range(len(path) - 1))
    layers = order_layers(group_layers(ids, chains, layer), tuple((u, v) for u, v, _ in links))
    return _Plan(dag, back, loops, layers, labels, links, labeled)


def _text_size(text: str, pad: int) -> tuple[int, int]:
    lines = text.split("\n")
    return max(str_width(s) for s in lines) + 2 * pad, len(lines)


def _oriented(size: tuple[int, int], horizontal: bool) -> tuple[int, int]:
    """(width, height) -> (cross, layer)."""
    return (size[1], size[0]) if horizontal else size


def _sizes(graph: Graph, nodes: dict[str, GraphNode], plan: _Plan,
           horizontal: bool) -> tuple[dict[Key, tuple[int, int]], dict[Key, int]]:
    """Size of each box (cross, layer) and the width reserved in the layer (with self-loops)."""
    box: dict[Key, tuple[int, int]] = {k: (1, 1) for layer in plan.layers for k in layer}
    for k in box:
        if isinstance(k, str):
            w, h = _text_size(nodes[k].label, BOX_PAD + 1)  # + 1: the border
            box[k] = _oriented((w, h + 2), horizontal)
    for edge, dummy in plan.labels.items():
        box[dummy] = _oriented(_text_size(graph.edges[edge].label, LABEL_PAD), horizontal)
    for k, count in _port_counts(plan).items():
        if isinstance(k, str):  # one free cell between neighbouring ports
            box[k] = (max(box[k][0], 2 * count + 1), box[k][1])
    slot = {k: size[0] for k, size in box.items()}
    for edge in plan.loops:
        node, label = plan.dag[edge][0], graph.edges[edge].label
        extra = SELF_LOOP_SPAN + (1 + _oriented(_text_size(label, LABEL_PAD), horizontal)[0] if label else 0)
        slot[node] = max(slot[node], box[node][0] + extra)
    return box, slot


def _port_counts(plan: _Plan) -> dict[Key, int]:
    """Largest number of edges on a single side of each node."""
    far: dict[Key, int] = {}
    near: dict[Key, int] = {}
    for u, v, _ in plan.links:
        far[u] = far.get(u, 0) + 1
        near[v] = near.get(v, 0) + 1
    for k in plan.loops:
        node = plan.dag[k][0]
        far[node] = far.get(node, 0) + 1
    return {k: max(far.get(k, 0), near.get(k, 0)) for k in {**far, **near}}


def _port_columns(width: int, count: int) -> list[int]:
    """Offset of each exit point from the start of the box, spread out and avoiding the corners."""
    if width <= 2:
        return [width // 2] * count
    inner = width - 2
    return [1 + (2 * j + 1) * inner // (2 * count) for j in range(count)]


def port_offsets(plan: _Plan, box: dict[Key, tuple[int, int]]) -> dict[tuple, int]:
    """Offset of each end from the start of the node: (stretch, "far") on the bottom border of the upper node
    and (stretch, "near") on the top border of the lower node. Ends follow the order of the neighbours."""
    index = {k: i for layer in plan.layers for i, k in enumerate(layer)}
    sides: dict[tuple[Key, str], list[tuple[float, tuple[int, int]]]] = {}
    for u, v, link in plan.links:
        sides.setdefault((u, "far"), []).append((index[v], link))
        sides.setdefault((v, "near"), []).append((index[u], link))
    for k in plan.loops:  # the self-loop leaves through the last port, on the side it is drawn
        sides.setdefault((plan.dag[k][0], "far"), []).append((float("inf"), (k, -1)))
    offsets = {}
    for (key, side), entries in sides.items():
        for (_, link), offset in zip(sorted(entries), _port_columns(box[key][0], len(entries)), strict=True):
            offsets[(link, side)] = offset
    return offsets


def _neighbors(links: tuple[tuple[Key, Key, tuple[int, int]], ...]) -> tuple[dict, dict]:
    """Upper and lower neighbours of each node, with the stretch that joins them."""
    up: dict[Key, list[tuple[Key, tuple[int, int]]]] = {}
    down: dict[Key, list[tuple[Key, tuple[int, int]]]] = {}
    for u, v, link in links:
        down.setdefault(u, []).append((v, link))
        up.setdefault(v, []).append((u, link))
    return up, down


def _align(layer: tuple[Key, ...], pos: dict[Key, int], neighbors: dict, sides: tuple[str, str],
           offsets: dict[tuple, int], slot: dict[Key, int], gap: int) -> dict[Key, int]:
    """Pulls each node to straighten its links to neighbours, without changing the order or touching sides."""
    mine, theirs = sides
    wanted = []
    for k in layer:
        near = neighbors.get(k, ())
        aims = sorted(pos[n] + offsets[(link, theirs)] - offsets[(link, mine)] for n, link in near)
        wanted.append(aims[(len(aims) - 1) // 2] if aims else pos[k])  # median: keeps at least one straight
    left: list[int] = []
    for i in range(len(layer)):
        left.append(wanted[i] if i == 0 else max(wanted[i], left[-1] + slot[layer[i - 1]] + gap))
    right = list(wanted)
    for i in range(len(layer) - 2, -1, -1):
        right[i] = min(wanted[i], right[i + 1] - gap - slot[layer[i]])
    # the average of two valid solutions is also valid: spreads evenly the nodes competing for the same spot
    return {**pos, **{k: (a + b) // 2 for k, a, b in zip(layer, left, right, strict=True)}}


def place_cross(plan: _Plan, offsets: dict[tuple, int], slot: dict[Key, int], gap: int) -> dict[Key, int]:
    """Start of each node on the cross axis, aligning linked nodes and keeping the layer order."""
    widths = [sum(slot[k] for k in layer) + gap * (len(layer) - 1) for layer in plan.layers]
    widest = max(widths, default=0)
    pos: dict[Key, int] = {}
    for layer, width in zip(plan.layers, widths, strict=True):
        x = (widest - width) // 2
        for k in layer:
            pos[k] = x
            x += slot[k] + gap
    up, down = _neighbors(plan.links)
    for _ in range(PLACE_PASSES):
        for layer in plan.layers[1:]:
            pos = _align(layer, pos, up, ("near", "far"), offsets, slot, gap)
        for layer in reversed(plan.layers[:-1]):
            pos = _align(layer, pos, down, ("far", "near"), offsets, slot, gap)
    low = min(pos.values(), default=0)
    return {k: v - low for k, v in pos.items()}


def _ports(plan: _Plan, pos: dict[Key, int], offsets: dict[tuple, int]) -> dict[tuple, int]:
    """Column of each end once placed."""
    owner: dict[tuple, Key] = {}
    for u, v, link in plan.links:
        owner[(link, "far")], owner[(link, "near")] = u, v
    for k in plan.loops:
        owner[((k, -1), "far")] = plan.dag[k][0]
    return {key: pos[owner[key]] + offset for key, offset in offsets.items()}


def assign_tracks(jogs: tuple[tuple[tuple[int, int], int, int], ...]) -> dict[tuple[int, int], int]:
    """Track of each jog (stretch, exit column, entry column) in a gap between layers.

    Left-edge algorithm: each track gets jogs that do not overlap. A jog leaving through a column sits above
    one arriving at it, so the vertical lines do not merge.
    """
    before = {j[0]: [o[0] for o in jogs if o[0] != j[0] and o[1] == j[2]] for j in jogs}
    remaining = sorted(jogs, key=lambda j: (min(j[1], j[2]), max(j[1], j[2]), j[0]))
    track: dict[tuple[int, int], int] = {}
    row = 0
    while remaining:
        taken: list[tuple[int, int]] = []
        last = None
        for link, a, b in remaining:
            if any(p not in track for p in before[link]) or (last is not None and min(a, b) <= last):
                continue
            taken.append(link)
            last = max(a, b)
        if not taken:  # cyclic constraints: force the first one
            taken = [remaining[0][0]]
        track.update(dict.fromkeys(taken, row))
        remaining = [j for j in remaining if j[0] not in track]
        row += 1
    return track


def _gaps(plan: _Plan, where: dict[Key, int], ports: dict[tuple, int],
          rank_gap: int) -> tuple[dict[tuple[int, int], int], list[int]]:
    """Jog tracks and the size of each gap (fits the tracks, the arrow and some spacing)."""
    base = max(1, rank_gap // 2) if plan.labeled else rank_gap  # with labels there are twice as many gaps
    jogs: dict[int, list[tuple[tuple[int, int], int, int]]] = {}
    for u, _, link in plan.links:
        a, b = ports[(link, "far")], ports[(link, "near")]
        if a != b:
            jogs.setdefault(where[u], []).append((link, a, b))
    tracks: dict[tuple[int, int], int] = {}
    for found in jogs.values():
        tracks.update(assign_tracks(tuple(found)))
    sizes = []
    for i in range(len(plan.layers) - 1):
        used = 1 + max((tracks[j[0]] for j in jogs.get(i, ())), default=-1)
        sizes.append(max(base, used + 2) if used else base)
    return tracks, sizes


def _bands(layers: tuple[tuple[Key, ...], ...], box: dict[Key, tuple[int, int]],
           gaps: list[int]) -> list[tuple[int, int]]:
    """(start, extent) of each layer on the layer axis."""
    bands, r = [], 0
    for i, layer in enumerate(layers):
        extent = max((box[k][1] for k in layer), default=1)
        bands.append((r, extent))
        r += extent + (gaps[i] if i < len(gaps) else 0)
    return bands


def simplify(points: list[Cell]) -> tuple[Cell, ...]:
    """Removes repeated points and those in the middle of straight stretches."""
    out: list[Cell] = []
    for p in points:
        if out and out[-1] == p:
            continue
        if len(out) >= 2 and (out[-2][0] == out[-1][0] == p[0] or out[-2][1] == out[-1][1] == p[1]):
            out[-1] = p
        else:
            out.append(p)
    return tuple(out)


@dataclass(frozen=True)
class _Part:
    """Layout of a component on the abstract axis: (c, r) = (cross, layer)."""

    boxes: dict[str, Box4]
    routes: dict[int, tuple[Cell, ...]]
    labels: dict[int, Box4]
    extent: int  # cross width taken


@dataclass(frozen=True)
class _Geometry:
    """Final positions of a component: boxes (c, r, cw, rw), ports and jog tracks."""

    rects: dict[Key, Box4]
    ports: dict[tuple, int]
    tracks: dict[tuple[int, int], int]
    gap_rows: list[int]  # first row of each gap


def _link_points(link: tuple[int, int], u: Key, v: Key, geo: _Geometry, layer: int) -> list[Cell]:
    """Stretch between neighbouring layers: goes down, jogs on the gap track (if needed) and reaches the border."""
    _, ru, _, rwu = geo.rects[u]
    a = (geo.ports[(link, "far")], ru + rwu - 1)
    b = (geo.ports[(link, "near")], geo.rects[v][1])
    if a[0] == b[0]:
        return [a, b]
    row = geo.gap_rows[layer] + 1 + geo.tracks[link]
    return [a, (a[0], row), (b[0], row), b]


def _loop_points(k: int, node: str, geo: _Geometry) -> tuple[Cell, ...]:
    """Self-loop: leaves through the bottom border, goes around the side and comes back on the first text row."""
    c, r, cw, rw = geo.rects[node]
    port, far, side = geo.ports[((k, -1), "far")], r + rw - 1, c + cw - 1
    outer = side + SELF_LOOP_SPAN
    return ((port, far), (port, far + 1), (outer, far + 1), (outer, r + 1), (side, r + 1))


def _loop_label(k: int, node: str, graph: Graph, geo: _Geometry, horizontal: bool) -> Box4:
    c, r, cw, rw = geo.rects[node]
    lc, lr = _oriented(_text_size(graph.edges[k].label, LABEL_PAD), horizontal)
    return (c + cw - 1 + SELF_LOOP_SPAN + 2, r + (rw - lr) // 2, lc, lr)


def _route_all(graph: Graph, plan: _Plan, geo: _Geometry, horizontal: bool) -> tuple[dict, dict]:
    """Points of each edge (from source to target) and the area of each label."""
    where = {k: n for n, layer in enumerate(plan.layers) for k in layer}
    pieces: dict[int, list[Cell]] = {}
    for u, v, link in plan.links:
        pieces.setdefault(link[0], []).extend(_link_points(link, u, v, geo, where[u]))
    routes = {}
    for k, points in pieces.items():
        path = simplify(points)
        routes[k] = path[::-1] if k in plan.back else path
    labels = {k: geo.rects[dummy] for k, dummy in plan.labels.items()}
    for k in plan.loops:
        node = plan.dag[k][0]
        routes[k] = _loop_points(k, node, geo)
        if graph.edges[k].label:
            labels[k] = _loop_label(k, node, graph, geo, horizontal)
    return routes, labels


def _layout_part(graph: Graph, nodes: dict[str, GraphNode], ids: tuple[str, ...], edge_ids: tuple[int, ...],
                 horizontal: bool, rank_gap: int, node_gap: int) -> _Part:
    plan = _plan(graph, ids, edge_ids)
    box, slot = _sizes(graph, nodes, plan, horizontal)
    offsets = port_offsets(plan, box)
    pos = place_cross(plan, offsets, slot, node_gap)
    ports = _ports(plan, pos, offsets)
    where = {k: n for n, layer in enumerate(plan.layers) for k in layer}
    tracks, gaps = _gaps(plan, where, ports, rank_gap)
    bands = _bands(plan.layers, box, gaps)
    rects = {}
    for k, n in where.items():
        start, extent = bands[n]
        rects[k] = (pos[k], start + (extent - box[k][1]) // 2, *box[k])
    geo = _Geometry(rects, ports, tracks, [start + extent for start, extent in bands])
    routes, labels = _route_all(graph, plan, geo, horizontal)
    extent = max((pos[k] + slot[k] for k in pos), default=0)
    return _Part({i: rects[i] for i in ids}, routes, labels, extent)


def _shift(part: _Part, offset: int) -> _Part:
    def box(b: Box4) -> Box4:
        return (b[0] + offset, b[1], b[2], b[3])

    return _Part(
        {i: box(b) for i, b in part.boxes.items()},
        {k: tuple((c + offset, r) for c, r in pts) for k, pts in part.routes.items()},
        {k: box(b) for k, b in part.labels.items()},
        part.extent + offset,
    )


def _finish(graph: Graph, boxes: dict[str, Box4], routes: dict[int, tuple[Cell, ...]],
            labels: dict[int, Box4]) -> Layout:
    """Rotates the abstract axis to the graph direction and builds the Layout."""
    horizontal = graph.direction in ("right", "left")
    rects = list(boxes.values()) + list(labels.values())
    total = max([r + rw for _, r, _, rw in rects] + [r + 1 for pts in routes.values() for _, r in pts], default=0)
    mirror = graph.direction in ("up", "left")

    def rect(b: Box4) -> Rect:
        c, r, cw, rw = b
        r = total - r - rw if mirror else r
        return Rect(r, c, rw, cw) if horizontal else Rect(c, r, cw, rw)

    def point(p: Cell) -> Cell:
        c, r = p
        r = total - 1 - r if mirror else r
        return (r, c) if horizontal else (c, r)

    out_boxes = tuple((n.id, rect(boxes[n.id])) for n in graph.nodes)
    out_routes = tuple(
        EdgeRoute(e, tuple(point(p) for p in routes[k]), rect(labels[k]) if k in labels else None)
        for k, e in enumerate(graph.edges)
    )
    every = [b for _, b in out_boxes] + [r.label for r in out_routes if r.label is not None]
    width = max([b.x + b.w for b in every] + [x + 1 for r in out_routes for x, _ in r.points], default=0)
    height = max([b.y + b.h for b in every] + [y + 1 for r in out_routes for _, y in r.points], default=0)
    return Layout(width, height, out_boxes, out_routes)


@lru_cache(maxsize=LAYOUT_CACHE)
def layout_graph(graph: Graph, *, rank_gap: int = RANK_GAP, node_gap: int = NODE_GAP) -> Layout:
    """Layered layout of the graph, in cells. The result is cached (the graph is immutable).

        layout_graph(g).box("a")             # Rect of the box
        layout_graph(g, rank_gap=5)          # more space between layers
    """
    if rank_gap < 1 or node_gap < 1:
        raise ValueError(f"layout_graph: rank_gap and node_gap must be >= 1 (got {rank_gap}, {node_gap})")
    nodes = {n.id: n for n in graph.nodes}
    pairs = tuple((e.source, e.target) for e in graph.edges)
    boxes: dict[str, Box4] = {}
    routes: dict[int, tuple[Cell, ...]] = {}
    labels: dict[int, Box4] = {}
    offset = 0
    horizontal = graph.direction in ("right", "left")
    for ids in components(tuple(nodes), pairs):  # disconnected components sit side by side
        members = set(ids)
        edge_ids = tuple(k for k, (s, _) in enumerate(pairs) if s in members)
        part = _shift(_layout_part(graph, nodes, ids, edge_ids, horizontal, rank_gap, node_gap), offset)
        boxes.update(part.boxes)
        routes.update(part.routes)
        labels.update(part.labels)
        offset = part.extent + node_gap
    return _finish(graph, boxes, routes, labels)
