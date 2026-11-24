"""AstView: Python syntax tree on top of Tree, with line spans for highlighting."""

import ast

import pytest

from tuitela import App, Click, Code, Model, Update, clamp, flatten_tree, render_to_string, row
from tuitela.testing import Tester
from tuitela.widgets.astview import AstView, ast_span, ast_tree

SOURCE = """import os

def area(w, h=2):
    return w * h + 1

print(area(3))
"""
OPEN = frozenset({(1,), (1, 1)})  # the function and its Return


def test_tree_lists_statements_with_names_and_lines():
    roots = ast_tree(SOURCE)
    assert len(roots) == 3  # one per statement
    labels = [r.node.label.plain for r in flatten_tree(roots, OPEN)]
    assert labels[:2] == ["Import  L1", "FunctionDef name=area  L3-4"]
    assert "Return  L4" in labels and "BinOp Add  L4" in labels


def test_constants_operators_and_contexts():
    rows = flatten_tree(ast_tree("x = 'hi' + 1\n"), frozenset({(0,), (0, 1)}))
    labels = [r.node.label.plain for r in rows]
    assert labels == ["Assign  L1", "Name id=x  L1", "BinOp Add  L1", "Constant 'hi'  L1", "Constant 1  L1"]
    long = flatten_tree(ast_tree(f"s = {'x' * 60!r}\n"), frozenset({(0,)}))[-1].node.label.plain
    assert "…" in long and len(long) < 40


def test_keys_are_paths_and_data_is_the_line_span():
    roots = ast_tree(SOURCE)
    func = roots[1]
    assert func.key == (1,) and func.data == (3, 4)
    assert all(child.key[:1] == (1,) for child in func.children)


def test_ast_span_follows_the_selected_row():
    assert ast_span(SOURCE, 0) == (1, 1)
    assert ast_span(SOURCE, 1, OPEN) == (3, 4)
    assert ast_span(SOURCE, 99) is None
    assert ast_span("def (:", 0) is None
    arguments = flatten_tree(ast_tree(SOURCE), OPEN)[2].node
    assert arguments.data is None  # `arguments` has no line numbers


def test_view_renders_the_tree_and_errors():
    out = render_to_string(AstView(SOURCE, 1, OPEN), 50, 10)
    assert "▾ FunctionDef name=area" in out and "▸ Expr" in out
    assert render_to_string(AstView("def (:"), 40, 1).startswith("line 1:")
    assert render_to_string(AstView(""), 40, 1) == "empty module"
    with pytest.raises(TypeError):
        AstView(ast.parse("x"))


class Screen(Model):
    sel: int = 0
    open: frozenset = frozenset()


def app() -> Tester:
    update = Update()

    def rows(m):
        return flatten_tree(ast_tree(SOURCE), m.open)

    @update.key("up", "down")
    def move(m, key):
        return m.set(sel=clamp(m.sel + (1 if key.name == "down" else -1), 0, len(rows(m)) - 1))

    @update.key("enter")
    def toggle(m):
        node = rows(m)[m.sel].node
        return m.set(open=m.open ^ {node.id}) if node.children else m

    @update.on(Click, target=("ast", int))
    def click(m, msg):
        return m.set(sel=msg.target[1])

    def view(m):
        span = ast_span(SOURCE, m.sel, m.open)
        lines = set(range(span[0], span[1] + 1)) if span else set()
        return row(AstView(SOURCE, m.sel, m.open, id="ast", grow=1), Code(SOURCE, highlight_lines=lines, grow=1))

    return Tester(App(Screen(), update, view), (90, 12))


def test_navigate_expand_and_highlight_the_code():
    t = app()
    t.press("down", "enter")
    assert t.model.open == {(1,)} and "├─ ▸ arguments" in t.screen()
    lines = t.screen().split("\n")
    assert "▌" in lines[2] and "▌" in lines[3] and "▌" not in lines[0]  # lines 3-4 marked in the Code
    t.click(("ast", 0))
    assert t.model.sel == 0 and ast_span(SOURCE, 0, t.model.open) == (1, 1)
    t.press("down")
    assert t.model.sel == 1
