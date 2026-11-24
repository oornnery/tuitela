"""Tree: TreeState, plain roots kept by the App, lazy loading, the file system, JsonView, AstView."""

from pathlib import Path

from tuitela import App, Model, Scroll, Update
from tuitela.testing import Tester
from tuitela.widgets.data.ast import AstView
from tuitela.widgets.data.json import JsonView
from tuitela.widgets.data.tree import Tree, TreeNode, TreeState, file_roots

LOADS: list = []


def load_src(node: TreeNode) -> tuple[TreeNode, ...]:
    LOADS.append(node.id)
    return (TreeNode("app.py"), TreeNode("cli.py"))


ROOTS = (TreeNode("src/", key="src", load=load_src), TreeNode("docs/", (TreeNode("guide.md"),), key="docs"),
         TreeNode("README.md"))


class Explorer(Model):
    tree: TreeState = TreeState(ROOTS)
    chosen: str = ""
    toggled: tuple = ()
    opened: str = ""


def chosen(m: Explorer, node: TreeNode) -> Explorer:
    return m.set(chosen=node.label if isinstance(node.label, str) else node.label.plain)


def toggled(m: Explorer, node: TreeNode) -> Explorer:
    return m.set(toggled=(*m.toggled, node.id))


def state_view(m: Explorer):
    return Tree(m.tree, on_select=chosen, on_toggle=toggled, id="tree")


def plain_view(m: Explorer):
    return Tree(ROOTS, on_select=chosen)


def make(view, size=(30, 8)) -> Tester:
    return Tester(App(Explorer(), Update(), view), size)


def test_keys_open_close_move_and_select_and_children_load_once():
    LOADS.clear()
    t = make(state_view)
    t.press("enter")  # opens src/: loads its children once
    assert "src" in t.model.tree.expanded and t.model.toggled == ("src",)
    assert "app.py" in t.screen()
    t.press("down", "down", "up", "enter")
    assert t.model.chosen == "app.py" and LOADS == ["src"]
    t.press("left")  # on a child: goes to the parent
    assert t.model.tree.current.id == "src"
    t.press("left")  # closes it
    assert "src" not in t.model.tree.expanded and "app.py" not in t.screen()
    t.press("right", "right")  # opens, then goes to the first child
    assert t.model.tree.current.label == "app.py" and LOADS == ["src"]


def test_clicks_mark_then_choose_and_the_wheel_moves():
    t = make(state_view)
    t.click(("tree", 2))
    assert t.model.tree.index == 2 and t.model.chosen == ""
    t.click(("tree", 2))
    assert t.model.chosen == "README.md"
    t.send(Scroll(1, 1, -1))
    assert t.model.tree.index == 1


def test_plain_roots_the_app_keeps_the_mark_and_what_is_open():
    t = make(plain_view)
    t.press("down", "enter", "down", "enter")
    assert t.model.chosen == "guide.md"
    assert "guide.md" in t.screen()


def test_with_roots_follows_the_marked_node_by_id():
    s = TreeState(ROOTS, index=2)
    assert s.with_roots(ROOTS[::-1]).current.label == "README.md"


def picked_path(m: Explorer, path: Path) -> Explorer:
    return m.set(opened=path.name)


def files_view(m: Explorer):
    return Tree.files(m.chosen or ".", on_pick=picked_path, hidden=False)


def test_files_tree_lists_folders_first_hides_dot_files_and_picks_paths(tmp_path: Path, monkeypatch):
    (tmp_path / "b.txt").write_text("b")
    (tmp_path / ".hidden").write_text("h")
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "inner.txt").write_text("i")
    assert [n.label for n in file_roots(tmp_path)] == ["a/", "b.txt"]
    assert [n.label for n in file_roots(tmp_path, hidden=True)] == ["a/", ".hidden", "b.txt"]
    monkeypatch.chdir(tmp_path)
    t = make(files_view)
    t.press("enter")  # opens a/
    assert "inner.txt" in t.screen()
    t.press("down", "enter")
    assert t.model.opened == "inner.txt"
    assert TreeState.files(tmp_path).roots == file_roots(tmp_path)


def test_a_folder_without_permission_is_empty(tmp_path: Path):
    assert file_roots(tmp_path / "missing") == ()


def json_view(m: Explorer):
    return JsonView({"user": {"name": "ana"}, "tags": [1, 2]}, on_select=chosen)


def ast_view(m: Explorer):
    return AstView("x = 1\n", on_select=chosen)


def test_json_view_and_ast_view_navigate_with_no_app_code():
    t = make(json_view)
    t.press("enter", "down", "enter")
    assert "name" in t.model.chosen
    t = make(ast_view, (40, 6))
    t.press("enter")  # opens the Assign
    assert "Name" in t.screen()
    t.press("down", "enter")
    assert "Name" in t.model.chosen
