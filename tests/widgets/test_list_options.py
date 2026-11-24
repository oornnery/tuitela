"""Tree with children loaded on demand and Table rows dragged to reorder."""

from __future__ import annotations

from tuitela import App, Click, Key, Model, MouseMove, Release, Update, clamp
from tuitela.core.drag import DROP_MARKER, Drag, reorder
from tuitela.render.node import render, render_to_string
from tuitela.testing import Tester
from tuitela.widgets.lists import Table, Tree, TreeNode, flatten_tree

# ---------------------------------------------------------------- Tree with load


def folder(name: str, calls: list) -> TreeNode:
    def load(node: TreeNode) -> list[TreeNode]:
        calls.append(node.key)
        return [folder(f"{name}/sub", calls), TreeNode(f"{name}.txt", key=f"{name}.txt")]

    return TreeNode(f"{name}/", key=name, load=load)


def test_tree_node_with_load_is_expandable_and_not_loaded_while_closed():
    calls: list = []
    out = render_to_string(Tree([folder("src", calls), TreeNode("README")]), 20, 3)
    assert out.split("\n")[0].strip() == "▸ src/"
    assert out.split("\n")[1].strip() == "README"
    assert calls == []


def test_tree_loads_children_of_expanded_nodes_once_per_render():
    calls: list = []
    tree = Tree([folder("src", calls)], expanded={"src"})
    out = render_to_string(tree, 30, 4).split("\n")
    assert out[0].strip() == "▾ src/"
    assert "▸ src/sub/" in out[1] and "src.txt" in out[2]
    assert calls == ["src"]  # measure and render share the loaded rows


def test_flatten_tree_walks_loaded_children_and_keeps_given_ones():
    calls: list = []
    rows = flatten_tree([folder("a", calls), TreeNode("b", (TreeNode("c"),))], {"a", "a/sub", "b"})
    assert [r.node.key or r.node.label for r in rows] == ["a", "a/sub", "a/sub/sub", "a/sub.txt", "a.txt", "b", "c"]
    assert calls == ["a", "a/sub"]


def test_tree_load_returning_nothing_shows_an_empty_open_folder():
    tree = Tree([TreeNode("empty/", key="e", load=lambda n: ())], expanded={"e"})
    assert render_to_string(tree, 20, 2).strip() == "▾ empty/"


class Explorer(Model):
    sel: int = 0
    open: frozenset = frozenset()


def explorer_app(calls: list) -> App:
    roots = [folder("src", calls), TreeNode("README")]
    update = Update()

    @update.key("down", "up")
    def move(m: Explorer, key: Key) -> Explorer:
        n = len(flatten_tree(roots, m.open))
        return m.set(sel=clamp(m.sel + (1 if key.name == "down" else -1), 0, n - 1))

    @update.key("enter")
    def toggle(m: Explorer) -> Explorer:
        node = flatten_tree(roots, m.open)[m.sel].node
        return m.set(open=m.open ^ {node.id}) if node.expandable else m

    return App(Explorer(), update, lambda m: Tree(roots, m.sel, m.open, id="tree"))


def test_tree_with_load_opens_with_enter_in_an_app():
    calls: list = []
    t = Tester(explorer_app(calls), (30, 6))
    assert calls == []
    t.press("enter")
    assert "src.txt" in t.screen()
    t.press("down", "enter")
    assert "src/sub.txt" in t.screen()
    t.press("up", "enter")
    assert "src.txt" not in t.screen()


# ---------------------------------------------------------------- Table drag

ROWS = (("ana", "1"), ("bob", "2"), ("cid", "3"))


def test_table_with_drag_reserves_the_marker_column():
    plain = render_to_string(Table(("name", "n"), ROWS), 20, 5).split("\n")
    dragged = render_to_string(Table(("name", "n"), ROWS, drag=Drag(accepts=("t",)), id="t"), 20, 5).split("\n")
    assert dragged[2] == "  " + plain[2]
    assert Table(("name", "n"), ROWS, drag=Drag()).measure(40)[0] == Table(("name", "n"), ROWS).measure(40)[0] + 2


def test_table_draws_the_drop_marker_and_dims_the_dragged_row():
    drag = Drag(accepts=("t",), source=("t", 0), over=("t", 2), moved=True)
    buf = render(Table(("name", "n"), ROWS, drag=drag, id="t"), 20, 5)
    out = buf.lines()
    assert out[4].startswith(f"{DROP_MARKER} cid")
    assert not out[2].startswith(DROP_MARKER)
    assert buf.target_at(5, 2) == ("t", 0)


class Board(Model):
    rows: tuple = ROWS
    drag: Drag = Drag(accepts=("t",))


def board_app() -> App:
    update = Update()

    @update.on((Click, MouseMove, Release))
    def dragging(m: Board, msg):
        if not m.drag.handles(msg):
            return None
        drag = m.drag.handle(msg)
        if not drag.dropped:
            return m.set(drag=drag)
        (_, src), (_, dst) = drag.dropped
        return m.set(drag=drag, rows=reorder(m.rows, src, dst))

    return App(Board(), update, lambda m: Table(("name", "n"), m.rows, drag=m.drag, id="t"))


def test_table_rows_reorder_by_drag_in_an_app():
    t = Tester(board_app(), (20, 6))
    t.click(("t", 2))
    end = next(r for target, r in t.app._last.regions if target == ("t", 0))
    t.send(MouseMove(end.x, end.y, "left"))
    assert t.screen().split("\n")[2].startswith(f"{DROP_MARKER} ana")
    t.send(Release(end.x, end.y))
    assert [r[0] for r in t.model.rows] == ["cid", "ana", "bob"]
    assert DROP_MARKER not in t.screen()
