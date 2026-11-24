"""Node editor: keys scroll the canvas to the box they select or move; wires from different outputs keep apart."""

from itertools import pairwise

from tuitela.core.app import App
from tuitela.core.keys import Key
from tuitela.core.state import Model
from tuitela.core.update import Update
from tuitela.graphics.nodes import FOLLOW_MARGIN, NodeBox, NodeEditor, NodeEditorState, Wire, box_rect, wire_routes
from tuitela.testing import Tester

ID = "ed"
SIZE = (40, 12)


class M(Model):
    editor: NodeEditorState = NodeEditorState()


def make(*boxes: NodeBox) -> Tester:
    update = Update()
    update.bind("editor")
    return Tester(App(M(NodeEditorState(boxes=boxes, id=ID)), update, lambda m: NodeEditor(m.editor)), SIZE)


def visible(t: Tester, box_id: str) -> bool:
    s = t.model.editor
    r = box_rect(s.box(box_id))
    sx, sy = s.scroll
    return sx <= r.x - FOLLOW_MARGIN and r.x + r.w + FOLLOW_MARGIN <= sx + SIZE[0] and \
        sy <= r.y - FOLLOW_MARGIN and r.y + r.h + FOLLOW_MARGIN <= sy + SIZE[1]


def test_tab_scrolls_to_a_box_outside_the_canvas_and_back():
    t = make(NodeBox("near", at=(1, 1)), NodeBox("far", "Far away", at=(90, 30)))
    t.press("tab")
    assert t.model.editor.scroll == (0, 0)
    t.press("tab")
    assert t.model.editor.selected == "far" and visible(t, "far")
    assert "Far away" in t.screen()
    t.press("shift+tab")
    assert t.model.editor.scroll == (0, 0) and "near" in t.screen()


def test_arrows_moving_a_box_past_the_edge_scroll_with_it():
    t = make(NodeBox("box", at=(28, 1)))
    t.press("tab")
    assert t.model.editor.scroll == (0, 0)
    t.press(*["right"] * 6)
    assert t.model.editor.box("box").at == (34, 1) and visible(t, "box")
    assert t.model.editor.scroll[0] > 0


def test_panning_with_nothing_selected_is_not_pulled_back():
    t = make(NodeBox("box", at=(1, 1)))
    t.press("right", "right")
    assert t.model.editor.scroll == (8, 0)


def test_follow_before_the_first_frame_does_nothing():
    s = NodeEditorState(boxes=(NodeBox("far", at=(200, 100)),), id=ID)
    assert s.handle(Key("tab")).scroll == (0, 0)
    assert s == NodeEditorState(boxes=(NodeBox("far", at=(200, 100)),), id=ID)  # the drawn size is not state


def overlapping():
    boxes = (
        NodeBox("a", at=(0, 0), outputs=("out",)),
        NodeBox("b", at=(0, 3), outputs=("out",)),
        NodeBox("d", at=(30, 8), inputs=("in",)),
        NodeBox("e", at=(30, 12), inputs=("in",)),
    )
    return boxes, (Wire("a", "out", "d", "in"), Wire("b", "out", "e", "in"))


def cells(points) -> set:
    out = set()
    for (x0, y0), (x1, y1) in pairwise(points):
        out |= {(x, y) for x in range(min(x0, x1), max(x0, x1) + 1) for y in range(min(y0, y1), max(y0, y1) + 1)}
    return out


def test_wires_from_different_outputs_do_not_share_a_line():
    boxes, wires = overlapping()
    first, second = wire_routes(boxes, wires)
    assert len(first) == len(second) == 4  # both are Z shapes
    assert first[1][0] != second[1][0]  # the vertical stretches moved apart
    crossings = {(first[1][0], second[0][1]), (second[1][0], first[-1][1])}
    assert cells(first) & cells(second) == crossings  # they only cross, never run along each other


def test_wires_from_one_output_still_share_their_stem():
    boxes = (NodeBox("a", at=(0, 0), outputs=("out",)), NodeBox("d", at=(30, 6), inputs=("in",)),
             NodeBox("e", at=(30, 12), inputs=("in",)))
    first, second = wire_routes(boxes, (Wire("a", "out", "d", "in"), Wire("a", "out", "e", "in")))
    assert first[1] == second[1]  # a fan-out keeps one trunk with a junction
