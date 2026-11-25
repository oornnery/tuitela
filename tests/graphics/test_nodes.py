"""Node editor: the NodeEditorState model, mouse and keyboard editing through Tester, drawing and graph helpers."""

import importlib.util
import itertools
import time
from pathlib import Path

import pytest

from tuitela.core.app import App
from tuitela.core.keys import Click, Key, MouseMove, Release
from tuitela.core.pilot import find_target
from tuitela.core.state import Model
from tuitela.core.update import Update
from tuitela.demo.pages.visual.nodes import PAGE
from tuitela.graphics.graph import layout_graph
from tuitela.graphics.nodes import (
    HERE,
    Edit,
    NodeBox,
    NodeEditor,
    NodeEditorState,
    Wire,
    box_rect,
    port_cell,
    to_graph,
    wire_routes,
)
from tuitela.render.buffer import Buffer
from tuitela.render.geometry import Rect
from tuitela.render.node import render, render_to_string
from tuitela.testing import Tester

ID = HERE  # the click tag of a NodeEditor


def change(state: NodeEditorState) -> Edit:
    """The last change of a node editor state (a test only reads it after one)."""
    assert state.change is not None
    return state.change

def boxes():
    return (
        NodeBox("a", "Source", at=(0, 0), outputs=("out",)),
        NodeBox("b", "Double", at=(20, 0), inputs=("x",), outputs=("y",)),
        NodeBox("c", "Sink", at=(40, 0), inputs=("in", "extra")),
    )


class M(Model):
    editor: NodeEditorState = NodeEditorState(boxes=boxes())


def make(editor: NodeEditorState | None = None, size=(80, 20)) -> Tester:
    update = Update()
    model = M(editor=editor) if editor is not None else M()
    return Tester(App(model, update, lambda m: NodeEditor(m.editor)), size)


def at(t: Tester, *target):
    rect = find_target(t.app._last, (ID, *target))
    return rect.x, rect.y


def drag_to(t: Tester, start, end) -> Tester:
    t.send(Click(*start)).send(MouseMove(*end, "left"))
    return t.send(Release(*end))


def ed(t: Tester) -> NodeEditorState:
    return t.model.editor


# ---------------------------------------------------------------- model


def test_nodebox_validates_and_defaults_title():
    box = NodeBox("n", inputs=["a"], body="one\ntwo")
    assert box.title == "n" and box.inputs == ("a",) and box.body == ("one", "two")
    with pytest.raises(ValueError):
        NodeBox("")
    with pytest.raises(ValueError):
        NodeBox("n", inputs=("a", "a"))
    with pytest.raises(ValueError):
        NodeBox("n", at=(-1, 0))


def test_state_rejects_wires_to_missing_ports_and_repeated_ids():
    with pytest.raises(ValueError):
        NodeEditorState(boxes=boxes(), wires=(Wire("a", "nope", "b", "x"),))
    with pytest.raises(ValueError):
        NodeEditorState(boxes=boxes() + (NodeBox("a"),))
    with pytest.raises(ValueError):
        NodeEditorState(boxes=boxes()).connect(Wire("a", "out", "zz", "x"))


def test_input_takes_one_wire_and_output_feeds_many():
    s = NodeEditorState(boxes=boxes()).connect(Wire("a", "out", "c", "in")).connect(Wire("b", "y", "c", "in"))
    assert s.wires == (Wire("b", "y", "c", "in"),)
    s = s.connect(Wire("a", "out", "b", "x")).connect(Wire("a", "out", "c", "extra"))
    assert len([w for w in s.wires if w.source == "a"]) == 2
    assert change(s).kind == "connected"


def test_cycle_is_refused_by_default_and_allowed_with_option():
    s = NodeEditorState(boxes=boxes()).connect(Wire("a", "out", "b", "x"))
    loop = NodeBox("d", inputs=("i",), outputs=("o",))
    s = s.add(loop).connect(Wire("b", "y", "d", "i")).connect(Wire("d", "o", "b", "x"))
    assert change(s).kind == "refused" and "cycle" in change(s).reason
    assert Wire("d", "o", "b", "x") not in s.wires
    allowed = s.set(cycles=True).connect(Wire("d", "o", "b", "x"))
    assert change(allowed).kind == "connected"
    with pytest.raises(ValueError, match="cycle"):
        allowed.order()


def test_self_wire_is_refused():
    s = NodeEditorState(boxes=boxes()).connect(Wire("b", "y", "b", "x"))
    assert change(s).kind == "refused" and not s.wires


def test_order_follows_the_wires():
    s = NodeEditorState(boxes=boxes()[::-1]).connect(Wire("a", "out", "b", "x")).connect(Wire("b", "y", "c", "in"))
    assert s.order() == ("a", "b", "c")


def test_to_graph_and_arranged_place_boxes_without_overlap():
    s = NodeEditorState(boxes=tuple(b.set(at=(0, 0)) for b in boxes()))
    s = s.connect(Wire("a", "out", "b", "x")).connect(Wire("b", "y", "c", "in")).connect(Wire("a", "out", "c", "extra"))
    graph = to_graph(s)
    assert [n.id for n in graph.nodes] == ["a", "b", "c"] and len(graph.edges) == 3
    lay = layout_graph(graph)
    assert lay.box("a").w == box_rect(s.box("a")).w
    arranged = s.arranged()
    xs = [arranged.box(i).at[0] for i in "abc"]
    assert xs == sorted(xs) and len(set(xs)) == 3  # layers left to right
    rects = [box_rect(b) for b in arranged.boxes]
    for i, r in enumerate(rects):
        for q in rects[i + 1:]:
            assert r.x + r.w <= q.x or q.x + q.w <= r.x or r.y + r.h <= q.y or q.y + q.h <= r.y


def test_remove_box_drops_its_wires():
    s = NodeEditorState(boxes=boxes(), selected="b").connect(Wire("a", "out", "b", "x"))
    s = s.connect(Wire("b", "y", "c", "in"))
    s = s.remove("b")
    assert [b.id for b in s.boxes] == ["a", "c"] and s.wires == () and s.selected is None
    assert change(s).kind == "removed"


def test_routes_are_orthogonal_and_avoid_a_box_in_the_way():
    blocker = NodeBox("k", at=(22, 2), body=("xx",))
    src = NodeBox("s", at=(0, 0), outputs=("o",))
    dst = NodeBox("t", at=(44, 8), inputs=("i",))
    (points,) = wire_routes((src, blocker, dst), (Wire("s", "o", "t", "i"),))
    assert points[0] == port_cell(src, "out", "o") and points[-1] == port_cell(dst, "in", "i")
    assert all(a[0] == b[0] or a[1] == b[1] for a, b in itertools.pairwise(points))
    vertical_x = next(a[0] for a, b in itertools.pairwise(points) if a[0] == b[0])
    r = box_rect(blocker)
    assert not r.x <= vertical_x < r.x + r.w


def test_backward_wire_detours_around_the_boxes():
    left = NodeBox("l", at=(0, 6), inputs=("i",))
    right = NodeBox("r", at=(30, 0), outputs=("o",))
    (points,) = wire_routes((left, right), (Wire("r", "o", "l", "i"),))
    assert points[0] == port_cell(right, "out", "o") and points[-1] == port_cell(left, "in", "i")
    assert len(points) == 6  # out, down along the gap, back left, into the input


# ---------------------------------------------------------------- mouse


def test_drag_title_moves_the_box_and_wires_follow():
    t = make(NodeEditorState(boxes=boxes()).connect(Wire("a", "out", "b", "x")))
    x, y = at(t, "title", "b")
    t.send(Click(x + 3, y)).send(MouseMove(x + 8, y + 4, "left"))
    assert change(ed(t)).kind == "moved"  # live, while dragging
    t.send(Release(x + 8, y + 4))
    assert ed(t).box("b").at == (25, 4) and ed(t).selected == "b" and ed(t).change is None
    assert "┤" in t.screen().splitlines()[5]  # the wire reaches the moved input


def test_plain_click_on_title_does_not_move_the_box():
    t = make()
    x, y = at(t, "title", "b")
    t.send(Click(x + 2, y)).send(MouseMove(x + 2, y, "left")).send(Release(x + 2, y))
    assert ed(t).box("b").at == (20, 0) and ed(t).selected == "b" and ed(t).grab is None


def test_drag_from_output_to_input_creates_a_wire_with_rubber_band():
    t = make()
    out, inp = at(t, "out", "a", "out"), at(t, "in", "b", "x")
    t.send(Click(*out)).send(MouseMove(inp[0], inp[1], "left"))
    assert ed(t).hot_input() == ("b", "x")
    assert "●" in t.screen()  # candidate input highlighted
    t.send(MouseMove(10, 8, "left"))
    assert "┄" in t.screen() or "┆" in t.screen()  # dotted line following the pointer
    t.send(MouseMove(inp[0], inp[1], "left")).send(Release(*inp))
    assert ed(t).wires == (Wire("a", "out", "b", "x"),) and change(ed(t)).kind == "connected"
    assert ed(t).grab is None


def test_releasing_a_wire_elsewhere_cancels_it():
    t = make()
    drag_to(t, at(t, "out", "a", "out"), (10, 15))
    assert ed(t).wires == () and ed(t).grab is None and ed(t).change is None


def test_new_wire_replaces_the_inputs_wire():
    t = make(NodeEditorState(boxes=boxes()).connect(Wire("a", "out", "c", "in")))
    drag_to(t, at(t, "out", "b", "y"), at(t, "in", "c", "in"))
    assert ed(t).wires == (Wire("b", "y", "c", "in"),)


def test_click_selects_wire_and_box_and_canvas_clears():
    t = make(NodeEditorState(boxes=boxes()).connect(Wire("a", "out", "b", "x")))
    wire = Wire("a", "out", "b", "x")
    r = find_target(t.app._last, (ID, "wire", wire))
    t.send(Click(r.x + r.w // 2, r.y)).send(Release(0, 0))
    assert ed(t).selected == wire
    t.press("delete")
    assert ed(t).wires == () and change(ed(t)).kind == "disconnected"
    t.click((ID, "body", "c")).send(Release(0, 0))
    assert ed(t).selected == "c"
    t.send(Click(5, 15)).send(Release(5, 15))
    assert ed(t).selected is None


def test_drag_canvas_pans_and_wheel_scrolls():
    t = make()
    drag_to(t, (60, 15), (50, 12))
    assert ed(t).scroll == (10, 3)
    assert "Source" not in t.screen()  # scrolled out of view
    t.send(MouseMove(0, 0)).scroll(-1, ID)
    assert ed(t).scroll == (10, 0)


# ---------------------------------------------------------------- keyboard


def test_tab_cycles_selection_and_arrows_move_the_box():
    t = make()
    t.press("tab", "tab")
    assert ed(t).selected == "b"
    t.press("shift+tab")
    assert ed(t).selected == "a"
    t.press("right", "right", "down")
    assert ed(t).box("a").at == (2, 1)
    t.press("esc", "right")
    assert ed(t).selected is None and ed(t).scroll == (4, 0)  # nothing selected: arrows pan


def test_delete_removes_selected_box():
    t = make(NodeEditorState(boxes=boxes()).connect(Wire("a", "out", "b", "x")))
    t.press("tab", "tab", "backspace")
    assert [b.id for b in ed(t).boxes] == ["a", "c"] and ed(t).wires == ()


def test_keyboard_connect_mode():
    t = make()
    t.press("tab", "c")
    assert ed(t).connecting is not None and ed(t).hot_input() == ("b", "x")
    t.press("tab")  # next target box
    assert ed(t).hot_input() == ("c", "in")
    t.press("down")  # next input of the target
    assert ed(t).hot_input() == ("c", "extra")
    t.press("enter")
    assert ed(t).wires == (Wire("a", "out", "c", "extra"),) and ed(t).connecting is None
    t.press("c", "esc")
    assert ed(t).connecting is None and len(ed(t).wires) == 1


def test_state_tolerates_any_message():
    s = NodeEditorState(boxes=boxes())
    for msg in (Key("x"), Click(0, 0), MouseMove(1, 1), Release(0, 0), "text", None):
        assert s.handles(msg) is False
    assert s.handle("anything").boxes == s.boxes


# ---------------------------------------------------------------- drawing


def test_drawing_is_clipped_to_the_rect():
    s = NodeEditorState(boxes=boxes()).connect(Wire("a", "out", "c", "in"))
    buf = Buffer(40, 8)
    NodeEditor(s).render(buf, Rect(2, 1, 30, 4))
    lines = [line.ljust(40) for line in buf.lines()]
    assert lines[0].strip() == "" and lines[-1].strip() == "" and lines[6].strip() == ""
    assert all(line[:2].strip() == "" and line[32:].strip() == "" for line in lines)
    for _, r in buf.regions:
        assert r.x >= 2 and r.x + r.w <= 32 and r.y >= 1 and r.y + r.h <= 5


def test_selected_box_and_ports_are_drawn():
    text = render_to_string(NodeEditor(NodeEditorState(boxes=boxes(), selected="b")), 60, 6)
    assert "┌ Double" in text and "○ x" in text and "y ○" in text


def test_demo_page_renders():
    text = render_to_string(PAGE.view(PAGE.state), 96, 24)
    assert "Read CSV" in text and "Bar chart" in text and "last change" in text


def test_large_editor_stays_responsive():
    big = tuple(NodeBox(f"n{i}", at=(i % 10 * 20, i // 10 * 6), inputs=("a", "b"), outputs=("o",))
                for i in range(100))
    wires = tuple(Wire(f"n{i}", "o", f"n{j}", port) for i in range(100)
                  for j, port in ((i + 1, "a"), (i + 11, "b")) if j < 100)
    s = NodeEditorState(boxes=big, wires=wires)
    assert len(s.wires) >= 180
    started = time.perf_counter()
    for k in range(10):
        moved = s.place("n0", (k, 0))
        render(NodeEditor(moved), 160, 50)
    assert (time.perf_counter() - started) / 10 < 0.25


def test_straight_wire_goes_around_a_box_in_its_row():
    a, b, c = boxes()
    (points,) = wire_routes((a, b, c), (Wire("a", "out", "c", "in"),))
    r = box_rect(b)
    for p, q in itertools.pairwise(points):
        if p[1] == q[1]:  # horizontal stretches stay out of the middle box
            assert not (r.y <= p[1] < r.y + r.h and min(p[0], q[0]) < r.x + r.w and max(p[0], q[0]) >= r.x)


def test_pipeline_example_recomputes_on_wire_and_value_changes():
    path = Path(__file__).parents[2] / "examples" / "pipeline.py"
    spec = importlib.util.spec_from_file_location("example_pipeline", path)
    assert spec is not None and spec.loader is not None
    p = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(p)
    t = Tester(App(p.starter(), p.update, p.view), (100, 26))
    assert "= -7" in t.screen()
    t.press("tab", "+")  # first number 3 -> 4
    assert p.evaluate(t.model)["result4"] == -8 and "= -8" in t.screen()
    t.press("tab", "tab", "delete")  # remove Add: the result has no value
    assert p.evaluate(t.model)["result4"] is None and "= ?" in t.screen()
