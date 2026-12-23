"""Graphs and diagrams: layered layout, drawing, sequences and the text language."""

from itertools import pairwise

import pytest

from tuitela.graphics.diagram import Diagram, parse_diagram
from tuitela.graphics.graph import (
    DIRECTIONS,
    EDGE_KINDS,
    SHAPES,
    Graph,
    GraphEdge,
    GraphNode,
    Layout,
    assign_tracks,
    back_edges,
    layout_graph,
)
from tuitela.graphics.graphview import GraphView
from tuitela.graphics.sequence.layout import sequence_layout
from tuitela.graphics.sequence.model import Sequence, SequenceStep, activations
from tuitela.graphics.sequence.view import SequenceView
from tuitela.render.node import render, render_to_string
from tuitela.render.style import Style

ARROW_HEADS = "▲▶▼◀"

FLOW_DOWN = "\n".join((
    ' ┌────────┐',
    ' │ Source │',
    ' └──┬───┬─┘',
    '    │   ┆',
    '    │   └┄┐',
    '    │     ┆',
    '    │     ┆',
    '    ▼     ┆',
    '╭──────╮  ┆',
    '│ Step │  ┆',
    '╰───┬──╯  ┆',
    '    │     ┆',
    '    └┐   ┌┘',
    '     │   ┆',
    '    ok   ┆',
    '     │   ┆',
    '     └┐ ┌┘',
    '      ▼ ▼',
    '    ╔═════╗',
    '    ║ End ║',
    '    ╚═════╝',
))

FLOW_RIGHT = "\n".join((
    '┌────────┐     ╭──────╮',
    '│        ├────▶│ Step ├─┐',
    '│ Source │     ╰──────╯ └─ ok ─┐ ╔═════╗',
    '│        ├┄┐                   └▶║     ║',
    '└────────┘ ┆                     ║ End ║',
    '           └┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄▶║     ║',
    '                                 ╚═════╝',
))

FLOW_UP = "\n".join((
    '    ╔═════╗',
    '    ║ End ║',
    '    ╚═════╝',
    '      ▲ ▲',
    '     ┌┘ └┐',
    '     │   ┆',
    '    ok   ┆',
    '     │   ┆',
    '    ┌┘   └┐',
    '    │     ┆',
    '╭───┴──╮  ┆',
    '│ Step │  ┆',
    '╰──────╯  ┆',
    '    ▲     ┆',
    '    │     ┆',
    '    │     ┆',
    '    │   ┌┄┘',
    '    │   ┆',
    ' ┌──┴───┴─┐',
    ' │ Source │',
    ' └────────┘',
))

FLOW_LEFT = "\n".join((
    '                 ╭──────╮     ┌────────┐',
    '               ┌─┤ Step │◀────┤        │',
    '╔═════╗ ┌─ ok ─┘ ╰──────╯     │ Source │',
    '║     ║◀┘                   ┌┄┤        │',
    '║ End ║                     ┆ └────────┘',
    '║     ║◀┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┘',
    '╚═════╝',
))

SEQUENCE = "\n".join((
    '┌─────────┐  ┌─────┐         ┌───────┐',
    '│ Browser │  │ API │         │ Store │',
    '└────┬────┘  └──┬──┘         └───┬───┘',
    '     │   GET    │                │',
    '     ├─────────▶┃                │',
    '     │          ┃     SELECT     │',
    '     │          ┠───────────────▶┃',
    '     │          ┃     result     ┃',
    '     │          ┃◀┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┨',
    '     │          ┃                │',
    '     │          ┠─┐ checks       │',
    '     │          ┃ │              │',
    '     │          ┃◀┘              │',
    '     │   200    ┃                │',
    '     │◀┄┄┄┄┄┄┄┄┄┨                │',
    '     │          │                │',
    '     │          │            ┌───────┐',
    '     │          │            │ laggy │',
    '     │          │            └───────┘',
    '     │          │                │',
))



def flow(source: str) -> Graph:
    """A diagram the test knows is a flowchart."""
    found = parse_diagram(source)
    assert isinstance(found, Graph)
    return found


def parsed_sequence(source: str) -> Sequence:
    """A diagram the test knows is a sequence."""
    found = parse_diagram(source)
    assert isinstance(found, Sequence)
    return found

def three(direction="down"):
    return Graph(direction=direction).add(
        GraphNode("a", "Source"), GraphNode("b", "Step", shape="round"), GraphNode("c", "End", shape="circle"),
        GraphEdge("a", "b"), GraphEdge("b", "c", "ok"), GraphEdge("a", "c", kind="dotted"))


def five(direction="down"):
    return Graph(direction=direction).add(
        GraphNode("a", "Start", shape="round"), GraphNode("b", "Decision", shape="diamond"),
        GraphNode("c", "Process\nin batch"), GraphNode("d", "End", shape="circle"), GraphNode("e", "Error"),
        GraphEdge("a", "b"), GraphEdge("b", "c", "yes"), GraphEdge("b", "d", "no", kind="dotted"),
        GraphEdge("c", "d", kind="thick"), GraphEdge("c", "e"), GraphEdge("e", "a", "again"))


def messy():
    """Cycles, a self-loop, a repeated edge, disconnected components and an edge that skips layers."""
    return Graph().add(
        *(GraphNode(i) for i in "abcdefgh"),
        GraphEdge("a", "b"), GraphEdge("b", "c"), GraphEdge("c", "a"), GraphEdge("a", "d"), GraphEdge("a", "d"),
        GraphEdge("d", "d", "loop"), GraphEdge("a", "c", "long"), GraphEdge("e", "f"), GraphEdge("f", "e"),
        GraphEdge("b", "b"))


GRAPHS = [three(d) for d in DIRECTIONS] + [five(d) for d in DIRECTIONS] + [messy()]


def on_border(rect, x, y):
    inside = rect.x <= x < rect.x + rect.w and rect.y <= y < rect.y + rect.h
    edge = x in (rect.x, rect.x + rect.w - 1) or y in (rect.y, rect.y + rect.h - 1)
    return inside and edge


def overlap(a, b):
    return a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h


# ---------------------------------------------------------------- model


def test_graph_add_returns_new_graph_and_keeps_original():
    g = Graph()
    g2 = g.add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b"))
    assert g.nodes == () and g.edges == ()
    assert [n.id for n in g2.nodes] == ["a", "b"] and g2.edges[0].target == "b"
    assert g2.node("a").label == "a"


def test_graph_rejects_unknown_node_in_edge():
    with pytest.raises(ValueError, match="node 'x' does not exist"):
        Graph().add(GraphNode("a"), GraphEdge("a", "x"))


@pytest.mark.parametrize(("make", "message"), [
    (lambda: GraphNode("a", shape="hexagon"), "unknown shape"),  # ty: ignore[invalid-argument-type]
    (lambda: GraphNode(""), "non-empty text"),
    (lambda: GraphEdge("a", "b", kind="wavy"), "unknown edge kind"),  # ty: ignore[invalid-argument-type]
    (lambda: Graph(direction="diagonal"), "unknown direction"),  # ty: ignore[invalid-argument-type]
    (lambda: Graph((GraphNode("a"), GraphNode("a"))), "repeated node"),
    (lambda: layout_graph(Graph(), rank_gap=0), "rank_gap"),
])
def test_invalid_inputs_raise_clear_errors(make, message):
    with pytest.raises(ValueError, match=message):
        make()


def test_add_rejects_other_types():
    with pytest.raises(TypeError):
        Graph().add("a")  # type: ignore[arg-type]  # ty: ignore[invalid-argument-type]


# ---------------------------------------------------------------- layout


@pytest.mark.parametrize("graph", GRAPHS)
def test_node_boxes_and_labels_never_overlap(graph):
    lay = layout_graph(graph)
    rects = [r for _, r in lay.boxes] + [r.label for r in lay.routes if r.label is not None]
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            assert not overlap(a, b), (a, b)
    assert all(r.x + r.w <= lay.width and r.y + r.h <= lay.height for r in rects)


@pytest.mark.parametrize("graph", GRAPHS)
def test_routes_are_orthogonal_and_touch_both_boxes(graph):
    lay = layout_graph(graph)
    for route in lay.routes:
        assert len(route.points) >= 2
        for (x0, y0), (x1, y1) in pairwise(route.points):
            assert (x0 == x1) != (y0 == y1), route
        assert on_border(lay.box(route.edge.source), *route.points[0]), route
        assert on_border(lay.box(route.edge.target), *route.points[-1]), route


@pytest.mark.parametrize("graph", GRAPHS)
def test_routes_do_not_cross_node_boxes(graph):
    lay = layout_graph(graph)
    for route in lay.routes:
        for (x0, y0), (x1, y1) in pairwise(route.points):
            cells = {(x, y) for x in range(min(x0, x1), max(x0, x1) + 1) for y in range(min(y0, y1), max(y0, y1) + 1)}
            for node_id, box in lay.boxes:
                inner = {(x, y) for x, y in cells if box.x < x < box.x + box.w - 1 and box.y < y < box.y + box.h - 1}
                assert not inner, (route.edge, node_id)


@pytest.mark.parametrize(("direction", "axis", "sign"), [("down", "y", 1), ("up", "y", -1), ("right", "x", 1),
                                                          ("left", "x", -1)])
def test_layers_follow_edge_direction_for_acyclic_input(direction, axis, sign):
    g = three(direction).add(GraphNode("d"), GraphEdge("b", "d"))
    lay = layout_graph(g)
    for e in g.edges:
        s, t = lay.box(e.source), lay.box(e.target)
        if sign > 0:
            assert getattr(t, axis) >= getattr(s, axis) + (s.h if axis == "y" else s.w)
        else:
            assert getattr(s, axis) >= getattr(t, axis) + (t.h if axis == "y" else t.w)


def test_layout_is_deterministic():
    first = layout_graph(messy())
    layout_graph.cache_clear()
    assert layout_graph(messy()) == first
    assert layout_graph(messy()) is layout_graph(messy())  # cache


def test_empty_and_single_node():
    assert layout_graph(Graph()) == Layout(0, 0, (), ())
    lay = layout_graph(Graph().add(GraphNode("ok")))
    assert lay.box("ok").x == 0 and lay.box("ok").y == 0 and (lay.width, lay.height) == (6, 3)
    assert render_to_string(GraphView(Graph().add(GraphNode("ok"))), 10, 3) == "┌────┐\n│ ok │\n└────┘"


def test_disconnected_components_sit_side_by_side():
    lay = layout_graph(Graph().add(GraphNode("a"), GraphNode("b"), GraphNode("c"), GraphEdge("b", "c")))
    a, b = lay.box("a"), lay.box("b")
    assert a.y == b.y == 0 and a.x + a.w < b.x


def test_duplicate_edges_get_separate_routes():
    g = Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b"), GraphEdge("a", "b"))
    first, second = layout_graph(g).routes
    assert first.points != second.points


def test_cycles_and_self_loops_lay_out():
    g = Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b"), GraphEdge("b", "a"), GraphEdge("a", "a"))
    lay = layout_graph(g)
    assert len(lay.routes) == 3
    loop = lay.routes[2]
    assert loop.points[0] != loop.points[-1]
    assert back_edges(("a", "b"), {0: ("a", "b"), 1: ("b", "a")}) == frozenset({1})


def test_tracks_keep_vertical_lines_apart():
    # jog 1 leaves through the column where jog 0 arrives: it must sit on a track above
    tracks = assign_tracks((((0, 0), 2, 5), ((1, 0), 5, 9)))
    assert tracks[(1, 0)] < tracks[(0, 0)]
    assert assign_tracks((((0, 0), 1, 3), ((1, 0), 5, 8))) == {(0, 0): 0, (1, 0): 0}


def test_multiline_labels_grow_the_box():
    lay = layout_graph(Graph().add(GraphNode("a", "one\ntwo\nthree")))
    assert lay.box("a").h == 5


# ---------------------------------------------------------------- drawing


@pytest.mark.parametrize(("direction", "expected"), [
    ("down", FLOW_DOWN), ("right", FLOW_RIGHT), ("up", FLOW_UP), ("left", FLOW_LEFT),
])
def test_flow_snapshot_in_each_direction(direction, expected):
    assert render_to_string(GraphView(three(direction)), 60, 30) == expected


@pytest.mark.parametrize("graph", GRAPHS)
def test_arrows_touch_target_boxes_and_lines_leave_with_junctions(graph):
    lay = layout_graph(graph)
    buf = render(GraphView(graph), lay.width, lay.height)
    for route in lay.routes:
        (x0, y0), (x1, y1) = route.points[-2], route.points[-1]
        dx, dy = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0)
        assert buf.chars[(y1 - dy) * buf.w + (x1 - dx)] in ARROW_HEADS
        sx, sy = route.points[0]
        assert buf.chars[sy * buf.w + sx] in "┬┴├┤╤╧╟╢"


def test_edge_kinds_use_their_line_characters():
    g = Graph(direction="right").add(*(GraphNode(i) for i in "abcde"), GraphEdge("a", "b", kind="dotted"),
                                     GraphEdge("b", "c", kind="thick"), GraphEdge("c", "d", kind="line"),
                                     GraphEdge("d", "e"))
    text = render_to_string(GraphView(g), 80, 5)
    assert "┄" in text and "━" in text and "├───┤" in text and "──▶" in text


def test_shapes_have_distinct_borders():
    g = Graph().add(*(GraphNode(s, shape=s) for s in SHAPES))
    text = render_to_string(GraphView(g), 80, 3)
    assert "┌" in text and "╭" in text and "╱" in text and "╔" in text


def test_click_targets_and_selected_node():
    g = three()
    lay = layout_graph(g)
    buf = render(GraphView(g, selected="b", id="g"), lay.width, lay.height)
    b = lay.box("b")
    assert buf.target_at(b.x + 1, b.y + 1) == ("g", "b")
    assert buf.target_at(lay.box("a").x, lay.box("a").y) == ("g", "a")
    primary = Style(fg="$primary").cell[0]
    assert buf.styles[b.y * buf.w + b.x][0] == primary
    assert buf.styles[lay.box("a").y * buf.w + lay.box("a").x][0] != primary


def test_graph_view_measures_its_layout():
    lay = layout_graph(five())
    assert GraphView(five()).measure(200) == (lay.width, lay.height)
    assert GraphView(five()).measure(5)[0] == 5


# ---------------------------------------------------------------- sequence


def sequence():
    return (Sequence(("Browser", "API", "Store")).message("Browser", "API", "GET").message("API", "Store", "SELECT")
            .reply("Store", "API", "result").message("API", "API", "checks").reply("API", "Browser", "200")
            .note("Store", "laggy"))


def test_sequence_snapshot():
    assert render_to_string(SequenceView(sequence()), 60, 30) == SEQUENCE


def test_sequence_builder_is_immutable_and_adds_participants():
    s = Sequence()
    s2 = s.message("A", "B", "hi")
    assert s.steps == () and s2.participants == ("A", "B")
    assert s2.reply("B", "A", "ok").steps[-1] == SequenceStep("reply", "B", "A", "ok")
    assert s2.note("C", "new").participants == ("A", "B", "C")


def test_activation_bars_pair_calls_with_replies():
    assert activations(sequence()) == (("Store", 1, 2), ("API", 0, 4))
    assert activations(Sequence().message("A", "B")) == ()


def test_sequence_validation():
    with pytest.raises(ValueError, match="does not exist"):
        Sequence(("A",), (SequenceStep("message", "A", "B"),))
    with pytest.raises(ValueError, match="repeated"):
        Sequence(("A", "A"))
    with pytest.raises(ValueError, match="unknown step"):
        SequenceStep("shout", "A")


def test_sequence_click_targets_and_size():
    s = sequence()
    lay = sequence_layout(s)
    buf = render(SequenceView(s, id="seq"), lay.width, lay.height)
    assert buf.target_at(lay.centers[1], 1) == ("seq", "API")
    assert SequenceView(s).measure(200) == (lay.width, lay.height)


def test_long_message_spreads_participants():
    short = sequence_layout(Sequence().message("A", "B", "x"))
    long = sequence_layout(Sequence().message("A", "B", "a rather long message"))
    assert long.centers[1] - long.centers[0] > short.centers[1] - short.centers[0]


# ---------------------------------------------------------------- language

NATIVE_FLOW = """
flow right  # or: flow down
  A[Start] --> B{Decision}
  B -->|yes| C(Process)
  B -.->|no| D((End))
  C ==> D
"""

NATIVE_SEQUENCE = """
sequence
  Browser -> API: GET /users
  API -> Store: SELECT
  Store --> API: result
  API --> Browser: 200 OK
  note API: cached for 60 s
"""


def test_parse_native_flow():
    g = flow(NATIVE_FLOW)
    assert isinstance(g, Graph) and g.direction == "right"
    assert [(n.id, n.label, n.shape) for n in g.nodes] == [
        ("A", "Start", "box"), ("B", "Decision", "diamond"), ("C", "Process", "round"), ("D", "End", "circle")]
    assert [(e.source, e.target, e.label, e.kind) for e in g.edges] == [
        ("A", "B", "", "arrow"), ("B", "C", "yes", "arrow"), ("B", "D", "no", "dotted"), ("C", "D", "", "thick")]


@pytest.mark.parametrize(("header", "direction"), [
    ("fluxo", "down"), ("fluxo baixo", "down"), ("fluxo cima", "up"), ("fluxo esquerda", "left"),
    ("graph TD", "down"), ("graph TB", "down"), ("flowchart LR", "right"), ("graph BT", "up"), ("graph RL", "left"),
])
def test_flow_headers(header, direction):
    assert flow(f"{header}\n  A --> B").direction == direction


@pytest.mark.parametrize(("arrow", "kind"), [
    ("-->", "arrow"), ("--->", "arrow"), ("---", "line"), ("-.->", "dotted"), ("-.-", "dotted"), ("==>", "thick"),
    ("===", "thick"),
])
def test_each_edge_kind(arrow, kind):
    g = flow(f"graph TD\n  A {arrow} B")
    assert g.edges[0].kind == kind
    assert kind in EDGE_KINDS


def test_mermaid_flow_chains_quotes_and_line_breaks():
    g = flow('%% comment\nflowchart LR\n  A["Hello<br>world"]-->B-->|x|C;\n  B --- A\n')
    assert g.node("A").label == "Hello\nworld"
    assert [(e.source, e.target, e.label) for e in g.edges] == [("A", "B", ""), ("B", "C", "x"), ("B", "A", "")]


def test_bare_reference_keeps_earlier_shape_and_later_shape_wins():
    g = flow("flow\n  A(One) --> B\n  B --> A\n  B{Two}")
    assert g.node("A").shape == "round" and g.node("B").shape == "diamond" and g.node("B").label == "Two"


@pytest.mark.parametrize(("english", "portuguese"), [
    ("flow", "fluxo"), ("flow down", "fluxo baixo"), ("flow right", "fluxo direita"), ("flow up", "fluxo cima"),
    ("flow left", "fluxo esquerda"),
])
def test_english_flow_keywords_match_portuguese_aliases(english, portuguese):
    body = "\n  A[Start] --> B{Decision}\n  B -->|yes| C"
    assert parse_diagram(english + body) == parse_diagram(portuguese + body)


def test_english_sequence_keywords_match_portuguese_aliases():
    english = "sequence\n  participant C as Client\n  C -> API: GET\n  note over API: cached"
    portuguese = "sequencia\n  participante C as Client\n  C -> API: GET\n  nota sobre API: cached"
    accented = portuguese.replace("sequencia", "sequência")
    assert parse_diagram(english) == parse_diagram(portuguese) == parse_diagram(accented)


def test_parse_native_sequence():
    s = parsed_sequence(NATIVE_SEQUENCE)
    assert isinstance(s, Sequence) and s.participants == ("Browser", "API", "Store")
    assert [(st.kind, st.source, st.target, st.text) for st in s.steps] == [
        ("message", "Browser", "API", "GET /users"), ("message", "API", "Store", "SELECT"),
        ("reply", "Store", "API", "result"), ("reply", "API", "Browser", "200 OK"),
        ("note", "API", "", "cached for 60 s")]


def test_parse_mermaid_sequence():
    s = parsed_sequence("""sequenceDiagram
    autonumber
    participant C as Client
    participant S
    C->>+S: request # not a comment
    S-->>-C: response
    C-)S: notice
    Note over C: thinks
    Note right of S,C: end
    """)
    assert s.participants == ("Client", "S")
    assert [(st.kind, st.source, st.target, st.text) for st in s.steps] == [
        ("message", "Client", "S", "request # not a comment"), ("reply", "S", "Client", "response"),
        ("message", "Client", "S", "notice"), ("note", "Client", "", "thinks"), ("note", "S", "", "end")]


@pytest.mark.parametrize(("source", "message"), [
    ("", "line 1: empty diagram"),
    ("\n\n  pizza", "line 3: unknown header"),
    ("flow diagonal", "line 1: unknown direction"),
    ("flow\n  A --> B\n  A ~~> B", "line 3: expected an arrow"),
    ("flow\n  A[Start --> B", "line 2: unclosed shape"),
    ("flow\n\n  --> B", "line 3: expected a node"),
    ("graph TD\n  subgraph x", "line 2: 'subgraph' is not supported yet"),
    ("sequence\n  A -> B: hi\n  this is nothing", "line 3: could not understand"),
    ("sequenceDiagram\n  par forever", "line 2: 'par' is not supported yet"),
])
def test_syntax_errors_name_the_line(source, message):
    with pytest.raises(ValueError, match=message):
        parse_diagram(source)


def test_parse_result_is_cached():
    assert parse_diagram(NATIVE_FLOW) is parse_diagram(NATIVE_FLOW)


def test_diagram_widget_renders_flow_and_sequence():
    flow = render_to_string(Diagram(NATIVE_FLOW), 80, 20)
    assert "Start" in flow and "╔" in flow and "yes" in flow
    seq = render_to_string(Diagram(NATIVE_SEQUENCE), 80, 20)
    assert "GET /users" in seq and "cached for 60 s" in seq


def test_diagram_widget_shows_errors_instead_of_raising():
    buf = render(Diagram("flow\n  A --> (", id="d"), 60, 3)
    assert buf.lines()[0].startswith("line 2:")
    assert buf.styles[0][0] == Style(fg="$error").cell[0]


def test_diagram_widget_click_targets():
    g = flow(NATIVE_FLOW)
    lay = layout_graph(g)
    buf = render(Diagram(NATIVE_FLOW, selected="B", id="d"), lay.width, lay.height)
    box = lay.box("C")
    assert buf.target_at(box.x + 1, box.y + 1) == ("d", "C")


def test_flow_accepts_label_in_the_middle_of_the_arrow():
    source = "flow\n A -- yes --> B\n B -. maybe .-> C\n C == now ==> D\n D --- E --> F\n A -- prepaid --- F"
    graph = flow(source)
    assert [(e.source, e.target, e.label, e.kind) for e in graph.edges] == [
        ("A", "B", "yes", "arrow"), ("B", "C", "maybe", "dotted"), ("C", "D", "now", "thick"),
        ("D", "E", "", "line"), ("E", "F", "", "arrow"), ("A", "F", "prepaid", "line")]
