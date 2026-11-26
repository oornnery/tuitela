"""Bullets: a static list of text with bullets, numbers, letters or roman numerals, nested by level.

    Bullets(("install", "configure", ("the theme", "the keys"), "run"))       # • with ◦ and ▪ below
    Bullets(steps, marker="1.")                                              # also "a." and "i."
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, get_args

from ...render.node import Col, Component, Node, Row, Text
from ...render.options import BulletMarker
from ...render.style import StyleLike
from ...render.text import str_width

MARKERS = get_args(BulletMarker)
DOTS = ("•", "◦", "▪")  # the bullet of each level, again from the first past the last
ROMAN = ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"),
         (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"))
LETTERS = 26
MARKER_STYLE = "$primary"


def _letters(n: int) -> str:
    """1 -> "a", 26 -> "z", 27 -> "aa": like the columns of a spreadsheet."""
    out = ""
    while n:
        n, rest = divmod(n - 1, LETTERS)
        out = chr(ord("a") + rest) + out
    return out


def _roman(n: int) -> str:
    out = ""
    for value, digits in ROMAN:
        count, n = divmod(n, value)
        out += digits * count
    return out


def _marker(kind: str, n: int, depth: int) -> str:
    """The marker of the n-th item (from 1) of a level."""
    if kind == "•":
        return DOTS[depth % len(DOTS)]
    if kind == "1.":
        return f"{n}."
    return f"{_letters(n) if kind == 'a.' else _roman(n)}."


class Bullets(Component):
    """A list of text items, each after its marker: `marker="•"` (the default, ◦ and ▪ on the levels below),
    "1.", "a." or "i.". An item that is itself a sequence is a level below the item before it, counted from one
    again. A long item wraps under its own text; the markers of a level line up on the right.

        Bullets(("one", "two", ("two.a", "two.b"), "three"), marker="1.")
    """

    __slots__ = ("items", "marker")

    def __init__(self, items: Sequence[Any], *, marker: BulletMarker = "•", style: StyleLike = None,
                 **layout) -> None:
        if marker not in MARKERS:
            raise ValueError(f"Bullets: unknown marker {marker!r} (options: {', '.join(MARKERS)})")
        super().__init__(style, **layout)
        self.items = tuple(items)
        self.marker = marker

    def build(self) -> Col:
        return Col(*self._rows(self.items, 0, 0))

    def _rows(self, items: Sequence[Any], depth: int, indent: int) -> list[Node]:
        """The rows of one level; the levels below start under the text of this one."""
        marks = [_marker(self.marker, n, depth) for n in range(1, sum(isinstance(i, str) for i in items) + 1)]
        width = max((str_width(mark) for mark in marks), default=0)
        numbered, out = iter(marks), list[Node]()
        for item in items:
            if not isinstance(item, str):
                out += self._rows(item, depth + 1, indent + width + 1)
                continue
            prefix = " " * indent + f" {next(numbered).rjust(width)} "
            out.append(Row(Text(prefix, style=MARKER_STYLE, wrap=False), Text(item, style=self.style)))
        return out
