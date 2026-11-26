"""NodeEditor without an id: mouse and keys work and each change calls its callback."""

from tuitela import App, Col, Model, Text
from tuitela.core.keys import Click, MouseMove, Release
from tuitela.graphics.nodes import HERE, Edit, NodeBox, NodeEditor, NodeEditorState, Wire
from tuitela.testing import Tester

EDITOR_ROWS = 10  # the height of the editor in `view`


def boxes():
    return (
        NodeBox("a", "Source", at=(0, 0), outputs=("out",)),
        NodeBox("b", "Sink", at=(20, 0), inputs=("x",), outputs=("y",)),
    )


class Pipeline(Model):
    graph: NodeEditorState = NodeEditorState(boxes=boxes())
    log: tuple = ()


def logged(m: Pipeline, change: Edit) -> Pipeline:
    return m.set(log=(*m.log, change.kind))


def connected(m: Pipeline, wire: Wire) -> Pipeline:
    return m.set(log=(*m.log, f"wire {wire}"))


def moved(m: Pipeline, box: str) -> Pipeline:
    return m.set(log=(*m.log, f"moved {box}"))


def removed(m: Pipeline, box: str) -> Pipeline:
    return m.set(log=(*m.log, f"removed {box}"))


def refused(m: Pipeline, change: Edit) -> Pipeline:
    return m.set(log=(*m.log, f"refused: {change.reason}"))


def view(m: Pipeline):
    return Col(NodeEditor(m.graph, on_change=logged, on_connect=connected, on_move=moved, on_remove=removed,
                          on_refuse=refused, height=EDITOR_ROWS), Text("footer"))


def pipeline_app() -> Tester:
    return Tester(App(Pipeline(), view), (60, 12))


def spot(t: Tester, *part):
    rect = next(r for target, r in t.app._last.regions
                if isinstance(target, tuple) and target[0] is HERE and target[1:] == part)
    return rect.x, rect.y


def test_keys_select_move_and_connect_with_no_code_in_the_app():
    t = pipeline_app()
    assert t.focus == ("graph",)
    t.press("tab")  # tab walks the boxes
    assert t.model.graph.selected == "a"
    t.press("right")
    assert t.model.graph.box("a").at == (1, 0) and t.model.log[-2:] == ("moved", "moved a")
    t.press("c", "enter")
    assert t.model.graph.wires == (Wire("a", "out", "b", "x"),)
    assert t.model.log[-2:] == ("connected", "wire a.out → b.x")
    t.press("tab")
    assert t.model.graph.selected == "b" and t.model.graph.keeps == ()  # the last box: tab would move on
    t.press("esc")
    assert t.model.graph.selected is None and t.model.graph.keeps == ("tab",)


def test_the_mouse_drags_boxes_and_wires_and_delete_removes():
    t = pipeline_app()
    x, y = spot(t, "title", "b")
    t.send(Click(x + 1, y)).send(MouseMove(x + 4, y + 2, "left")).send(Release(x + 4, y + 2))
    assert t.model.graph.box("b").at == (23, 2) and "moved b" in t.model.log
    out, into = spot(t, "out", "a", "out"), spot(t, "in", "b", "x")
    t.send(Click(*out)).send(MouseMove(*into, "left")).send(Release(*into))
    assert t.model.graph.wires == (Wire("a", "out", "b", "x"),) and t.model.log[-1] == "wire a.out → b.x"
    t.send(Click(*spot(t, "body", "b"))).press("delete")
    assert t.model.log[-1] == "removed b" and [b.id for b in t.model.graph.boxes] == ["a"]


def test_a_refused_wire_reports_why():
    loop = NodeEditorState(boxes=boxes(), wires=(Wire("a", "out", "b", "x"),)).add(
        NodeBox("c", at=(40, 0), inputs=("i",), outputs=("o",)))
    t = Tester(App(Pipeline(graph=loop), view), (60, 12))
    out, into = spot(t, "out", "b", "y"), spot(t, "in", "c", "i")
    t.send(Click(*out)).send(MouseMove(*into, "left")).send(Release(*into))
    assert t.model.log[-1] == "wire b.y → c.i"
    back, start = spot(t, "out", "c", "o"), spot(t, "in", "b", "x")
    t.send(Click(*back)).send(MouseMove(*start, "left")).send(Release(*start))
    assert t.model.log[-2] == "refused" and t.model.log[-1].startswith("refused: ")
    assert len(t.model.graph.wires) == 2  # the wires stay as they were


def test_an_editor_is_wired_even_without_callbacks():
    assert NodeEditor(NodeEditorState()).wired() and NodeEditor(NodeEditorState(), on_move=moved).wired()
    assert NodeEditorState(boxes=boxes(), selected="a").keeps == ("tab",) and NodeEditorState().keeps == ()
    assert NodeEditorState().hints()


def test_a_box_moves_when_dragged_by_its_body_too():
    t = pipeline_app()
    x, y = spot(t, "body", "b")
    t.send(Click(x + 3, y + 1)).send(MouseMove(x + 6, y + 3, "left")).send(Release(x + 6, y + 3))  # between ports
    assert t.model.graph.box("b").at == (23, 2) and t.model.log[-1] == "moved b"


def test_a_box_dragged_past_the_edge_of_the_editor_stays_in_view():
    t = pipeline_app()
    x, y = spot(t, "title", "b")
    t.send(Click(x + 1, y)).send(MouseMove(x + 1, EDITOR_ROWS + 5, "left"))
    assert t.model.graph.box("b").at == (20, EDITOR_ROWS - 1)  # its title on the editor's last row: grabbable
    t.send(MouseMove(x + 1, y + 1, "left")).send(Release(x + 1, y + 1))
    assert t.model.graph.box("b").at == (20, 1)  # back under the pointer


def frames_counted(app: App) -> list:
    """The sizes of the frames `app` builds from now on (one entry per frame)."""
    built = []
    frame = app.frame

    def counted(size):
        built.append(size)
        return frame(size)

    app.frame = counted
    return built


def test_a_burst_of_drag_moves_read_together_builds_one_frame():
    t = pipeline_app()
    x, y = spot(t, "title", "b")
    t.send(Click(x + 1, y))
    built = frames_counted(t.app)
    t.batch(*(MouseMove(x + 1 + i, y + i % 3, "left") for i in range(1, 31)))
    assert t.model.graph.box("b").at == (50, 0)
    assert len(built) <= 2  # not one frame built again before each move of the burst


def test_a_drag_read_from_the_terminal_follows_the_pointer():
    pipeline = pipeline_app()
    x, y = spot(pipeline, "title", "b")
    app = App(Pipeline(), view)

    async def script(pilot):
        await pilot.pause()
        built = frames_counted(pilot.app)
        moves = b"".join(b"\x1b[<32;%d;%dM" % (x + 2 + i, y + 1 + i % 3) for i in range(1, 31))
        pilot.app._term.feed(b"\x1b[<0;%d;%dM" % (x + 2, y + 1) + moves + b"\x1b[<0;%d;%dm" % (x + 32, y + 1))
        await pilot.pause()
        assert len(built) <= 3  # the press, the last move and the release: not a frame per move

    final = app.run(autopilot=script, headless=True, size=(60, 12))
    assert final.graph.box("b").at == (50, 0) and final.graph.grab is None and final.log[-1] == "moved b"

