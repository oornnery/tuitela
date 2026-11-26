"""Basic Markdown: headings, paragraphs, lists, quotes, code, tables, rule and inline styles.

Inline: **bold**, *italic* or _italic_, `code`, ~~strikethrough~~ and [text](url).
http, https and mailto links become clickable links (OSC 8); other schemes stay as plain text.
"""

from __future__ import annotations

import re
from functools import lru_cache

from ...layout.box import Box, Rule
from ...render.buffer import Buffer
from ...render.node import Col, Component, Node, Rect, Row, Text
from ...render.options import Side
from ...render.style import Style, StyleLike, as_style, safe_link
from ...render.syntax import Code

_INLINE = re.compile(
    r"\*\*(?P<b>.+?)\*\*|~~(?P<s>.+?)~~|`(?P<c>[^`]+)`|\[(?P<lt>[^\]]+)\]\((?P<lu>(?:[^()]|\([^()]*\))+)\)"
    r"|(?<![\w*])\*(?P<i>[^*\s][^*]*?)\*|(?<!\w)_(?P<i2>[^_\s][^_]*?)_(?!\w)"
)
_STYLES = {"b": "bold", "s": "strike $muted", "c": "$warning on $surface", "lt": "underline $primary",
           "i": "italic", "i2": "italic"}
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_HEADING_STYLES = {1: "bold $primary", 2: "bold $secondary", 3: "bold $fg"}
_RULE = re.compile(r"-{3,}|\*{3,}|_{3,}")
_TABLE_RULE = re.compile(r"^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?$")
_TABLE_CELL = re.compile(r"(?:`[^`]*`|\\\||[^|])+")  # `|` inside code or escaped does not split
TABLE_GAP = 3  # columns between cells (where the │ separator goes)
MIN_COLUMN = 6  # minimum column width when the table does not fit
WIDE = 10_000  # "unlimited" width to measure text without wrapping
MARKDOWN_CACHE = 1024  # documents whose built tree is kept (a chat has one per answer)
BLOCK_CACHE = 4096  # top-level blocks (text between blank lines) whose nodes are kept


def inline(source: str, style: StyleLike = None) -> Text:
    """Text with the markdown inline styles applied."""
    parts: list = []
    pos = 0
    for m in _INLINE.finditer(source):
        if m.start() > pos:
            parts.append(source[pos : m.start()])
        kind = "lt" if m.lastgroup == "lu" else m.lastgroup or ""  # every alternative in the pattern is named
        body = m.group("lt") if kind == "lt" else m.group(kind)
        if kind == "c":
            body = f" {body} "
        span_style = as_style(_STYLES[kind])
        url = safe_link(m.group("lu")) if kind == "lt" else None
        parts.append((body, span_style | Style(link=url) if url else span_style))
        pos = m.end()
    parts.append(source[pos:])
    return Text(*parts, style=style)


def _cells(line: str) -> list[str]:
    body = line.strip()
    body = body.removeprefix("|")
    body = body[:-1] if body.endswith("|") and not body.endswith("\\|") else body
    return [c.strip().replace("\\|", "|") for c in _TABLE_CELL.findall(body)]


def _is_table(lines: list[str], i: int) -> bool:
    """Line with `|` followed by the dash line (`|---|:--:|`)."""
    if "|" not in lines[i] or i + 1 >= len(lines):
        return False
    rule = lines[i + 1].strip()
    return "|" in rule and bool(_TABLE_RULE.match(rule))


def _align(mark: str) -> Side:
    mark = mark.strip()
    if mark.startswith(":") and mark.endswith(":"):
        return "center"
    return "right" if mark.endswith(":") else "left"


class _Table(Node):
    """Markdown table: cells with inline styles, wrapping when the table does not fit."""

    inert = True
    __slots__ = ("_layout", "columns", "rows")

    def __init__(self, header: list[str], aligns: list[Side], rows: list[list[str]]) -> None:
        super().__init__()
        self.columns = len(header)
        padded = [(r + [""] * self.columns)[: self.columns] for r in rows]
        left: list[Side] = ["left"]
        aligns = (aligns + left * self.columns)[: self.columns]
        self.rows = [[inline(c, style="bold $primary" if i == 0 else None) for c in r]
                     for i, r in enumerate([header, *padded])]
        for row_cells in self.rows:
            for cell, how in zip(row_cells, aligns, strict=True):
                cell.align = how
        self._layout: tuple[int, list[int], list[int]] | None = None  # the last (max_w, widths, heights)

    def _sizes(self, max_w: int) -> tuple[list[int], list[int]]:
        """Column widths and row heights at `max_w`: kept for the last width (measure and render ask again)."""
        if self._layout is None or self._layout[0] != max_w:
            widths = self._widths(max_w)
            self._layout = (max_w, widths, self._heights(widths))
        return self._layout[1], self._layout[2]

    def _widths(self, max_w: int) -> list[int]:
        widths = [max(r[c].measure(WIDE)[0] for r in self.rows) for c in range(self.columns)]
        room = max_w - TABLE_GAP * (self.columns - 1)
        while sum(widths) > room and max(widths) > MIN_COLUMN:  # shrinks the widest column until it fits
            widths[widths.index(max(widths))] -= 1
        return widths

    def _heights(self, widths: list[int]) -> list[int]:
        return [max(cell.measure(w)[1] for cell, w in zip(r, widths, strict=True)) for r in self.rows]

    def _measure(self, max_w: int) -> tuple[int, int]:
        widths, heights = self._sizes(max_w)
        return sum(widths) + TABLE_GAP * (self.columns - 1), sum(heights) + 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        widths, heights = self._sizes(rect.w)
        line = as_style("$border").cell
        y = rect.y
        for i, (cells, h) in enumerate(zip(self.rows, heights, strict=True)):
            x = rect.x
            for c, (cell, w) in enumerate(zip(cells, widths, strict=True)):
                cell.render(buf, Rect(x, y, w, h))
                x += w + TABLE_GAP
                if c < self.columns - 1:
                    for dy in range(h):
                        buf.put(x - 2, y + dy, "│", line, rect)
            y += h
            if i == 0:
                rule = "─┼─".join("─" * w for w in widths)
                buf.put(rect.x, y, rule, line, rect)
                y += 1


def _fence_end(lines: list[str], i: int) -> int:
    """The line that closes the code fence opened at line `i` (the number of lines when none does)."""
    i += 1
    while i < len(lines) and not lines[i].strip().startswith("```"):
        i += 1
    return i


def _table_end(lines: list[str], i: int) -> int:
    """The line after the table whose header is line `i`."""
    i += 2
    while i < len(lines) and "|" in lines[i] and lines[i].strip():
        i += 1
    return i


def _split(lines: list[str]) -> list[list[str]]:
    """The lines of each top-level block: split at blank lines, but not inside a code fence (the same line
    walk as `_parse`, so a block always starts where the whole parse would be between blocks)."""
    out: list[list[str]] = []
    start = i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith("```"):
            i = _fence_end(lines, i) + 1
        elif _is_table(lines, i) and stripped:  # a table row may start with ``` without opening a fence
            i = _table_end(lines, i)
        else:
            if not stripped and i > start:
                out.append(lines[start:i])
            start = start if stripped else i + 1
            i += 1
    if start < len(lines):
        out.append(lines[start:])
    return out


@lru_cache(maxsize=BLOCK_CACHE)
def _block(text: str, copy: bool) -> tuple[Text, tuple[Node, ...], bool, bool]:
    """One top-level block: the blank line that goes before it, its nodes (spaced), and whether it starts and
    ends with a list item."""
    nodes, items = _parse(text.split("\n"), copy)
    return Text(""), tuple(_space(nodes, items)), 0 in items, len(nodes) - 1 in items


def _blocks(source: str, copy: bool = False) -> list[Node]:
    """The nodes of a document, built block by block: while an answer streams in, only its last block (the one
    still growing) is parsed again. A blank line goes between blocks, except between list items and before a
    heading's rule."""
    out: list[Node] = []
    after_item = False
    for lines in _split(source.expandtabs(4).split("\n")):
        gap, nodes, starts_item, ends_item = _block("\n".join(lines), copy)
        if out and not (starts_item and after_item) and not isinstance(nodes[0], Rule):
            out.append(gap)
        out += nodes
        after_item = ends_item
    return out


def _continues(lines: list[str], i: int) -> bool:
    """Whether line `i` goes on the list item above it: plain text, not a new item or block."""
    if i >= len(lines) or _BULLET.match(lines[i]) or _is_table(lines, i):
        return False
    stripped = lines[i].strip()
    return bool(stripped) and not stripped.startswith(("```", "#", ">")) and not _RULE.fullmatch(stripped)


Block = tuple[list[Node], int, bool]  # the nodes of a block, the line after it, it is a list item


def _fence(lines: list[str], i: int, copy: bool) -> Block:
    end = _fence_end(lines, i)
    lang = lines[i].strip()[3:].strip() or None
    block = Code("\n".join(lines[i + 1 : end]), lang, line_numbers=False, copy=copy, style="$fg")
    return [Box(block, style="on $surface", padding=(0, 1))], end + 1, False


def _table(lines: list[str], i: int) -> Block:
    end = _table_end(lines, i)
    header, aligns = _cells(lines[i]), [_align(c) for c in _cells(lines[i + 1])]
    return [_Table(header, aligns, [_cells(line) for line in lines[i + 2 : end]])], end, False


def _heading(level: int, text: str) -> list[Node]:
    title = inline(text, style=_HEADING_STYLES.get(level, "bold"))
    return [title, Rule(style="$primary", char="━")] if level == 1 else [title]


def _quote(lines: list[str], i: int) -> Block:
    end = i
    while end < len(lines) and lines[end].strip().startswith(">"):
        end += 1
    text = " ".join(line.strip()[1:].strip() for line in lines[i:end])
    return [Row(Text("▎", style="$secondary"), inline(text, style="italic $muted"))], end, False


def _bullet(lines: list[str], i: int, indent: str, marker: str, first: str) -> Block:
    text = [first]
    while _continues(lines, i + 1):
        i += 1
        text.append(lines[i].strip())
    bullet = "•" if marker in "-*+" else marker
    row = Row(Text("  " * (len(indent) // 2) + f" {bullet} ", style="$primary"), inline(" ".join(text)))
    return [row], i + 1, True


def _read_block(lines: list[str], i: int, copy: bool) -> Block | None:
    """The block that starts at line `i`; None when the line is text of a paragraph. A blank line is a block
    with no nodes: it only ends the paragraph before it."""
    line = lines[i]
    stripped = line.strip()
    if stripped.startswith("```"):
        return _fence(lines, i, copy)
    if not stripped:
        return [], i + 1, False
    if _is_table(lines, i):
        return _table(lines, i)
    if m := _HEADING.match(stripped):
        return _heading(len(m.group(1)), m.group(2)), i + 1, False
    if _RULE.fullmatch(stripped):
        return [Rule()], i + 1, False
    if stripped.startswith(">"):
        return _quote(lines, i)
    if m := _BULLET.match(line):
        return _bullet(lines, i, m.group(1), m.group(2), m.group(3))
    return None


def _parse(lines: list[str], copy: bool) -> tuple[list[Node], set[int]]:
    """The nodes of `lines` and the positions of the list items among them."""
    out: list[Node] = []
    items: set[int] = set()
    para: list[str] = []
    i = 0
    while i < len(lines):
        block = _read_block(lines, i, copy)
        if block is None:
            para.append(lines[i])
            i += 1
            continue
        if para:  # a block ends the paragraph being read
            out.append(inline(" ".join(p.strip() for p in para)))
            para = []
        nodes, i, item = block
        if item:
            items.add(len(out))
        out.extend(nodes)
    if para:
        out.append(inline(" ".join(p.strip() for p in para)))
    return out, items


def _space(nodes: list[Node], items: set[int]) -> list[Node]:
    """A blank line between blocks, except between consecutive list items and before a heading rule."""
    out: list[Node] = []
    for i, n in enumerate(nodes):
        if i and not (i in items and i - 1 in items) and not isinstance(n, Rule):
            out.append(Text(""))
        out.append(n)
    return out


@lru_cache(maxsize=MARKDOWN_CACHE)
def _build(source: str, copy: bool = False) -> Node:
    return Col(*_blocks(source, copy))


class Markdown(Component):
    """Renders markdown. For long texts, put it inside a Viewport (it draws only the blocks in its window).
    `copy=True` gives every code block a copy button (a click copies the code; no handler needed)."""

    __slots__ = ("copy", "source")

    @property
    def inert(self) -> bool:  # type: ignore[override]  # a class attribute in Node, worked out here
        return self.tree().inert

    def __init__(self, source: str, *, copy: bool = False, **layout) -> None:
        super().__init__(**layout)
        self.source = source
        self.copy = copy

    def build(self) -> Node:
        return _build(self.source, self.copy)
