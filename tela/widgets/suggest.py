"""Autocomplete: um campo de texto com sugestões num dropdown flutuante.

    campo: Suggest = Suggest()                                   # no model
    m.set(campo=m.campo.handle(key, ITENS))                      # no update
    Autocomplete(m.campo, ITENS, placeholder="cabeçalho…")       # na view

`ITENS` são strings ou pares (texto, descrição). ↑/↓ escolhe, tab/enter aceita, esc fecha.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..core.state import Field, Model
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node, Text
from ..render.style import Style, StyleLike
from ..render.text import str_width
from .forms import Input
from .lists import Dropdown

Item = "str | tuple[str, str]"
MAX_ROWS = 6


def _pair(item) -> tuple[str, str]:
    return (item, "") if isinstance(item, str) else (item[0], item[1])


class Suggest(Model):
    """Estado do autocomplete: o texto, o item marcado e se o dropdown está aberto."""

    field: Field = Field()
    index: int = 0
    open: bool = True
    fuzzy: bool = False  # False: só o que começa com o texto; True: letras em ordem, em qualquer posição

    @property
    def value(self) -> str:
        return self.field.value

    def matches(self, items: Sequence) -> list[tuple[str, str]]:
        """Itens que casam com o texto digitado (nenhum se o campo está vazio ou já é um item exato)."""
        q = self.field.value.lower()
        if not q:
            return []
        pairs = [_pair(i) for i in items]
        if self.fuzzy:
            found = [p for p in pairs if _subsequence(q, p[0].lower())]
        else:
            found = [p for p in pairs if p[0].lower().startswith(q)]
        return [p for p in found if p[0].lower() != q]

    def showing(self, items: Sequence) -> list[tuple[str, str]]:
        return self.matches(items) if self.open else []

    def handles(self, key, items: Sequence) -> bool:
        if self.showing(items) and getattr(key, "name", None) in ("up", "down", "tab", "enter", "esc"):
            return True
        return self.field.handles(key)

    def handle(self, key, items: Sequence) -> Suggest:
        found = self.showing(items)
        if found:
            match getattr(key, "name", None):
                case "up":
                    return self.set(index=(self.index - 1) % len(found))
                case "down":
                    return self.set(index=(self.index + 1) % len(found))
                case "tab" | "enter":
                    return self.set(field=Field(found[min(self.index, len(found) - 1)][0]), index=0, open=False)
                case "esc":
                    return self.set(open=False)
        field = self.field.handle(key)
        changed = field.value != self.field.value
        return self.set(field=field, index=0 if changed else self.index, open=True if changed else self.open)

    def pick(self, items: Sequence, index: int) -> Suggest:
        """Aceita o item `index` do dropdown (para clique)."""
        found = self.matches(items)
        return self.set(field=Field(found[index][0]), index=0, open=False) if index < len(found) else self


def _subsequence(q: str, text: str) -> bool:
    pos = 0
    for ch in q:
        pos = text.find(ch, pos) + 1
        if not pos:
            return False
    return True


class _Suggestions(Node):
    """As linhas do dropdown: trecho casado em destaque, descrição à direita."""

    __slots__ = ("found", "index", "query", "target")

    def __init__(self, found, index: int, query: str, target) -> None:
        super().__init__()
        self.found, self.index, self.query, self.target = found, index, query, target

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, len(self.found)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        n = len(self.query)
        for row, (label, desc) in enumerate(self.found[: rect.h]):
            line = Rect(rect.x, rect.y + row, rect.w, 1)
            on = row == self.index
            base = Style(fg="$bg", bg="$primary", bold=True) if on else Style(bg="$surface")
            buf.fill(line, " ", base.cell)
            prefix = label[:n] if label.lower().startswith(self.query.lower()) else ""
            x = buf.put(line.x + 1, line.y, prefix, (base | Style(underline=True, bold=True)).cell, line)
            buf.put(x, line.y, label[len(prefix):], base.cell, line)
            if desc:
                dw = min(str_width(desc), max(0, rect.w - str_width(label) - 4))
                muted = base if on else base | Style(fg="$muted")
                buf.put(line.x + rect.w - dw - 1, line.y, desc[:dw], muted.cell,
                        line)
            if self.target is not None:
                buf.regions.append(((self.target, row), line))


class Autocomplete(Node):
    """Campo de texto com sugestões. O dropdown flutua por cima do que está abaixo (ou acima, se não couber)."""

    __slots__ = ("focused", "items", "max_rows", "placeholder", "state")

    def __init__(self, state: Suggest, items: Sequence, *, placeholder: str = "", focused: bool = True,
                 max_rows: int = MAX_ROWS, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.state = state
        self.items = items
        self.placeholder = placeholder
        self.focused = focused
        self.max_rows = max_rows

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        Input(self.state.field, placeholder=self.placeholder, focused=self.focused, style=self.style).render(buf, rect)
        found = self.state.showing(self.items) if self.focused else []
        if not found:
            return
        index = min(self.state.index, len(found) - 1)
        start = max(0, index - self.max_rows + 1)
        visible = found[start : start + self.max_rows]
        width = min(buf.w, max(rect.w, max(str_width(a) + str_width(b) for a, b in visible) + 6))
        menu = Dropdown(_Suggestions(visible, index - start, self.state.value, self.id), style=Text("").style)
        buf.float(menu, Rect(rect.x, rect.y + 1, width, len(visible)))
