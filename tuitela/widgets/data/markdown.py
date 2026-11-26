"""Basic Markdown: headings, paragraphs, lists, quotes, code, tables, rule and inline styles.

Inline: **bold**, *italic* or _italic_, `code`, ~~strikethrough~~ and [text](url).
http, https and mailto links become clickable links (OSC 8); other schemes stay as plain text.

`Markdown(text, toc=True)` draws the headings as a list beside the document, which scrolls by itself: ↑/↓ pick a
heading, enter (or a click) scrolls the document to it; pgup/pgdn, home/end and the wheel scroll the document.
"""

from __future__ import annotations

import re
from collections.abc import Hashable
from functools import lru_cache
from typing import Any

from ...core.keys import WHEEL_LINES, Click, Scroll
from ...core.state import Model, clamp
from ...layout.box import Box, Rule
from ...layout.viewport import END, PAGE, Viewport
from ...render.buffer import Buffer
from ...render.node import Col, Component, Node, Rect, Row, Stack, Text, Widget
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
TOC_WIDTH = 24  # columns of the table of contents at most
TOC_SHARE = 3  # and at most a third of the width
TOC_GAP = 2  # the separator and a space between the contents and the document
TOC_INDENT = 2  # columns per heading level
TOC_STEPS = {"up": -1, "k": -1, "down": 1, "j": 1}
TOC_SCROLLS = {"pgup": -PAGE, "pgdn": PAGE, "home": -END, "end": END}


def inline(source: str, style: StyleLike = None) -> Text:
    """Text with the markdown inline styles applied."""
    return Text(*_parts(source), style=style)


def _parts(source: str) -> list:
    """The spans of `source` with the markdown inline styles."""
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
    return parts


class _Heading(Text):
    """A heading's title: a Text that a table of contents finds among the document's nodes."""

    __slots__ = ("level",)

    def __init__(self, level: int, source: str) -> None:
        super().__init__(*_parts(source), style=_HEADING_STYLES.get(level, "bold"))
        self.level = level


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
    title = _Heading(level, text)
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
    `copy=True` gives every code block a copy button (a click copies the code; no handler needed). `toc=True`
    shows the headings beside the document, which then scrolls by itself (no Viewport around it).

        Markdown(text, toc=True, grow=1)     # ↑/↓ and enter (or a click) go to a heading
    """

    __slots__ = ("copy", "source", "toc")

    @property
    def inert(self) -> bool:  # type: ignore[override]  # a class attribute in Node, worked out here
        return self.tree().inert

    def __init__(self, source: str, *, copy: bool = False, toc: bool = False, **layout) -> None:
        super().__init__(**layout)
        self.source = source
        self.copy = copy
        self.toc = toc

    def build(self) -> Node:
        doc = _build(self.source, self.copy)
        return Contents(doc) if self.toc and isinstance(doc, Stack) else doc


# ---------------------------------------------------------------- table of contents


class ContentsState(Model):
    """What the App keeps for a `Markdown(toc=True)`: the heading picked (`index`), how far the document is
    scrolled (`offset`) and a heading to scroll to when it is drawn next (`goto`: its line depends on the width)."""

    index: int = 0
    offset: int = 0
    goto: int | None = None

    hints = (("↑/↓", "heading"), ("enter", "go"), ("pgup/pgdn", "scroll"))

    def handles(self, msg: Any) -> bool:
        name = getattr(msg, "name", None)
        return isinstance(msg, Scroll) or name in TOC_STEPS or name in TOC_SCROLLS or name == "enter"

    def handle(self, msg: Any) -> ContentsState:
        if isinstance(msg, Scroll):
            return self.set(offset=max(0, self.offset + msg.delta * WHEEL_LINES))
        name = getattr(msg, "name", "")
        if name == "enter":
            return self.set(goto=self.index)
        if name in TOC_SCROLLS:
            return self.set(offset=clamp(self.offset + TOC_SCROLLS[name], 0, END))
        return self.set(index=max(0, self.index + TOC_STEPS.get(name, 0)))


@lru_cache(maxsize=MARKDOWN_CACHE)
def _headings(doc: Stack) -> tuple[tuple[int, int, str], ...]:
    """(position among the document's nodes, level, title) of each heading."""
    return tuple((i, c.level, c.plain) for i, c in enumerate(doc.children) if isinstance(c, _Heading))


class Contents(Widget):
    """The document of a `Markdown(toc=True)` with its headings in a list on the left."""

    __slots__ = ("doc", "headings")
    own_targets = True

    def __init__(self, doc: Stack, *, key: Hashable | None = None, **layout) -> None:
        super().__init__(None, state=ContentsState(), key=key, **layout)
        self.doc = doc
        self.headings = _headings(doc)

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self._clicked_row(msg.target) is not None
        return self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        row = self._clicked_row(msg.target) if isinstance(msg, Click) else None
        state = self.state.set(index=row, goto=row) if row is not None else self.state.handle(msg)
        return state.set(index=min(state.index, max(0, len(self.headings) - 1))), ()

    def _toc_width(self, width: int) -> int:
        widest = max((TOC_INDENT * (level - 1) + len(title) for _, level, title in self.headings), default=0)
        return min(TOC_WIDTH, width // TOC_SHARE, widest + 2) if self.headings else 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        side = self._toc_width(max_w)
        return max_w, max(len(self.headings), self.doc.measure(max_w - side - TOC_GAP)[1])

    def _line(self, heading: int, width: int) -> int:
        """The document's line where a heading is, at `width`."""
        at = self.headings[min(heading, len(self.headings) - 1)][0]
        return sum(c.measure(width)[1] for c in self.doc.children[:at]) + self.doc.gap * at

    def _render(self, buf: Buffer, rect: Rect) -> None:
        side = self._toc_width(rect.w)
        if side:
            self._render_list(buf, Rect(rect.x, rect.y, side, rect.h))
            for y in range(rect.y, rect.y + rect.h):
                buf.put(rect.x + side, y, "│", as_style("$border").cell, rect)
        x = rect.x + side + (TOC_GAP if side else 0)
        page = Rect(x, rect.y, rect.w - (x - rect.x), rect.h)
        Viewport(self.doc, self._offset(buf, page)).render(buf, page)

    def _offset(self, buf: Buffer, page: Rect) -> int:
        """The document's scroll: a heading picked is resolved to its line, and the offset kept within the end."""
        state = self.state
        width = page.w - 1  # the Viewport's scrollbar
        offset = self._line(state.goto, width) if state.goto is not None and self.headings else state.offset
        offset = min(offset, max(0, self.doc.measure(width)[1] - page.h))
        if buf.ctx is not None and (offset, None) != (state.offset, state.goto):
            buf.ctx.keep(self.focus_key, state.set(offset=offset, goto=None))
        return offset

    def _render_list(self, buf: Buffer, rect: Rect) -> None:
        index = self.state.index
        first = max(0, index - rect.h + 1)
        tag = self._tag()
        for row, (_, level, title) in enumerate(self.headings[first : first + rect.h]):
            i = first + row
            line = Rect(rect.x, rect.y + row, rect.w, 1)
            picked = "$bg on $primary" if self.focused else "bold $primary"
            look = picked if i == index else ("$fg" if level == 1 else "$muted")
            Text(" " + " " * (TOC_INDENT * (level - 1)) + title, style=look, wrap=False).render(buf, line)
            buf.regions.append(((tag, i), line))
