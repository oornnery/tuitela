"""Grafos: modelo imutável e layout em camadas, em células de caractere.

    g = Graph().add(GraphNode("a", "Início"), GraphNode("b", "Fim"), GraphEdge("a", "b"))
    layout = layout_graph(g)
    layout.box("a")          # Rect da caixa do nó
    layout.routes[0].points  # pontos da aresta: só trechos verticais e horizontais

O layout segue os passos clássicos de um desenho em camadas: (1) quebra de ciclos, (2) camadas pelo caminho
mais longo, (3) nós falsos nas arestas que pulam camadas, (4) ordem das camadas por baricentro e (5) coordenadas
em células, com rotas ortogonais. Tudo é calculado num eixo "abstrato" (camadas descendo) e girado no fim.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Union

from ..render.geometry import Rect
from ..render.style import StyleLike, as_style
from ..render.text import str_width

SHAPES = ("box", "round", "diamond", "circle")
EDGE_KINDS = ("arrow", "line", "dotted", "thick")
DIRECTIONS = ("down", "right", "up", "left")

BOX_PAD = 1  # espaço entre a borda e o texto do nó
LABEL_PAD = 1  # espaço de cada lado do rótulo de aresta
RANK_GAP = 3  # linhas (ou colunas) entre duas camadas
NODE_GAP = 2  # espaço entre nós vizinhos da mesma camada
ORDER_SWEEPS = 6  # passadas de baricentro (descendo e subindo) na redução de cruzamentos
PLACE_PASSES = 4  # passadas de alinhamento das coordenadas
SELF_LOOP_SPAN = 2  # células que um laço ocupa ao lado do nó
LAYOUT_CACHE = 64  # layouts guardados (o layout roda a cada frame)

Key = Union[str, tuple[int, int]]  # id de um nó ou (aresta, camada) de um nó falso
Cell = tuple[int, int]  # (transversal, camada) no eixo abstrato; (x, y) no resultado
Box4 = tuple[int, int, int, int]  # (c, r, extensão transversal, extensão na camada)


def _check_text(value: object, what: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{what} precisa ser um texto não vazio (recebi {value!r})")


@dataclass(frozen=True)
class GraphNode:
    """Nó de um grafo: id, texto (pode ter várias linhas) e forma.

        GraphNode("db", "Banco\\nPostgres", shape="round")

    Formas: "box" (cantos retos), "round" (arredondados), "diamond" (decisão) e "circle" (borda dupla).
    Sem `label`, o texto é o próprio id.
    """

    id: str
    label: str = ""
    shape: str = "box"
    style: StyleLike = None

    def __post_init__(self) -> None:
        _check_text(self.id, "GraphNode: o id")
        if self.shape not in SHAPES:
            raise ValueError(f"forma desconhecida: {self.shape!r} (opções: {', '.join(SHAPES)})")
        as_style(self.style)
        if not self.label:
            object.__setattr__(self, "label", self.id)

    @property
    def lines(self) -> tuple[str, ...]:
        return tuple(self.label.split("\n"))


@dataclass(frozen=True)
class GraphEdge:
    """Aresta de `source` para `target`, com rótulo opcional.

        GraphEdge("a", "b", "sim", kind="dotted")

    Tipos: "arrow" (linha com seta), "line" (sem seta), "dotted" (pontilhada com seta), "thick" (grossa com seta).
    """

    source: str
    target: str
    label: str = ""
    kind: str = "arrow"
    style: StyleLike = None

    def __post_init__(self) -> None:
        _check_text(self.source, "GraphEdge: a origem")
        _check_text(self.target, "GraphEdge: o destino")
        if self.kind not in EDGE_KINDS:
            raise ValueError(f"tipo de aresta desconhecido: {self.kind!r} (opções: {', '.join(EDGE_KINDS)})")
        as_style(self.style)


@dataclass(frozen=True)
class Graph:
    """Grafo imutável: nós, arestas e a direção do desenho.

        g = Graph(direction="right")
        g = g.add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b", "ok"))   # devolve um grafo novo

    Direções: "down", "right", "up" e "left". Arestas repetidas, laços e ciclos são aceitos.
    """

    nodes: tuple[GraphNode, ...] = ()
    edges: tuple[GraphEdge, ...] = ()
    direction: str = "down"

    def __post_init__(self) -> None:
        object.__setattr__(self, "nodes", tuple(self.nodes))
        object.__setattr__(self, "edges", tuple(self.edges))
        if self.direction not in DIRECTIONS:
            raise ValueError(f"direção desconhecida: {self.direction!r} (opções: {', '.join(DIRECTIONS)})")
        ids = [n.id for n in self.nodes]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            raise ValueError(f"nó repetido no grafo: {', '.join(repeated)}")
        known = set(ids)
        for e in self.edges:
            for end in (e.source, e.target):
                if end not in known:
                    raise ValueError(f"aresta {e.source!r} → {e.target!r}: o nó {end!r} não existe no grafo")

    def add(self, *items: GraphNode | GraphEdge) -> Graph:
        """Grafo novo com os nós e arestas acrescentados (na ordem dada)."""
        for item in items:
            if not isinstance(item, (GraphNode, GraphEdge)):
                raise TypeError(f"Graph.add: esperava GraphNode ou GraphEdge, recebi {type(item).__name__}")
        nodes = tuple(i for i in items if isinstance(i, GraphNode))
        edges = tuple(i for i in items if isinstance(i, GraphEdge))
        return replace(self, nodes=self.nodes + nodes, edges=self.edges + edges)

    def node(self, node_id: str) -> GraphNode:
        for n in self.nodes:
            if n.id == node_id:
                return n
        raise ValueError(f"o nó {node_id!r} não existe no grafo")


@dataclass(frozen=True)
class EdgeRoute:
    """Desenho de uma aresta: pontos (x, y) ligados por trechos retos e a área do rótulo, se houver."""

    edge: GraphEdge
    points: tuple[Cell, ...]
    label: Rect | None = None


@dataclass(frozen=True)
class Layout:
    """Resultado de `layout_graph`: caixas dos nós e rotas das arestas, em células.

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
        raise ValueError(f"o nó {node_id!r} não está no layout")


# ---------------------------------------------------------------- passos 1 e 2: ciclos e camadas


def back_edges(ids: tuple[str, ...], pairs: dict[int, tuple[str, str]]) -> frozenset[int]:
    """Arestas que voltam para um nó ainda na pilha da busca em profundidade (fecham ciclos)."""
    succ: dict[str, list[tuple[str, int]]] = {i: [] for i in ids}
    for k, (s, t) in pairs.items():
        if s != t:
            succ[s].append((t, k))
    state: dict[str, bool] = {}  # True: na pilha; False: terminado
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
    """Camada de cada nó pelo caminho mais longo a partir das fontes (o grafo precisa ser acíclico)."""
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
    """Partes desconexas do grafo, cada uma com os nós na ordem original."""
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


# ---------------------------------------------------------------- passos 3 e 4: nós falsos e ordem


def chain(k: int, pair: tuple[str, str], layer: dict[str, int]) -> tuple[Key, ...]:
    """Caminho da aresta k camada a camada: origem, um nó falso por camada pulada, destino."""
    s, t = pair
    return (s, *((k, n) for n in range(layer[s] + 1, layer[t])), t)


def group_layers(ids: tuple[str, ...], chains: dict[int, tuple[Key, ...]],
                 layer: dict[str, int]) -> tuple[tuple[Key, ...], ...]:
    """Nós de cada camada: os reais na ordem original e depois os falsos."""
    count = max(layer.values(), default=-1) + 1
    buckets: list[list[Key]] = [[] for _ in range(count)]
    for i in ids:
        buckets[layer[i]].append(i)
    for path in chains.values():
        for dummy in path[1:-1]:
            if isinstance(dummy, tuple):  # sempre: o meio do caminho só tem nós falsos
                buckets[dummy[1]].append(dummy)
    return tuple(tuple(b) for b in buckets)


def crossings(layers: tuple[tuple[Key, ...], ...], links: tuple[tuple[Key, Key], ...]) -> int:
    """Quantos pares de ligações se cruzam entre camadas vizinhas."""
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
    """Ordena a camada pelo baricentro dos vizinhos na camada `ref`; sem vizinhos, fica onde está."""
    index = {k: i for i, k in enumerate(ref)}

    def barycenter(item: tuple[int, Key]) -> tuple[float, int]:
        i, k = item
        near = [index[n] for n in neighbors.get(k, ()) if n in index]
        return (sum(near) / len(near) if near else float(i), i)

    return tuple(k for _, k in sorted(enumerate(layer), key=barycenter))


def order_layers(layers: tuple[tuple[Key, ...], ...],
                 links: tuple[tuple[Key, Key], ...]) -> tuple[tuple[Key, ...], ...]:
    """Reduz cruzamentos com passadas de baricentro, guardando a melhor ordem vista."""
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


# ---------------------------------------------------------------- passo 5: tamanhos, coordenadas e rotas


@dataclass(frozen=True)
class _Plan:
    """Camadas de um componente já ordenadas, com o caminho de cada aresta."""

    dag: dict[int, tuple[str, str]]  # aresta -> (de cima, de baixo), já sem ciclos
    back: frozenset[int]  # arestas invertidas para quebrar ciclos
    loops: tuple[int, ...]  # laços (origem == destino)
    layers: tuple[tuple[Key, ...], ...]
    labels: dict[int, Key]  # aresta -> nó falso que carrega o rótulo
    links: tuple[tuple[Key, Key, tuple[int, int]], ...]  # (de cima, de baixo, (aresta, trecho))
    labeled: bool  # com rótulos, cada aresta ganha uma camada só para eles


def _plan(graph: Graph, ids: tuple[str, ...], edge_ids: tuple[int, ...]) -> _Plan:
    pairs = {k: (graph.edges[k].source, graph.edges[k].target) for k in edge_ids}
    back = back_edges(ids, pairs)
    dag = {k: (t, s) if k in back else (s, t) for k, (s, t) in pairs.items()}
    loops = tuple(k for k, (s, t) in dag.items() if s == t)
    straight = tuple(k for k in edge_ids if k not in loops)
    labeled = any(graph.edges[k].label for k in straight)
    scale = 2 if labeled else 1  # camadas ímpares ficam para os rótulos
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
    """(largura, altura) -> (transversal, camada)."""
    return (size[1], size[0]) if horizontal else size


def _sizes(graph: Graph, nodes: dict[str, GraphNode], plan: _Plan,
           horizontal: bool) -> tuple[dict[Key, tuple[int, int]], dict[Key, int]]:
    """Tamanho de cada caixa (transversal, camada) e a largura reservada na camada (com laços)."""
    box: dict[Key, tuple[int, int]] = {k: (1, 1) for layer in plan.layers for k in layer}
    for k in box:
        if isinstance(k, str):
            w, h = _text_size(nodes[k].label, BOX_PAD + 1)  # + 1: a borda
            box[k] = _oriented((w, h + 2), horizontal)
    for k, dummy in plan.labels.items():
        box[dummy] = _oriented(_text_size(graph.edges[k].label, LABEL_PAD), horizontal)
    for k, count in _port_counts(plan).items():
        if isinstance(k, str):  # uma célula livre entre portas vizinhas
            box[k] = (max(box[k][0], 2 * count + 1), box[k][1])
    slot = {k: size[0] for k, size in box.items()}
    for k in plan.loops:
        node, label = plan.dag[k][0], graph.edges[k].label
        extra = SELF_LOOP_SPAN + (1 + _oriented(_text_size(label, LABEL_PAD), horizontal)[0] if label else 0)
        slot[node] = max(slot[node], box[node][0] + extra)
    return box, slot


def _port_counts(plan: _Plan) -> dict[Key, int]:
    """Maior número de arestas num mesmo lado de cada nó."""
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
    """Deslocamento de cada ponto de saída a partir do início da caixa, espalhados e sem usar os cantos."""
    if width <= 2:
        return [width // 2] * count
    inner = width - 2
    return [1 + (2 * j + 1) * inner // (2 * count) for j in range(count)]


def port_offsets(plan: _Plan, box: dict[Key, tuple[int, int]]) -> dict[tuple, int]:
    """Deslocamento de cada ponta a partir do início do nó: (trecho, "far") na borda de baixo do nó de cima e
    (trecho, "near") na borda de cima do nó de baixo. As pontas seguem a ordem dos vizinhos na camada."""
    index = {k: i for layer in plan.layers for i, k in enumerate(layer)}
    sides: dict[tuple[Key, str], list[tuple[float, tuple[int, int]]]] = {}
    for u, v, link in plan.links:
        sides.setdefault((u, "far"), []).append((index[v], link))
        sides.setdefault((v, "near"), []).append((index[u], link))
    for k in plan.loops:  # o laço sai pela última ponta, do lado em que ele é desenhado
        sides.setdefault((plan.dag[k][0], "far"), []).append((float("inf"), (k, -1)))
    offsets = {}
    for (key, side), entries in sides.items():
        for (_, link), offset in zip(sorted(entries), _port_columns(box[key][0], len(entries)), strict=True):
            offsets[(link, side)] = offset
    return offsets


def _neighbors(links: tuple[tuple[Key, Key, tuple[int, int]], ...]) -> tuple[dict, dict]:
    """Vizinhos de cima e de baixo de cada nó, com o trecho que os liga."""
    up: dict[Key, list[tuple[Key, tuple[int, int]]]] = {}
    down: dict[Key, list[tuple[Key, tuple[int, int]]]] = {}
    for u, v, link in links:
        down.setdefault(u, []).append((v, link))
        up.setdefault(v, []).append((u, link))
    return up, down


def _align(layer: tuple[Key, ...], pos: dict[Key, int], neighbors: dict, sides: tuple[str, str],
           offsets: dict[tuple, int], slot: dict[Key, int], gap: int) -> dict[Key, int]:
    """Puxa cada nó para deixar retas as ligações com os vizinhos, sem trocar a ordem nem encostar nos lados."""
    mine, theirs = sides
    wanted = []
    for k in layer:
        near = neighbors.get(k, ())
        aims = sorted(pos[n] + offsets[(link, theirs)] - offsets[(link, mine)] for n, link in near)
        wanted.append(aims[(len(aims) - 1) // 2] if aims else pos[k])  # mediana: deixa ao menos uma reta
    left: list[int] = []
    for i in range(len(layer)):
        left.append(wanted[i] if i == 0 else max(wanted[i], left[-1] + slot[layer[i - 1]] + gap))
    right = list(wanted)
    for i in range(len(layer) - 2, -1, -1):
        right[i] = min(wanted[i], right[i + 1] - gap - slot[layer[i]])
    # a média de duas soluções válidas também é válida: espalha por igual quem disputa o mesmo lugar
    return {**pos, **{k: (a + b) // 2 for k, a, b in zip(layer, left, right, strict=True)}}


def place_cross(plan: _Plan, offsets: dict[tuple, int], slot: dict[Key, int], gap: int) -> dict[Key, int]:
    """Início de cada nó no eixo transversal, alinhando nós ligados e mantendo a ordem das camadas."""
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
    """Coluna de cada ponta já posicionada."""
    owner: dict[tuple, Key] = {}
    for u, v, link in plan.links:
        owner[(link, "far")], owner[(link, "near")] = u, v
    for k in plan.loops:
        owner[((k, -1), "far")] = plan.dag[k][0]
    return {key: pos[owner[key]] + offset for key, offset in offsets.items()}


def assign_tracks(jogs: tuple[tuple[tuple[int, int], int, int], ...]) -> dict[tuple[int, int], int]:
    """Faixa de cada desvio (trecho, coluna de saída, coluna de chegada) num vão entre camadas.

    Algoritmo do lado esquerdo: cada faixa recebe desvios que não se sobrepõem. Quem sai por uma coluna fica
    acima de quem chega nela, para as linhas verticais não se juntarem.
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
        if not taken:  # restrições em ciclo: força o primeiro
            taken = [remaining[0][0]]
        track.update(dict.fromkeys(taken, row))
        remaining = [j for j in remaining if j[0] not in track]
        row += 1
    return track


def _gaps(plan: _Plan, where: dict[Key, int], ports: dict[tuple, int],
          rank_gap: int) -> tuple[dict[tuple[int, int], int], list[int]]:
    """Faixas dos desvios e o tamanho de cada vão (cabem as faixas, a seta e um respiro)."""
    base = max(1, rank_gap // 2) if plan.labeled else rank_gap  # com rótulos há o dobro de vãos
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
    """(início, extensão) de cada camada no eixo das camadas."""
    bands, r = [], 0
    for i, layer in enumerate(layers):
        extent = max((box[k][1] for k in layer), default=1)
        bands.append((r, extent))
        r += extent + (gaps[i] if i < len(gaps) else 0)
    return bands


def simplify(points: list[Cell]) -> tuple[Cell, ...]:
    """Tira pontos repetidos e os do meio de trechos retos."""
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
    """Layout de um componente no eixo abstrato: (c, r) = (transversal, camada)."""

    boxes: dict[str, Box4]
    routes: dict[int, tuple[Cell, ...]]
    labels: dict[int, Box4]
    extent: int  # largura transversal ocupada


@dataclass(frozen=True)
class _Geometry:
    """Posições finais de um componente: caixas (c, r, cw, rw), portas e faixas dos desvios."""

    rects: dict[Key, Box4]
    ports: dict[tuple, int]
    tracks: dict[tuple[int, int], int]
    gap_rows: list[int]  # primeira linha de cada vão


def _link_points(link: tuple[int, int], u: Key, v: Key, geo: _Geometry, layer: int) -> list[Cell]:
    """Trecho entre camadas vizinhas: desce, desvia na faixa do vão (se preciso) e chega na borda."""
    _, ru, _, rwu = geo.rects[u]
    a = (geo.ports[(link, "far")], ru + rwu - 1)
    b = (geo.ports[(link, "near")], geo.rects[v][1])
    if a[0] == b[0]:
        return [a, b]
    row = geo.gap_rows[layer] + 1 + geo.tracks[link]
    return [a, (a[0], row), (b[0], row), b]


def _loop_points(k: int, node: str, geo: _Geometry) -> tuple[Cell, ...]:
    """Laço: sai pela borda de baixo, contorna o lado e volta pela borda lateral, na primeira linha do texto."""
    c, r, cw, rw = geo.rects[node]
    port, far, side = geo.ports[((k, -1), "far")], r + rw - 1, c + cw - 1
    outer = side + SELF_LOOP_SPAN
    return ((port, far), (port, far + 1), (outer, far + 1), (outer, r + 1), (side, r + 1))


def _loop_label(k: int, node: str, graph: Graph, geo: _Geometry, horizontal: bool) -> Box4:
    c, r, cw, rw = geo.rects[node]
    lc, lr = _oriented(_text_size(graph.edges[k].label, LABEL_PAD), horizontal)
    return (c + cw - 1 + SELF_LOOP_SPAN + 2, r + (rw - lr) // 2, lc, lr)


def _route_all(graph: Graph, plan: _Plan, geo: _Geometry, horizontal: bool) -> tuple[dict, dict]:
    """Pontos de cada aresta (da origem ao destino) e a área de cada rótulo."""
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
    """Gira o eixo abstrato para a direção do grafo e monta o Layout."""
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
    """Layout em camadas do grafo, em células. O resultado é guardado em cache (o grafo é imutável).

        layout_graph(g).box("a")             # Rect da caixa
        layout_graph(g, rank_gap=5)          # mais espaço entre as camadas
    """
    if rank_gap < 1 or node_gap < 1:
        raise ValueError(f"layout_graph: rank_gap e node_gap precisam ser >= 1 (recebi {rank_gap}, {node_gap})")
    nodes = {n.id: n for n in graph.nodes}
    pairs = tuple((e.source, e.target) for e in graph.edges)
    boxes: dict[str, Box4] = {}
    routes: dict[int, tuple[Cell, ...]] = {}
    labels: dict[int, Box4] = {}
    offset = 0
    horizontal = graph.direction in ("right", "left")
    for ids in components(tuple(nodes), pairs):  # componentes desconexos ficam lado a lado
        members = set(ids)
        edge_ids = tuple(k for k, (s, _) in enumerate(pairs) if s in members)
        part = _shift(_layout_part(graph, nodes, ids, edge_ids, horizontal, rank_gap, node_gap), offset)
        boxes.update(part.boxes)
        routes.update(part.routes)
        labels.update(part.labels)
        offset = part.extent + node_gap
    return _finish(graph, boxes, routes, labels)
