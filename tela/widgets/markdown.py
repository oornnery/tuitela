"""Markdown básico: títulos, parágrafos, listas, citações, código, régua e estilos inline.

Inline: **negrito**, *itálico* ou _itálico_, `código`, ~~riscado~~ e [texto](url).
Links http, https e mailto viram links clicáveis (OSC 8); outros esquemas ficam só como texto.
"""

from __future__ import annotations

import re
from functools import lru_cache

from ..layout.box import Box, Rule
from ..layout.stack import col, row
from ..render.buffer import Buffer
from ..render.node import Node, Rect, Text
from ..render.style import Style, StyleLike, as_style, safe_link
from ..render.syntax import Code

_INLINE = re.compile(
    r"\*\*(?P<b>.+?)\*\*|~~(?P<s>.+?)~~|`(?P<c>[^`]+)`|\[(?P<lt>[^\]]+)\]\((?P<lu>(?:[^()]|\([^()]*\))+)\)"
    r"|(?<![\w*])\*(?P<i>[^*\s][^*]*?)\*|(?<!\w)_(?P<i2>[^_\s][^_]*?)_(?!\w)"
)
_STYLES = {"b": "bold", "s": "strike $muted", "c": "$warning on $surface", "lt": "underline $primary",
           "i": "italic", "i2": "italic"}
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_HEADING_STYLES = {1: "bold $primary", 2: "bold $secondary", 3: "bold $fg"}


def inline(source: str, style: StyleLike = None) -> Text:
    """Text com os estilos inline do markdown aplicados."""
    parts: list = []
    pos = 0
    for m in _INLINE.finditer(source):
        if m.start() > pos:
            parts.append(source[pos : m.start()])
        kind = m.lastgroup if m.lastgroup != "lu" else "lt"
        body = m.group("lt") if kind == "lt" else m.group(kind)
        if kind == "c":
            body = f" {body} "
        span_style = as_style(_STYLES[kind])
        url = safe_link(m.group("lu")) if kind == "lt" else None
        parts.append((body, span_style | Style(link=url) if url else span_style))
        pos = m.end()
    parts.append(source[pos:])
    return Text(*parts, style=style)


def _blocks(source: str) -> list[Node]:
    out: list[Node] = []
    items: set[int] = set()  # posições de itens de lista (ficam sem linha em branco entre si)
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
            block = Code("\n".join(code), lang, line_numbers=False, style="$fg")
            out.append(Box(block, style="on $surface", padding=(0, 1)))
        elif not stripped:
            flush()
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
    """Uma linha em branco entre blocos, exceto entre itens de lista seguidos e antes de régua de título."""
    out: list[Node] = []
    for i, n in enumerate(nodes):
        if i and not (i in items and i - 1 in items) and not isinstance(n, Rule):
            out.append(Text(""))
        out.append(n)
    return out


@lru_cache(maxsize=64)
def _build(source: str) -> Node:
    return col(*_blocks(source))


class Markdown(Node):
    """Renderiza markdown. Para textos longos, coloque dentro de um Viewport."""

    __slots__ = ("source",)

    def __init__(self, source: str, **layout) -> None:
        super().__init__(**layout)
        self.source = source

    def _measure(self, max_w: int) -> tuple[int, int]:
        return _build(self.source).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        _build(self.source).render(buf, rect)
