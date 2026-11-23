"""AstView: the syntax tree of Python source (standard `ast` module) on top of `Tree`.

    AstView(m.source, m.sel, m.open, id="ast")              # in the view; invalid source shows the error
    rows = flatten_tree(ast_tree(m.source), m.open)         # navigate like a Tree (↑/↓, toggle `rows[i].node.id`)
    span = ast_span(m.source, m.sel, m.open)                # (start_line, end_line) of the selected node
    Code(m.source, highlight_lines=set(range(span[0], span[1] + 1)) if span else set())
"""

from __future__ import annotations

import ast
from functools import lru_cache

from ..render.node import Component, Node, Text
from .lists import Tree, TreeNode, flatten_tree

AST_CACHE = 32
VALUE_WIDTH = 24  # longest constant shown before it is cut with …
NAME_FIELDS = ("name", "id", "arg", "attr", "module")
HIDDEN = (ast.expr_context, ast.operator, ast.boolop, ast.unaryop, ast.cmpop)  # shown as `op`, not as children


def _constant(value: object) -> str:
    text = repr(value)
    return text if len(text) <= VALUE_WIDTH else text[: VALUE_WIDTH - 1] + "…"


def _details(node: ast.AST) -> list[tuple[str, str]]:
    """Key attributes as (text, style) parts: names, constant value, operator and line span."""
    parts = [(f" {name}={value}", "$fg") for name in NAME_FIELDS
             if isinstance(value := getattr(node, name, None), str)]
    if isinstance(node, ast.Constant):
        parts.append((f" {_constant(node.value)}", "$success"))
    op = getattr(node, "op", None)
    if isinstance(op, ast.AST):
        parts.append((f" {type(op).__name__}", "$warning"))
    start, end = getattr(node, "lineno", None), getattr(node, "end_lineno", None)
    if start is not None:
        parts.append((f"  L{start}" if end in (None, start) else f"  L{start}-{end}", "$muted"))
    return parts


def _node(node: ast.AST, path: tuple[int, ...]) -> TreeNode:
    kids = [child for child in ast.iter_child_nodes(node) if not isinstance(child, HIDDEN)]
    start = getattr(node, "lineno", None)
    span = None if start is None else (start, getattr(node, "end_lineno", None) or start)
    label = Text((type(node).__name__, "bold $primary"), *_details(node), wrap=False)
    return TreeNode(label, tuple(_node(child, (*path, i)) for i, child in enumerate(kids)), key=path, data=span)


@lru_cache(maxsize=AST_CACHE)
def ast_tree(source: str) -> tuple[TreeNode, ...]:
    """Tree nodes of the module's statements. Each key is the path of child indices, each `data` the
    (start_line, end_line) of the node or None. Raises SyntaxError (ValueError for null bytes on 3.10) for
    invalid source. Cached: source typed live is fine.
    """
    module = ast.parse(source)
    return _node(module, ()).children


def ast_span(source: str, selected: int, expanded: frozenset | set = frozenset()) -> tuple[int, int] | None:
    """(start_line, end_line) of the selected visible row, or None (invalid source, no row, node without lines)."""
    try:
        rows = flatten_tree(ast_tree(source), expanded)
    except (SyntaxError, ValueError):
        return None
    return rows[selected].node.data if 0 <= selected < len(rows) else None


class AstView(Component):
    """Syntax tree of Python source: node type, key attributes (name, id, value, op...) and line numbers.

        AstView("x = 1 + 2", m.sel, m.open, focused=True, id="ast")

    Selected row and expanded keys live in your model, as with `Tree`. A syntax error shows in `$error`.
    """

    __slots__ = ("expanded", "focused", "selected", "source", "tree_id")

    def __init__(self, source: str, selected: int = 0, expanded: frozenset | set = frozenset(), *,
                 focused: bool = True, **layout) -> None:
        tree_id = layout.pop("id", None)
        super().__init__(**layout)
        if not isinstance(source, str):
            raise TypeError(f"AstView: expected a text, got {type(source).__name__}")
        self.source, self.selected, self.expanded, self.focused = source, selected, expanded, focused
        self.tree_id = tree_id

    def build(self) -> Node:
        try:
            roots = ast_tree(self.source)
        except SyntaxError as e:
            return Text(f"line {e.lineno}: {e.msg}", style="$error")
        except ValueError as e:  # null bytes on Python 3.10
            return Text(str(e), style="$error")
        if not roots:
            return Text("empty module", style="$muted")
        return Tree(roots, self.selected, self.expanded, focused=self.focused, id=self.tree_id)
