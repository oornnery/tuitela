"""JsonView and `json_tree`: JSON data as an expandable tree."""

from __future__ import annotations

import json
from collections.abc import Callable, Hashable
from typing import Any

from ...render.node import UNSET, Component, Node, Text
from .tree import Tree, TreeNode, TreeState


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
    return root.children if root.children else (root,)


class JsonView(Component):
    """Tree of a JSON value, with colored keys and values; each node's key is its path ("$.users[0].name").

        JsonView(data, on_select=show)               # the App keeps the mark and the open nodes
        JsonView(m.json, on_select=show)             # m.json: TreeState(json_tree(data)), when the app needs them

    `on_select(model, node)` and `on_toggle(model, node)` as in `Tree`.
    """

    __slots__ = ("data", "options")

    def __init__(self, data: Any, *, on_select: Callable | None = None, on_toggle: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, focused: bool | None = None, **layout) -> None:
        tree_id = layout.pop("id", None)
        super().__init__(**layout)
        self.data = data
        self.options: dict[str, Any] = {"on_select": on_select, "on_toggle": on_toggle, "value": value, "key": key,
                        "focused": focused, "id": tree_id}

    def build(self) -> Node:
        roots = self.data if isinstance(self.data, TreeState) else json_tree(self.data)
        return Tree(roots, **self.options)
