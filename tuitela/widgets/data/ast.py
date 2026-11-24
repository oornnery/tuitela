"""`ast_tree`: the syntax tree of Python source (standard `ast` module) as tree nodes, for `Tree`.

    Tree(ast_tree(m.source), on_select=show_lines)          # in the view; raises SyntaxError on invalid source

    def show_lines(m, node):                                # node.data: (start_line, end_line)
        return m.set(span=node.data)

    Code(m.source, highlight_lines=set(range(m.span[0], m.span[1] + 1)) if m.span else set())
"""

from __future__ import annotations

import ast
from functools import lru_cache

from ...render.node import Text
from .tree import TreeNode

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
