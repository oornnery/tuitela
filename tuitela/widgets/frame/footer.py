"""Footer and Help: the key shortcuts of the running app.

    Footer()                                                               # the running app's shortcuts
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from ...core.keymap import key_from_label, keys_in_label
from ...core.keys import Press
from ...layout.box import Box
from ...render.buffer import Buffer
from ...render.node import Component, Node, Rect, Row, Text
from ...render.style import Style, StyleLike, is_solid
from ...render.text import str_width

ROW_GAP = 2  # columns between a key and its description in `Help(rows=True)`

class Help(Node):
    """Shortcut line: "↑/k up · q quit". Accepts (key, description) pairs; with none (`Help()`), the running
    app's active shortcuts and the focused widget's keys (one line).

    With `wrap=False` it stays on one line and shows only the shortcuts that fit whole. `rows=True` puts each
    shortcut on a line of its own, the descriptions aligned: the list of a key menu, in a `Panel` with a title.
    `muted` pairs are drawn dimmed but stay clickable: `Help()` mutes the app's shortcuts that the focused widget
    takes as its own keys (a text field types them).

        Panel(Help([("f", "Open file picker"), ("w", "Write changes")], rows=True), title="Space")
    """

    __slots__ = ("muted", "pairs", "rows", "wrap")

    def __init__(self, pairs: Iterable[tuple[str, str]] | None = None, *, style: StyleLike = None,
                 wrap: bool = True, rows: bool = False, muted: Iterable[tuple[str, str]] = (), **layout) -> None:
        super().__init__(style, **layout)
        self.pairs = None if pairs is None else list(pairs)  # None: read from the App while drawing
        self.wrap = wrap and pairs is not None
        self.rows = rows
        self.muted = frozenset(muted)

    def _measure(self, max_w: int) -> tuple[int, int]:
        if self.pairs is None:
            return max_w, 1
        if self.rows:
            widest = max((str_width(desc) for _, desc in self.pairs), default=0)
            return min(max_w, self._key_width() + widest), len(self.pairs)
        return self._fit(max_w).measure(max_w)

    def render(self, buf: Buffer, rect: Rect) -> None:
        if self.pairs is None:  # a fresh copy with the App's shortcuts: the node itself stays reusable
            hints = buf.ctx.hints if buf.ctx is not None else None
            shown, typed = hints() if hints is not None else ([], frozenset())
            Help(shown, style=self.style, wrap=False, rows=self.rows, muted=typed).render(buf, rect)
            return
        super().render(buf, rect)

    def _key_width(self) -> int:
        """Columns of the key column of the rows look: the widest key and the gap after it."""
        return max((str_width(k) for k, _ in self.pairs or ()), default=0) + ROW_GAP

    def _render_rows(self, buf: Buffer, rect: Rect) -> None:
        """One shortcut per line; the whole line is a button for its (first) key."""
        left = self._key_width()
        for y, (k, desc) in enumerate((self.pairs or ())[: rect.h], rect.y):
            line = Rect(rect.x, y, rect.w, 1)
            key_style = Style(fg="$muted") if (k, desc) in self.muted else Style(fg="$primary", bold=True)
            buf.put(rect.x, y, k, (self.style | key_style).cell, line)
            buf.put(rect.x + left, y, desc, (self.style | Style(fg="$muted")).cell, line)
            buf.regions.append((Press(key_from_label(k)), line))

    def _text(self, max_w: int | None = None) -> Text:
        parts: list = []
        used = 0
        for i, (k, desc) in enumerate(self.pairs or ()):
            sep = " · " if i else ""
            size = str_width(f"{sep}{k} {desc}")
            if max_w is not None and used + size > max_w:
                break
            if sep:
                parts.append((sep, "$border"))
            parts += [(k, "$muted" if (k, desc) in self.muted else "bold $primary"), (f" {desc}", "$muted")]
            used += size
        return Text(*parts, style=self.style, wrap=max_w is None)

    def _fit(self, w: int) -> Text:
        return self._text(None if self.wrap else w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.rows:
            self._render_rows(buf, rect)
            return
        self._fit(rect.w).render(buf, rect)
        x = rect.x
        for i, (k, desc) in enumerate(self.pairs or ()):  # each shortcut on the first line is a button for its key
            x += str_width(" · ") if i else 0
            size = str_width(f"{k} {desc}")
            if x + size > rect.x + rect.w:
                break
            buf.regions.append((Press(key_from_label(k)), Rect(x, rect.y, size, 1)))  # the description: first key
            self._key_targets(buf, k, x, rect.y)
            x += size

    def _key_targets(self, buf: Buffer, label: str, x: int, y: int) -> None:
        """A hint that shows several keys ("↑/k/↓/j", "←↑↓→") gets one button per key, over the first."""
        for shown, name in keys_in_label(label):
            at = label.find(shown, 0)
            width = str_width(shown)
            buf.regions.append((Press(name), Rect(x + str_width(label[:at]), y, width, 1)))
            label = label[:at] + " " * len(shown) + label[at + len(shown):]  # the same text may repeat


class Footer(Component):
    """Standard footer: shortcuts on the left (only those that fit) and info on the right.

        Footer()                     # the running app's active shortcuts and the focused widget's keys
        Footer(None, "v1.2")         # the same, with info on the right
        Footer([("ctrl+s", "send")]) # these (key, description) pairs instead
    """

    __slots__ = ("gap", "keys", "right", "solid")

    def __init__(self, keys: Iterable[tuple[str, str]] | None = None, *right: Any, gap: int = 2,
                 solid: bool | None = None, **layout) -> None:
        super().__init__(**layout)
        self.solid = is_solid(solid)
        self.keys = keys
        self.right = right
        self.gap = gap

    def build(self) -> Node:
        extras = [r if isinstance(r, Node) else Text(str(r), style="$muted", wrap=False) for r in self.right if r]
        row = Row(Help(self.keys, wrap=False, grow=1), *extras, gap=self.gap)
        return Box(row, style="on $surface") if self.solid else row  # solid: a bar from edge to edge
