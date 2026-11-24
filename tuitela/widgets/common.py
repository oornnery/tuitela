"""Shared by widgets of several folders: the selected row and text styles, and the empty placeholder."""

from __future__ import annotations

from ..render.node import Node, Text
from ..render.style import Style

SELECTED = Style(fg="$bg", bg="$primary", bold=True)  # the selected row of a list or table
SELECTED_TEXT = Style(fg="$bg", bg="$primary")  # a selected span of text (Input, TextArea, ModalEditor)


def empty_node(empty: str | Node) -> Node:
    """What a list, table or tree with no rows shows: `empty` (muted when it is a str)."""
    return Text(empty, style="$muted") if isinstance(empty, str) else empty
