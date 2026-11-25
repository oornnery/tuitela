"""`ast_tree`: Python syntax tree nodes for `Tree`, with line spans for highlighting."""

from tuitela import App, Code, Model, Row, Text, Tree, TreeState, Update, render_to_string
from tuitela.testing import Tester
from tuitela.widgets.data.ast import ast_tree
from tuitela.widgets.data.tree import flatten_tree

SOURCE = """import os

def area(w, h=2):
    return w * h + 1

print(area(3))
"""
OPEN = frozenset({(1,), (1, 1)})  # the function and its Return


def plain(label: str | Text) -> str:
    """The text of a tree label, without its styles."""
    return label.plain if isinstance(label, Text) else label


def test_tree_lists_statements_with_names_and_lines():
    roots = ast_tree(SOURCE)
    assert len(roots) == 3  # one per statement
    labels = [plain(r.node.label) for r in flatten_tree(roots, OPEN)]
    assert labels[:2] == ["Import  L1", "FunctionDef name=area  L3-4"]
    assert "Return  L4" in labels and "BinOp Add  L4" in labels


def test_constants_operators_and_contexts():
    rows = flatten_tree(ast_tree("x = 'hi' + 1\n"), frozenset({(0,), (0, 1)}))
    labels = [plain(r.node.label) for r in rows]
    assert labels == ["Assign  L1", "Name id=x  L1", "BinOp Add  L1", "Constant 'hi'  L1", "Constant 1  L1"]
    long = plain(flatten_tree(ast_tree(f"s = {'x' * 60!r}\n"), frozenset({(0,)}))[-1].node.label)
    assert "…" in long and len(long) < 40


def test_keys_are_paths_and_data_is_the_line_span():
    roots = ast_tree(SOURCE)
    func = roots[1]
    assert func.key == (1,) and func.data == (3, 4)
    assert all(isinstance(child.key, tuple) and child.key[:1] == (1,) for child in func.children)


def test_nodes_without_lines_have_no_span():
    arguments = flatten_tree(ast_tree(SOURCE), OPEN)[2].node
    assert arguments.data is None  # `arguments` has no line numbers


def test_tree_renders_the_syntax_tree_and_an_empty_module():
    out = render_to_string(Tree(TreeState(ast_tree(SOURCE), index=1, expanded=OPEN)), 50, 10)
    assert "▾ FunctionDef name=area" in out and "▸ Expr" in out
    assert "Import" in render_to_string(Tree(ast_tree(SOURCE)), 50, 10)
    assert render_to_string(Tree(ast_tree(""), empty="empty module"), 40, 1) == "empty module"


class Screen(Model):
    span: tuple | None = None


def show(m: Screen, node) -> Screen:
    """The lines of the chosen (or opened) node, highlighted in the Code."""
    return m.set(span=node.data)


def view(m: Screen):
    lines = set(range(m.span[0], m.span[1] + 1)) if m.span else set()
    return Row(Tree(ast_tree(SOURCE), on_select=show, on_toggle=show, id="ast", grow=1),
               Code(SOURCE, highlight_lines=lines, grow=1))


def test_navigate_expand_and_highlight_the_code():
    t = Tester(App(Screen(), Update(), view), (90, 12))
    t.press("down", "enter")
    assert t.model.span == (3, 4) and "├─ ▸ arguments" in t.screen()
    lines = t.screen().split("\n")
    assert "▌" in lines[2] and "▌" in lines[3] and "▌" not in lines[0]  # lines 3-4 marked in the Code
    t.click(("ast", 0)).click(("ast", 0))  # the first click marks the row, the second chooses it
    assert t.model.span == (1, 1)
