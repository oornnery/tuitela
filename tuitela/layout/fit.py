"""Fit: a different child for each width (a layout for narrow, medium and wide screens)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Union

from ..render.buffer import Buffer
from ..render.node import Child, Node, Rect, as_node

Choice = Union[Child, Callable[[], Child]]


def _build(choice: Choice) -> Node:
    return as_node(choice if isinstance(choice, (Node, str, Iterator)) else choice())


class Fit(Node):
    """Draws the child whose minimum width is the largest that fits the width it gets (below every minimum: the
    smallest one's). A child can be a function that builds it: only the one drawn is built.

        Fit({0: narrow, 80: medium, 120: wide})                  # nodes
        Fit({0: partial(narrow, m), 100: partial(wide, m)})      # or functions that build them
    """

    __slots__ = ("_built", "choices")

    def __init__(self, choices: dict[int, Choice], **layout) -> None:
        super().__init__(**layout)
        if not choices:
            raise ValueError("Fit: give at least one {minimum width: child}")
        self.choices = sorted(choices.items())
        self._built: dict[int, Node] = {}

    def _pick(self, w: int) -> Node:
        minimum, choice = self.choices[0]
        for at, option in self.choices:
            if at <= w:
                minimum, choice = at, option
        if minimum not in self._built:
            self._built[minimum] = _build(choice)
        return self._built[minimum]

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._pick(max_w).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._pick(rect.w).render(buf, rect)
