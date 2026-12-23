"""Diagram, GraphView and SequenceView: `on_pick` by click or by keys, with no id and no update."""

from tuitela import App, Col, Model
from tuitela.core.keys import Click
from tuitela.graphics.diagram import Diagram
from tuitela.graphics.graph import Graph, GraphNode
from tuitela.graphics.graphview import GraphView, NodePick
from tuitela.graphics.sequence.model import Sequence
from tuitela.graphics.sequence.view import SequenceView
from tuitela.testing import Tester

FLOW = """
flow right
  A[Start] --> B[Next]
  B --> C[End]
"""
CHAT = """
sequence
  Client -> API: GET
  API --> Client: 200
"""


class Picked(Model):
    node: str | None = None
    source: str = FLOW


def show(m: Picked, node: str) -> Picked:
    return m.set(node=node)


def view(m: Picked):
    return Col(Diagram(m.source, selected=m.node, on_pick=show))


def spot(t: Tester, node: str):
    rect = next(r for target, r in t.app._last.regions if isinstance(target, tuple) and target[1:] == (node,))
    return rect.x + 1, rect.y + 1


def test_a_click_on_a_node_calls_on_pick():
    t = Tester(App(Picked(), view), (60, 12))
    t.send(Click(*spot(t, "B")))
    assert t.model.node == "B"


def test_keys_move_the_mark_and_enter_selects():
    t = Tester(App(Picked(), view), (60, 12))
    assert t.focus is not None  # the diagram is focusable once it has on_pick
    t.press("right", "right", "enter")
    assert t.model.node == "C"
    t.press("left", " ")
    assert t.model.node == "B"


def test_sequence_participants_are_picked_the_same_way():
    t = Tester(App(Picked(source=CHAT), view), (60, 12))
    t.send(Click(*spot(t, "API")))
    assert t.model.node == "API"
    t.press("left", "enter")
    assert t.model.node == "Client"


def test_without_on_pick_the_drawing_takes_no_part_in_focus():
    graph = Graph().add(GraphNode("a"))
    assert not GraphView(graph).wired() and GraphView(graph, on_pick=show).wired()
    assert not SequenceView(Sequence().message("A", "B", "hi")).wired()
    assert GraphView(graph, id="g").state == NodePick(("a",))


def test_the_mark_follows_its_node_when_the_graph_changes():
    pick = NodePick(("a", "b", "c"), 2)
    assert pick.on(("c", "a")).current == "c" and pick.on(("x",)).current == "x"
    assert NodePick().handle(None) == NodePick() and not NodePick().handles(None)
