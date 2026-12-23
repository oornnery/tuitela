"""Diagrams in the terminal: graphs (flowcharts), sequence diagrams and a small text language.

    Diagram('''
    flow right
      A[Start] --> B{Decision}
      B -->|yes| C(Process)
    ''')
    GraphView(graph, selected="b", id="g")        # click targets: ("g", node_id)
    SequenceView(Sequence().message("Client", "API", "GET").reply("API", "Client", "200"))
"""

from __future__ import annotations

import re
from collections.abc import Callable, Hashable
from functools import lru_cache
from typing import Any, Union

from ..render.node import UNSET, Component, Node, Text
from ..render.options import Direction, EdgeKind, NodeShape
from .graph import Graph, GraphEdge, GraphNode
from .graphview import GraphView
from .sequence.model import BLOCK_KINDS, MARKER_KINDS, Sequence
from .sequence.view import SequenceView

# ---------------------------------------------------------------- text language

PARSE_CACHE = 128
COMMENTS = ("#", "%%")
FLOW_HEADERS = ("flow", "graph", "flowchart", "fluxo")
SEQUENCE_HEADERS = ("sequence", "sequencediagram", "sequencia", "sequência")
# Portuguese words are kept as aliases
FLOW_DIRECTIONS: dict[str, Direction] = {
    "": "down", "down": "down", "right": "right", "up": "up", "left": "left",
    "baixo": "down", "direita": "right", "cima": "up", "esquerda": "left",
    "td": "down", "tb": "down", "lr": "right", "bt": "up", "rl": "left",
}
FLOW_UNSUPPORTED = ("subgraph", "end", "style", "classdef", "class", "click", "linkstyle", "direction")
SEQUENCE_IGNORED = ("autonumber", "activate", "deactivate")  # activation is already automatic
SEQUENCE_UNSUPPORTED = ("par", "and", "rect", "critical", "break", "box")
SHAPE_OPENERS: tuple[tuple[str, str, NodeShape], ...] = (
    ("((", "))", "circle"), ("(", ")", "round"), ("[", "]", "box"), ("{", "}", "diamond"),
)

NODE_RE = re.compile(r"\s*(?P<id>\w+)(?P<shape>\(\(.*?\)\)|\(.*?\)|\[.*?\]|\{.*?\})?\s*")
EDGE_RE = re.compile(r"(?P<op>-\.+->?|={2,}>|={3,}|-{2,}>|-{3,})\s*(?:\|(?P<label>[^|]*)\|)?\s*")
# label in the middle of the arrow, as in Mermaid: `A -- text --> B`, `A -. text .-> B`, `A == text ==> B`
# shortcut: also matches inside a node's text (`A[x -- y --> z]`); switch to a tokenizer if it shows up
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
    """Strips the comment (# or %%) at the end of the line, outside brackets, |labels| and the text after ':'."""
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
            return line  # free text of a message or note
        elif line.startswith(COMMENTS, i) and (i == 0 or line[i - 1].isspace()):
            return line[:i]
    return line


def _clean_label(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        text = text[1:-1]
    return re.sub(r"<br\s*/?>", "\n", text)


def _flow_node(text: str, pos: int) -> tuple[GraphNode, bool, int]:
    """Node at `pos`: id and optional shape. Returns the node, whether a shape was given and where the text goes on."""
    m = NODE_RE.match(text, pos)
    if m is None:
        raise ValueError(f"expected a node (like A or A[text]) at {text[pos:].strip()!r}")
    end = m.end()
    if end < len(text) and text[end] in "([{":
        raise ValueError(f"unclosed shape at {text[end:]!r}")
    shape_text = m["shape"]
    if not shape_text:
        return GraphNode(m["id"]), False, end
    for opener, closer, shape in SHAPE_OPENERS:
        if shape_text.startswith(opener) and shape_text.endswith(closer):
            label = _clean_label(shape_text[len(opener):-len(closer)])
            return GraphNode(m["id"], label, shape), True, end
    raise ValueError(f"unknown shape at {shape_text!r}")


def _edge_kind(op: str) -> EdgeKind:
    if "." in op:
        return "dotted"
    if "=" in op:
        return "thick"
    return "arrow" if op.endswith(">") else "line"


def _inline_label(m: re.Match) -> str:
    """`-- text -->` becomes `-->|text|`, the form the rest of the parser understands."""
    if m["l1"] is not None:
        return f"{m['o1']}|{m['l1']}|"
    if m["l2"] is not None:
        return f"-.-{m['o2']}|{m['l2']}|"
    return f"{m['o3']}|{m['l3']}|"


def _flow_statement(text: str) -> tuple[list[tuple[GraphNode, bool]], list[GraphEdge]]:
    """A flow line: `A[x] --> B --> C`, with optional labels `-->|text|`."""
    text = INLINE_LABEL_RE.sub(_inline_label, text)
    node, explicit, pos = _flow_node(text, 0)
    found, edges = [(node, explicit)], []
    while pos < len(text):
        m = EDGE_RE.match(text, pos)
        if m is None:
            raise ValueError(f"expected an arrow (-->, ---, -.->, ==>) at {text[pos:]!r}")
        target, explicit, pos = _flow_node(text, m.end())
        edges.append(GraphEdge(found[-1][0].id, target.id, _clean_label(m["label"] or ""), _edge_kind(m["op"])))
        found.append((target, explicit))
    return found, edges


def _parse_flow(direction: Direction, lines: list[tuple[int, str]]) -> Graph:
    nodes: dict[str, GraphNode] = {}
    edges: list[GraphEdge] = []
    for n, text in lines:
        word = text.split()[0].lower()
        try:
            if word in FLOW_UNSUPPORTED:
                raise ValueError(f"{word!r} is not supported yet")
            found, new_edges = _flow_statement(text)
        except ValueError as e:
            raise ValueError(f"line {n}: {e}") from None
        for node, explicit in found:
            if explicit or node.id not in nodes:  # the last shape given wins
                nodes[node.id] = node
        edges.extend(new_edges)
    return Graph(tuple(nodes.values()), tuple(edges), direction)


def _sequence_statement(text: str, seq: Sequence, names: dict[str, str]) -> Sequence:
    """A sequence line: participant, note or message. `names` resolves the aliases (`as`)."""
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
    raise ValueError(f"could not understand {text!r} (expected 'A -> B: text', 'A --> B: text' or 'note A: text')")


def _block_statement(word: str, rest: str, seq: Sequence) -> Sequence:
    """loop/alt/opt <label>, else <label> or end."""
    if word in BLOCK_KINDS:
        return seq.block(word, rest)
    return seq.otherwise(rest) if word == "else" else seq.end()


def _statement(word: str, rest: str, text: str, seq: Sequence, names: dict[str, str]) -> Sequence:
    """The sequence after one line: a block marker (`loop`, `alt`, `end`...) or a message, a note, a name."""
    if word in SEQUENCE_UNSUPPORTED:
        raise ValueError(f"{word!r} is not supported yet")
    if word in MARKER_KINDS:
        return _block_statement(word, rest.strip(), seq)
    return _sequence_statement(text, seq, names)


def _parse_sequence(lines: list[tuple[int, str]]) -> Sequence:
    seq = Sequence()
    names: dict[str, str] = {}
    opened: list[tuple[int, str]] = []  # (line, keyword) of the open blocks
    for n, text in lines:
        word, _, rest = text.partition(" ")
        word = word.lower()
        if word in SEQUENCE_IGNORED:
            continue
        try:
            seq = _statement(word, rest, text, seq, names)
        except ValueError as e:
            raise ValueError(f"line {n}: {e}") from None
        if word in MARKER_KINDS:  # a block opens, or `end` closes the last one
            opened = [*opened, (n, word)] if word in BLOCK_KINDS else opened[:-1] if word == "end" else opened
    if opened:
        n, word = opened[-1]
        raise ValueError(f"line {n}: {word!r} has no 'end'")
    return seq


def _source_lines(source: str) -> list[tuple[int, str]]:
    """(number, text) of the non-empty lines, without comments."""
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
    """Reads a text diagram and returns a `Graph` (flow) or a `Sequence`.

        parse_diagram("flow right\\n  A[Start] --> B{Decision}")
        parse_diagram("sequence\\n  Client -> API: GET /users")

    Headers: `flow [down|right|up|left]` (or Mermaid `graph`/`flowchart` with TD, LR, BT, RL) and `sequence`
    (or `sequenceDiagram`). The Portuguese keywords (`fluxo`, `baixo`, `direita`, `cima`, `esquerda`,
    `sequencia`, `participante`, `ator`, `nota`, `sobre`) still work as aliases.
    Syntax errors raise ValueError with the line number.
    """
    if not isinstance(source, str):
        raise TypeError(f"parse_diagram: expected a text, got {type(source).__name__}")
    lines = _source_lines(source)
    if not lines:
        raise ValueError("line 1: empty diagram (start with 'flow' or 'sequence')")
    n, head = lines[0]
    word, _, rest = head.partition(" ")
    if word.lower() in FLOW_HEADERS:
        direction = FLOW_DIRECTIONS.get(rest.strip().lower())
        if direction is None:
            raise ValueError(f"line {n}: unknown direction {rest.strip()!r} (use down, right, up or left; "
                             "or TD, LR, BT, RL)")
        return _parse_flow(direction, lines[1:])
    if word.lower() in SEQUENCE_HEADERS and not rest.strip():
        return _parse_sequence(lines[1:])
    raise ValueError(f"line {n}: unknown header {head!r} (use flow, sequence, graph, flowchart or "
                     "sequenceDiagram)")


class Diagram(Component):
    """Diagram written as text (flow or sequence). Syntax errors show up in `$error`, without an exception.

        Diagram('''
        flow right
          A[Start] --> B{Decision}
          B -->|yes| C(Process)
          B -.->|no| D((End))
        ''', selected=m.node, on_pick=show)          # show(m, node_id)

    `on_pick` makes the nodes (or the participants) pickable with a click or ←/→ and enter; with `id`, each
    one is a click target `(id, node_id)`. See `parse_diagram` for the grammar. Good for text typed live: the
    result is cached.
    """

    __slots__ = ("diagram_id", "key", "on_pick", "selected", "source", "value")

    def __init__(self, source: str, *, selected: str | None = None, on_pick: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, id: Hashable | None = None, **layout) -> None:
        super().__init__(**layout)
        if not isinstance(source, str):
            raise TypeError(f"Diagram: expected a text, got {type(source).__name__}")
        self.source, self.selected, self.diagram_id = source, selected, id
        self.on_pick, self.value, self.key = on_pick, value, key

    def build(self) -> Node:
        try:
            model = parse_diagram(self.source)
        except ValueError as e:
            return Text(str(e), style="$error")
        if isinstance(model, Graph):
            return GraphView(model, selected=self.selected, on_pick=self.on_pick, value=self.value, key=self.key,
                             id=self.diagram_id)
        return SequenceView(model, selected=self.selected, on_pick=self.on_pick, value=self.value, key=self.key,
                            id=self.diagram_id)
