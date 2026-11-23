"""Diagramas no terminal: grafos (fluxogramas), diagramas de sequência e uma pequena linguagem de texto.

    Diagram('''
    fluxo direita
      A[Início] --> B{Decisão}
      B -->|sim| C(Processa)
    ''')
    GraphView(grafo, selected="b", id="g")        # alvos de clique: ("g", id_do_nó)
    SequenceView(Sequence().message("Cliente", "API", "GET").reply("API", "Cliente", "200"))
"""

from __future__ import annotations

import re
from collections.abc import Hashable
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import pairwise
from typing import Union

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Component, Node, Text
from ..render.style import BORDERS, Style, as_style
from ..render.text import str_width
from .graph import EdgeRoute, Graph, GraphEdge, GraphNode, layout_graph

# ---------------------------------------------------------------- caracteres de linha

N, E, S, W = 1, 2, 4, 8  # direções que saem de uma célula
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

# (topo-esq, topo-dir, base-esq, base-dir, horizontal, vertical) de cada forma de nó
SHAPE_BORDERS = {
    "box": BORDERS["square"],
    "round": BORDERS["rounded"],
    "diamond": ("╱", "╲", "╲", "╱", "─", "│"),
    "circle": BORDERS["double"],
}
# junção na borda de onde sai (ou chega sem seta) uma aresta: lado da caixa -> caractere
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
    """Lado da caixa em que fica o ponto (x, y), ou None se não estiver na borda."""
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
    """Rascunho de linhas: junta as direções de cada célula e escolhe o caractere de junção no fim."""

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
    """Desenho de um `Graph`: caixas, arestas ortogonais com junções, setas e rótulos.

        GraphView(Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b")), selected="a", id="g")

    Cada nó é alvo de clique `(id, id_do_nó)`; o `selected` fica destacado com `$primary`. Não rola sozinho:
    para grafos maiores que a tela, use `Viewport`.
    """

    __slots__ = ("graph", "selected")

    def __init__(self, graph: Graph, *, selected: str | None = None, id: Hashable | None = None, **layout) -> None:
        super().__init__(id=id, **layout)
        if not isinstance(graph, Graph):
            raise TypeError(f"GraphView: esperava um Graph, recebi {type(graph).__name__}")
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
        """Seta perto do destino e rótulo sobre a linha."""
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
        """Junção na borda de onde a aresta sai (e de onde chega, se não tiver seta)."""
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


# ---------------------------------------------------------------- diagrama de sequência

STEP_KINDS = ("message", "reply", "note")
PARTICIPANT_PAD = 1  # espaço dentro da caixa do participante
PARTICIPANT_GAP = 2  # espaço mínimo entre caixas vizinhas
MESSAGE_PAD = 2  # espaço entre o texto da mensagem e as linhas de vida
NOTE_PAD = 1  # espaço dentro da nota
SELF_LOOP_WIDTH = 3  # "├─┐" de uma mensagem para si mesmo
HEAD_ROWS = 3  # caixas dos participantes
MESSAGE_ROWS = 2  # texto e seta
SELF_ROWS = 4  # respiro e o laço de três linhas
NOTE_ROWS = 4  # respiro e a caixa de três linhas
TAIL_ROWS = 1  # linha de vida depois do último passo
SEQUENCE_CACHE = 64

LIFELINE_STYLE = Style(fg="$border")
ACTIVE_STYLE = Style(fg="$primary")
NOTE_STYLE = Style(fg="$fg", bg="$surface")


@dataclass(frozen=True)
class SequenceStep:
    """Um passo da sequência: mensagem ("message"), resposta ("reply") ou nota ("note", só `source`).

        SequenceStep("message", "Cliente", "API", "GET /users")
    """

    kind: str
    source: str
    target: str = ""
    text: str = ""

    def __post_init__(self) -> None:
        if self.kind not in STEP_KINDS:
            raise ValueError(f"passo desconhecido: {self.kind!r} (opções: {', '.join(STEP_KINDS)})")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("o participante precisa ser um texto não vazio")
        if self.kind != "note" and (not isinstance(self.target, str) or not self.target.strip()):
            raise ValueError("a mensagem precisa de um destino")
        if not isinstance(self.text, str) or "\n" in self.text:
            raise ValueError("o texto de um passo é uma linha só")


@dataclass(frozen=True)
class Sequence:
    """Diagrama de sequência (escada): participantes no topo e mensagens em ordem, de cima para baixo.

        s = Sequence(("Cliente", "API")).message("Cliente", "API", "GET /users").reply("API", "Cliente", "200")
        s = s.note("API", "cache por 60 s")

    Chamadas são linhas cheias e respostas, tracejadas. Uma resposta fecha a última chamada recebida por quem
    responde, e o trecho entre as duas vira uma barra de ativação. Participantes novos entram sozinhos.
    """

    participants: tuple[str, ...] = ()
    steps: tuple[SequenceStep, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "participants", tuple(self.participants))
        object.__setattr__(self, "steps", tuple(self.steps))
        for p in self.participants:
            if not isinstance(p, str) or not p.strip() or "\n" in p:
                raise ValueError(f"participante inválido: {p!r} (use um texto de uma linha)")
        if len(set(self.participants)) != len(self.participants):
            raise ValueError("participante repetido na sequência")
        known = set(self.participants)
        for step in self.steps:
            for who in (step.source, step.target) if step.kind != "note" else (step.source,):
                if who not in known:
                    raise ValueError(f"o participante {who!r} não existe na sequência")

    def participant(self, *names: str) -> Sequence:
        """Sequência nova com os participantes que ainda não existiam (na ordem dada)."""
        new = tuple(dict.fromkeys(n for n in names if n not in self.participants))
        return replace(self, participants=self.participants + new) if new else self

    def _add(self, step: SequenceStep) -> Sequence:
        names = (step.source,) if step.kind == "note" else (step.source, step.target)
        grown = self.participant(*names)
        return replace(grown, steps=grown.steps + (step,))

    def message(self, source: str, target: str, text: str = "") -> Sequence:
        return self._add(SequenceStep("message", source, target, text))

    def reply(self, source: str, target: str, text: str = "") -> Sequence:
        return self._add(SequenceStep("reply", source, target, text))

    def note(self, participant: str, text: str) -> Sequence:
        return self._add(SequenceStep("note", participant, "", text))


def activations(seq: Sequence) -> tuple[tuple[str, int, int], ...]:
    """Barras de ativação (participante, passo da chamada, passo da resposta)."""
    pending: dict[str, tuple[int, ...]] = {}
    bars = []
    for i, step in enumerate(seq.steps):
        if step.kind == "message" and step.source != step.target:
            pending[step.target] = (*pending.get(step.target, ()), i)
        elif step.kind == "reply" and pending.get(step.source):
            *rest, start = pending[step.source]
            pending[step.source] = tuple(rest)
            bars.append((step.source, start, i))
    return tuple(bars)


@dataclass(frozen=True)
class SequenceLayout:
    """Geometria de uma sequência: centro e largura de cada participante e linha de cada passo."""

    centers: tuple[int, ...]
    widths: tuple[int, ...]
    rows: tuple[int, ...]
    width: int
    height: int


def _reach(seq: Sequence, widths: list[int]) -> tuple[list[int], list[int]]:
    """Quanto cada participante ocupa à esquerda e à direita da linha de vida (caixa, notas, laços)."""
    left = [w // 2 for w in widths]
    right = [w - w // 2 - 1 for w in widths]
    index = {p: i for i, p in enumerate(seq.participants)}
    for step in seq.steps:
        i, size = index[step.source], str_width(step.text)
        if step.kind == "note":
            note = size + 2 * (NOTE_PAD + 1)
            left[i], right[i] = max(left[i], note // 2), max(right[i], note - note // 2 - 1)
        elif step.source == step.target:
            right[i] = max(right[i], SELF_LOOP_WIDTH + 1 + size)
    return left, right


def _centers(seq: Sequence, widths: list[int]) -> tuple[list[int], int]:
    left, right = _reach(seq, widths)
    index = {p: i for i, p in enumerate(seq.participants)}
    need = {(i, i + 1): right[i] + PARTICIPANT_GAP + left[i + 1] + 1 for i in range(len(widths) - 1)}
    for step in seq.steps:
        if step.kind != "note" and step.source != step.target:
            i, j = sorted((index[step.source], index[step.target]))
            need[(i, j)] = max(need.get((i, j), 0), str_width(step.text) + 2 * MESSAGE_PAD + 1)
    centers: list[int] = []
    for j in range(len(widths)):
        reach = [centers[i] + need[(i, j)] for i in range(j) if (i, j) in need]
        centers.append(max(reach, default=left[0]))
    width = centers[-1] + right[-1] + 1 if centers else 0
    return centers, width


@lru_cache(maxsize=SEQUENCE_CACHE)
def sequence_layout(seq: Sequence) -> SequenceLayout:
    """Geometria da sequência (guardada em cache: a sequência é imutável)."""
    widths = [str_width(p) + 2 * (PARTICIPANT_PAD + 1) for p in seq.participants]
    centers, width = _centers(seq, widths)
    rows, y = [], HEAD_ROWS
    for step in seq.steps:
        rows.append(y)
        if step.kind == "note":
            y += NOTE_ROWS
        elif step.source == step.target:
            y += SELF_ROWS
        else:
            y += MESSAGE_ROWS
    height = y + TAIL_ROWS if seq.participants else 0
    return SequenceLayout(tuple(centers), tuple(widths), tuple(rows), width, height)


def _frame(buf: Buffer, area: Rect, corners: tuple[str, ...], cell: tuple, clip: Rect) -> None:
    """Borda de caixa simples (os seis caracteres de `BORDERS`)."""
    tl, tr, bl, br, hz, vt = corners
    x, y, w, h = area
    buf.put(x, y, tl + hz * (w - 2) + tr, cell, clip)
    buf.put(x, y + h - 1, bl + hz * (w - 2) + br, cell, clip)
    for yy in range(y + 1, y + h - 1):
        buf.put(x, yy, vt, cell, clip)
        buf.put(x + w - 1, yy, vt, cell, clip)


class SequenceView(Node):
    """Desenho de uma `Sequence`: participantes, linhas de vida, mensagens, notas e barras de ativação.

        SequenceView(Sequence().message("Cliente", "API", "GET").reply("API", "Cliente", "200 OK"), id="seq")

    Com `id`, cada participante é alvo de clique `(id, nome)`.
    """

    __slots__ = ("sequence",)

    def __init__(self, sequence: Sequence, *, id: Hashable | None = None, **layout) -> None:
        super().__init__(id=id, **layout)
        if not isinstance(sequence, Sequence):
            raise TypeError(f"SequenceView: esperava uma Sequence, recebi {type(sequence).__name__}")
        self.sequence = sequence

    def _measure(self, max_w: int) -> tuple[int, int]:
        lay = sequence_layout(self.sequence)
        return min(lay.width, max_w), lay.height

    def _render(self, buf: Buffer, rect: Rect) -> None:
        seq, lay = self.sequence, sequence_layout(self.sequence)
        index = {p: i for i, p in enumerate(seq.participants)}
        active = {(index[p], y) for p, a, b in activations(seq) for y in range(lay.rows[a] + 1, lay.rows[b] + 2)}
        for i, c in enumerate(lay.centers):
            for y in range(HEAD_ROWS, lay.height):
                on = (i, y) in active
                buf.put(rect.x + c, rect.y + y, "┃" if on else "│", (ACTIVE_STYLE if on else LIFELINE_STYLE).cell,
                        rect)
        for step, y in zip(seq.steps, lay.rows, strict=True):
            if step.kind == "note":
                self._note(buf, rect, lay.centers[index[step.source]], y, step.text)
            elif step.source == step.target:
                self._self_message(buf, rect, lay.centers[index[step.source]], y, step, active, index)
            else:
                self._message(buf, rect, lay, y, step, active, index)
        self._heads(buf, rect, lay)

    def _message(self, buf: Buffer, clip: Rect, lay: SequenceLayout, y: int, step: SequenceStep,
                 active: set, index: dict[str, int]) -> None:
        i, j = index[step.source], index[step.target]
        a, b = lay.centers[i], lay.centers[j]
        size = str_width(step.text)
        label_x = min(a, b) + 1 + (abs(b - a) - 1 - size) // 2
        buf.put(clip.x + label_x, clip.y + y, step.text, LABEL_STYLE.cell, clip)
        d = 1 if b > a else -1
        lifelines = set(lay.centers)
        line = "┄" if step.kind == "reply" else "─"
        row = clip.y + y + 1
        for x in range(a + d, b - d, d):
            buf.put(clip.x + x, row, "┼" if x in lifelines else line, EDGE_STYLE.cell, clip)
        on = (i, y + 1) in active
        start = ("┠" if on else "├") if d > 0 else ("┨" if on else "┤")
        buf.put(clip.x + a, row, start, (ACTIVE_STYLE if on else LIFELINE_STYLE).cell, clip)
        buf.put(clip.x + b - d, row, ARROWS[E] if d > 0 else ARROWS[W], EDGE_STYLE.cell, clip)

    def _self_message(self, buf: Buffer, clip: Rect, c: int, y: int, step: SequenceStep, active: set,
                      index: dict[str, int]) -> None:
        dashed = step.kind == "reply"
        x, top = clip.x + c, clip.y + y + 1
        on = (index[step.source], y + 1) in active
        buf.put(x, top, "┠" if on else "├", (ACTIVE_STYLE if on else LIFELINE_STYLE).cell, clip)
        buf.put(x + 1, top, ("┄" if dashed else "─") + "┐", EDGE_STYLE.cell, clip)
        buf.put(x + SELF_LOOP_WIDTH + 1, top, step.text, LABEL_STYLE.cell, clip)
        buf.put(x + 2, top + 1, "┆" if dashed else "│", EDGE_STYLE.cell, clip)
        buf.put(x + 1, top + 2, ARROWS[W] + "┘", EDGE_STYLE.cell, clip)

    def _note(self, buf: Buffer, clip: Rect, c: int, y: int, text: str) -> None:
        w = str_width(text) + 2 * (NOTE_PAD + 1)
        area = Rect(clip.x + c - w // 2, clip.y + y + 1, w, NOTE_ROWS - 1)
        buf.fill(area, " ", NOTE_STYLE.cell)
        _frame(buf, area, BORDERS["square"], (NOTE_STYLE | LIFELINE_STYLE).cell, clip)
        buf.put(area.x + NOTE_PAD + 1, area.y + 1, text, NOTE_STYLE.cell, clip)

    def _heads(self, buf: Buffer, clip: Rect, lay: SequenceLayout) -> None:
        name_cell, border = Style(bold=True).cell, BORDER_STYLE.cell
        for name, c, w in zip(self.sequence.participants, lay.centers, lay.widths, strict=True):
            area = Rect(clip.x + c - w // 2, clip.y, w, HEAD_ROWS)
            buf.fill(area.inset(1, 1, 1, 1), " ", Style().cell)
            _frame(buf, area, BORDERS["rounded"], border, clip)
            buf.put(area.x + PARTICIPANT_PAD + 1, area.y + 1, name, name_cell, clip)
            if lay.height > HEAD_ROWS:
                buf.put(clip.x + c, area.y + HEAD_ROWS - 1, "┬", border, clip)
            if self.id is not None:
                buf.regions.append(((self.id, name), area))


# ---------------------------------------------------------------- linguagem de texto

PARSE_CACHE = 128
COMMENTS = ("#", "%%")
FLOW_HEADERS = ("fluxo", "graph", "flowchart")
SEQUENCE_HEADERS = ("sequencia", "sequência", "sequencediagram")
FLOW_DIRECTIONS = {
    "": "down", "baixo": "down", "direita": "right", "cima": "up", "esquerda": "left",
    "td": "down", "tb": "down", "lr": "right", "bt": "up", "rl": "left",
}
FLOW_UNSUPPORTED = ("subgraph", "end", "style", "classdef", "class", "click", "linkstyle", "direction")
SEQUENCE_IGNORED = ("autonumber", "activate", "deactivate")  # a ativação já é automática
SEQUENCE_UNSUPPORTED = ("loop", "alt", "else", "opt", "par", "and", "end", "rect", "critical", "break", "box")
SHAPE_OPENERS = (("((", "))", "circle"), ("(", ")", "round"), ("[", "]", "box"), ("{", "}", "diamond"))

NODE_RE = re.compile(r"\s*(?P<id>\w+)(?P<shape>\(\(.*?\)\)|\(.*?\)|\[.*?\]|\{.*?\})?\s*")
EDGE_RE = re.compile(r"(?P<op>-\.+->?|={2,}>|={3,}|-{2,}>|-{3,})\s*(?:\|(?P<label>[^|]*)\|)?\s*")
# rótulo no meio da seta, como no Mermaid: `A -- texto --> B`, `A -. texto .-> B`, `A == texto ==> B`
# shortcut: também casa dentro do texto de um nó (`A[x -- y --> z]`); trocar por um tokenizador se aparecer
INLINE_LABEL_RE = re.compile(
    r"(?<![-=.])(?:--(?![-.>])\s*(?P<l1>[^|]+?)\s*(?P<o1>-{2,}>|-{3,})"
    r"|-\.(?![-.>])\s*(?P<l2>[^|]+?)\s*\.+-(?P<o2>>?)"
    r"|==(?![=>])\s*(?P<l3>[^|]+?)\s*(?P<o3>={2,}>|={3,}))")
PARTICIPANT_RE = re.compile(r"(?:participant|participante|actor|ator)\s+(?P<name>.+?)(?:\s+as\s+(?P<label>.+))?$",
                            re.IGNORECASE)
NOTE_RE = re.compile(r"(?:nota|note)\s+(?:(?:over|sobre|left of|right of)\s+)?(?P<who>[^:]+?)\s*:\s*(?P<text>.*)$",
                     re.IGNORECASE)
MESSAGE_RE = re.compile(r"(?P<a>[^:]+?)\s*(?P<op>--?(?:>>|>|x|\)))\s*[+-]?\s*(?P<b>[^:]+?)\s*(?::\s*(?P<text>.*))?$")

Diagramable = Union[Graph, Sequence]


def _strip_comment(line: str) -> str:
    """Tira o comentário (# ou %%) do fim da linha, fora de colchetes, de |rótulos| e do texto depois de ':'."""
    depth, in_label = 0, False
    for i, ch in enumerate(line):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch == "|":
            in_label = not in_label
        elif depth or in_label:
            continue
        elif ch == ":":
            return line  # texto livre de mensagem ou nota
        elif line.startswith(COMMENTS, i) and (i == 0 or line[i - 1].isspace()):
            return line[:i]
    return line


def _clean_label(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        text = text[1:-1]
    return re.sub(r"<br\s*/?>", "\n", text)


def _flow_node(text: str, pos: int) -> tuple[GraphNode, bool, int]:
    """Nó em `pos`: id e forma opcional. Devolve o nó, se a forma foi dada e onde o texto continua."""
    m = NODE_RE.match(text, pos)
    if m is None:
        raise ValueError(f"esperava um nó (como A ou A[texto]) em {text[pos:].strip()!r}")
    end = m.end()
    if end < len(text) and text[end] in "([{":
        raise ValueError(f"forma sem fechamento em {text[end:]!r}")
    shape_text = m["shape"]
    if not shape_text:
        return GraphNode(m["id"]), False, end
    for opener, closer, shape in SHAPE_OPENERS:
        if shape_text.startswith(opener) and shape_text.endswith(closer):
            label = _clean_label(shape_text[len(opener):-len(closer)])
            return GraphNode(m["id"], label, shape), True, end
    raise ValueError(f"forma desconhecida em {shape_text!r}")


def _edge_kind(op: str) -> str:
    if "." in op:
        return "dotted"
    if "=" in op:
        return "thick"
    return "arrow" if op.endswith(">") else "line"


def _inline_label(m: re.Match) -> str:
    """`-- texto -->` vira `-->|texto|`, a forma que o resto do parser entende."""
    if m["l1"] is not None:
        return f"{m['o1']}|{m['l1']}|"
    if m["l2"] is not None:
        return f"-.-{m['o2']}|{m['l2']}|"
    return f"{m['o3']}|{m['l3']}|"


def _flow_statement(text: str) -> tuple[list[tuple[GraphNode, bool]], list[GraphEdge]]:
    """Uma linha de fluxo: `A[x] --> B --> C`, com rótulos opcionais `-->|texto|`."""
    text = INLINE_LABEL_RE.sub(_inline_label, text)
    node, explicit, pos = _flow_node(text, 0)
    found, edges = [(node, explicit)], []
    while pos < len(text):
        m = EDGE_RE.match(text, pos)
        if m is None:
            raise ValueError(f"esperava uma seta (-->, ---, -.->, ==>) em {text[pos:]!r}")
        target, explicit, pos = _flow_node(text, m.end())
        edges.append(GraphEdge(found[-1][0].id, target.id, _clean_label(m["label"] or ""), _edge_kind(m["op"])))
        found.append((target, explicit))
    return found, edges


def _parse_flow(direction: str, lines: list[tuple[int, str]]) -> Graph:
    nodes: dict[str, GraphNode] = {}
    edges: list[GraphEdge] = []
    for n, text in lines:
        word = text.split()[0].lower()
        try:
            if word in FLOW_UNSUPPORTED:
                raise ValueError(f"{word!r} ainda não é suportado")
            found, new_edges = _flow_statement(text)
        except ValueError as e:
            raise ValueError(f"linha {n}: {e}") from None
        for node, explicit in found:
            if explicit or node.id not in nodes:  # a última forma dada vale
                nodes[node.id] = node
        edges.extend(new_edges)
    return Graph(tuple(nodes.values()), tuple(edges), direction)


def _sequence_statement(text: str, seq: Sequence, names: dict[str, str]) -> Sequence:
    """Uma linha de sequência: participante, nota ou mensagem. `names` traduz os apelidos (`as`)."""
    m = PARTICIPANT_RE.match(text)
    if m:
        name = m["name"].strip()
        names[name] = (m["label"] or name).strip()
        return seq.participant(names[name])
    m = NOTE_RE.match(text)
    if m:
        who = m["who"].split(",")[0].strip()
        return seq.note(names.get(who, who), m["text"].strip())
    m = MESSAGE_RE.match(text)
    if m:
        a, b = m["a"].strip(), m["b"].strip()
        build = seq.reply if m["op"].startswith("--") else seq.message
        return build(names.get(a, a), names.get(b, b), (m["text"] or "").strip())
    raise ValueError(f"não entendi {text!r} (esperava 'A -> B: texto', 'A --> B: texto' ou 'nota A: texto')")


def _parse_sequence(lines: list[tuple[int, str]]) -> Sequence:
    seq, names = Sequence(), {}
    for n, text in lines:
        word = text.split()[0].lower()
        if word in SEQUENCE_IGNORED:
            continue
        try:
            if word in SEQUENCE_UNSUPPORTED:
                raise ValueError(f"{word!r} ainda não é suportado")
            seq = _sequence_statement(text, seq, names)
        except ValueError as e:
            raise ValueError(f"linha {n}: {e}") from None
    return seq


def _source_lines(source: str) -> list[tuple[int, str]]:
    """(número, texto) das linhas com conteúdo, sem comentários."""
    lines = []
    for n, raw in enumerate(source.splitlines(), 1):
        text = raw.strip()
        if text and not text.startswith(COMMENTS):
            text = _strip_comment(text).strip().rstrip(";").strip()
            if text:
                lines.append((n, text))
    return lines


@lru_cache(maxsize=PARSE_CACHE)
def parse_diagram(source: str) -> Diagramable:
    """Lê um diagrama em texto e devolve um `Graph` (fluxo) ou uma `Sequence`.

        parse_diagram("fluxo direita\\n  A[Início] --> B{Decisão}")
        parse_diagram("sequencia\\n  Cliente -> API: GET /users")

    Erros de sintaxe levantam ValueError com o número da linha.
    """
    if not isinstance(source, str):
        raise TypeError(f"parse_diagram: esperava um texto, recebi {type(source).__name__}")
    lines = _source_lines(source)
    if not lines:
        raise ValueError("linha 1: diagrama vazio (comece com 'fluxo' ou 'sequencia')")
    n, head = lines[0]
    word, _, rest = head.partition(" ")
    if word.lower() in FLOW_HEADERS:
        direction = FLOW_DIRECTIONS.get(rest.strip().lower())
        if direction is None:
            raise ValueError(f"linha {n}: direção desconhecida {rest.strip()!r} (use baixo, direita, cima ou "
                             "esquerda; ou TD, LR, BT, RL)")
        return _parse_flow(direction, lines[1:])
    if word.lower() in SEQUENCE_HEADERS and not rest.strip():
        return _parse_sequence(lines[1:])
    raise ValueError(f"linha {n}: cabeçalho desconhecido {head!r} (use fluxo, sequencia, graph, flowchart ou "
                     "sequenceDiagram)")


class Diagram(Component):
    """Diagrama escrito em texto (fluxo ou sequência). Erros de sintaxe aparecem em `$error`, sem exceção.

        Diagram('''
        fluxo direita
          A[Início] --> B{Decisão}
          B -->|sim| C(Processa)
          B -.->|não| D((Fim))
        ''', selected="B", id="diagrama")

    Veja `parse_diagram` para a gramática. Bom para texto digitado ao vivo: o resultado fica em cache.
    """

    __slots__ = ("diagram_id", "selected", "source")

    def __init__(self, source: str, *, selected: str | None = None, id: Hashable | None = None, **layout) -> None:
        super().__init__(**layout)
        if not isinstance(source, str):
            raise TypeError(f"Diagram: esperava um texto, recebi {type(source).__name__}")
        self.source, self.selected, self.diagram_id = source, selected, id

    def build(self) -> Node:
        try:
            model = parse_diagram(self.source)
        except ValueError as e:
            return Text(str(e), style="$error")
        if isinstance(model, Graph):
            return GraphView(model, selected=self.selected, id=self.diagram_id)
        return SequenceView(model, id=self.diagram_id)
