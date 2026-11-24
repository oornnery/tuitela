"""`json_tree`: JSON data as tree nodes, for `Tree(json_tree(data), on_select=show)`."""

from __future__ import annotations

import json
from typing import Any

from ...render.node import Text
from .tree import TreeNode


def json_tree(data: Any, path: str = "$") -> tuple[TreeNode, ...]:
    """Tree nodes for a JSON value. Each node's key is its path ("$.users[0].name")."""

    def scalar(value: Any) -> tuple[str, str]:
        if isinstance(value, str):
            return json.dumps(value, ensure_ascii=False), "$success"
        if isinstance(value, bool) or value is None:
            return json.dumps(value), "$secondary"
        return json.dumps(value), "$warning"

    def node(label: str, value: Any, where: str) -> TreeNode:
        key = (label, "$primary") if label else ("", None)
        if isinstance(value, dict):
            kids = tuple(node(str(k), v, f"{where}.{k}") for k, v in value.items())
            return TreeNode(Text(key, (f" {{{len(value)}}}", "$muted")), kids, key=where)
        if isinstance(value, list):
            kids = tuple(node(f"[{i}]", v, f"{where}[{i}]") for i, v in enumerate(value))
            return TreeNode(Text(key, (f" [{len(value)}]", "$muted")), kids, key=where)
        text, color = scalar(value)
        return TreeNode(Text(key, (": " if label else "", "$muted"), (text, color)), key=where)

    root = node("", data, path)
    return root.children or (root,)
