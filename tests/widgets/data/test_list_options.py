"""Tree with children loaded on demand."""

from __future__ import annotations

from tuitela import App, Model, Update
from tuitela.render.node import render_to_string
from tuitela.testing import Tester
from tuitela.widgets.data.tree import Tree, TreeNode, TreeState, flatten_tree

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
    tree = Tree(TreeState((folder("src", calls),), expanded=frozenset({"src"})))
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
    tree = Tree(TreeState((TreeNode("empty/", key="e", load=lambda n: ()),), expanded=frozenset({"e"})))
    assert render_to_string(tree, 20, 2).strip() == "▾ empty/"


def explorer_app(calls: list) -> App:
    roots = [folder("src", calls), TreeNode("README")]
    return App(Model(), Update(), lambda m: Tree(roots, id="tree"))  # the App keeps the mark and the open nodes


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
