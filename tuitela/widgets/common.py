"""Shared by widgets of several folders: the selected row and text styles, group headers and the empty placeholder."""

from __future__ import annotations

from dataclasses import dataclass

from ..render.node import Node, Text
from ..render.style import Style

SELECTED = Style(fg="$bg", bg="$primary", bold=True)  # the selected row of a list or table
SELECTED_TEXT = Style(fg="$bg", bg="$primary")  # a selected span of text (Input, TextArea, ModalEditor)
GROUP_STYLE = Style(fg="$muted", bold=True)  # a `ListGroup`


@dataclass(frozen=True, slots=True)
class ListGroup:
    """A header among the items of a `List` or a `Finder`: drawn in bold, never marked or picked. `None` among the
    items of a `List` is a separator line, as in a `Menu`.

        List((ListGroup("Fruits"), "apple", "pear", None, ListGroup("Roots"), "carrot"))
    """

    label: str


def empty_node(empty: str | Node) -> Node:
    """What a list, table or tree with no rows shows: `empty` (muted when it is a str)."""
    return Text(empty, style="$muted") if isinstance(empty, str) else empty
