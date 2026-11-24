"""Basic Markdown: headings, paragraphs, lists, quotes, code, tables, rule and inline styles.

Inline: **bold**, *italic* or _italic_, `code`, ~~strikethrough~~ and [text](url).
http, https and mailto links become clickable links (OSC 8); other schemes stay as plain text.
"""

from __future__ import annotations

import re
from functools import lru_cache

from ...layout.box import Box, Rule
from ...layout.stack import col, row
from ...render.buffer import Buffer
from ...render.node import Node, Rect, Text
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
_TABLE_RULE = re.compile(r"^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?$")
_TABLE_CELL = re.compile(r"(?:`[^`]*`|\\\||[^|])+")  # `|` inside code or escaped does not split
TABLE_GAP = 3  # columns between cells (where the │ separator goes)
MIN_COLUMN = 6  # minimum column width when the table does not fit
WIDE = 10_000  # "unlimited" width to measure text without wrapping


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
    body = body[1:] if body.startswith("|") else body
    body = body[:-1] if body.endswith("|") and not body.endswith("\\|") else body
    return [c.strip().replace("\\|", "|") for c in _TABLE_CELL.findall(body)]


def _is_table(lines: list[str], i: int) -> bool:
    """Line with `|` followed by the dash line (`|---|:--:|`)."""
    if "|" not in lines[i] or i + 1 >= len(lines):
        return False
    rule = lines[i + 1].strip()
    return "|" in rule and bool(_TABLE_RULE.match(rule))


def _align(mark: str) -> str:
    mark = mark.strip()
    if mark.startswith(":") and mark.endswith(":"):
        return "center"
    return "right" if mark.endswith(":") else "left"


class _Table(Node):
    """Markdown table: cells with inline styles, wrapping when the table does not fit."""

    inert = True
    __slots__ = ("columns", "rows")

    def __init__(self, header: list[str], aligns: list[str], rows: list[list[str]]) -> None:
        super().__init__()
        self.columns = len(header)
        padded = [(r + [""] * self.columns)[: self.columns] for r in rows]
        aligns = (aligns + ["left"] * self.columns)[: self.columns]
        self.rows = [[inline(c, style="bold $primary" if i == 0 else None) for c in r]
                     for i, r in enumerate([header, *padded])]
        for row_cells in self.rows:
            for cell, how in zip(row_cells, aligns, strict=True):
                cell.align = how

    def _widths(self, max_w: int) -> list[int]:
        widths = [max(r[c].measure(WIDE)[0] for r in self.rows) for c in range(self.columns)]
        room = max_w - TABLE_GAP * (self.columns - 1)
        while sum(widths) > room and max(widths) > MIN_COLUMN:  # shrinks the widest column until it fits
            widths[widths.index(max(widths))] -= 1
        return widths

    def _heights(self, widths: list[int]) -> list[int]:
        return [max(cell.measure(w)[1] for cell, w in zip(r, widths, strict=True)) for r in self.rows]

    def _measure(self, max_w: int) -> tuple[int, int]:
        widths = self._widths(max_w)
        return sum(widths) + TABLE_GAP * (self.columns - 1), sum(self._heights(widths)) + 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        widths = self._widths(rect.w)
        line = as_style("$border").cell
        y = rect.y
        for i, (cells, h) in enumerate(zip(self.rows, self._heights(widths), strict=True)):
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


def _blocks(source: str, copy: bool = False) -> list[Node]:
    out: list[Node] = []
    items: set[int] = set()  # list item positions (no blank line between them)
    para: list[str] = []
    lines = source.expandtabs(4).split("\n")

    def flush() -> None:
        if para:
            out.append(inline(" ".join(p.strip() for p in para)))
            para.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):
            flush()
            lang = stripped[3:].strip() or None
            code: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            block = Code("\n".join(code), lang, line_numbers=False, copy=copy, style="$fg")
            out.append(Box(block, style="on $surface", padding=(0, 1)))
        elif not stripped:
            flush()
        elif _is_table(lines, i):
            flush()
            header, aligns = _cells(line), [_align(c) for c in _cells(lines[i + 1])]
            i += 2
            body: list[list[str]] = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                body.append(_cells(lines[i]))
                i += 1
            out.append(_Table(header, aligns, body))
            continue
        elif m := _HEADING.match(stripped):
            flush()
            level = len(m.group(1))
            out.append(inline(m.group(2), style=_HEADING_STYLES.get(level, "bold")))
            if level == 1:
                out.append(Rule(style="$primary", char="━"))
        elif re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            flush()
            out.append(Rule())
        elif stripped.startswith(">"):
            flush()
            quote: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip()[1:].strip())
                i += 1
            out.append(row(Text("▎", style="$secondary"), inline(" ".join(quote), style="italic $muted")))
            continue
        elif m := _BULLET.match(line):
            flush()
            indent = len(m.group(1)) // 2
            marker = m.group(2)
            bullet = "•" if marker in "-*+" else marker
            items.add(len(out))
            out.append(row(Text("  " * indent + f" {bullet} ", style="$primary"), inline(m.group(3))))
        else:
            para.append(line)
        i += 1
    flush()
    return _space(out, items)


def _space(nodes: list[Node], items: set[int]) -> list[Node]:
    """A blank line between blocks, except between consecutive list items and before a heading rule."""
    out: list[Node] = []
    for i, n in enumerate(nodes):
        if i and not (i in items and i - 1 in items) and not isinstance(n, Rule):
            out.append(Text(""))
        out.append(n)
    return out


@lru_cache(maxsize=64)
def _build(source: str, copy: bool = False) -> Node:
    return col(*_blocks(source, copy))


class Markdown(Node):
    """Renders markdown. For long texts, put it inside a Viewport.
    `copy=True` gives every code block a copy button (a click copies the code; no handler needed)."""

    __slots__ = ("copy", "source")

    @property
    def inert(self) -> bool:
        return _build(self.source, self.copy).inert

    def __init__(self, source: str, *, copy: bool = False, **layout) -> None:
        super().__init__(**layout)
        self.source = source
        self.copy = copy

    def _measure(self, max_w: int) -> tuple[int, int]:
        return _build(self.source, self.copy).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        _build(self.source, self.copy).render(buf, rect)
