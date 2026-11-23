"""Componentes de navegação: ListView, Table, Tabs, Tree, Select, Help e Toasts.

O estado (item selecionado, aba ativa, nós abertos) fica no seu model.
Com `id=...`, cada item vira alvo de clique: `Click(target=(id, índice))`.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from typing import Any

from ..core.drag import DRAGGED, DROP, DROP_BAR, DROP_MARKER, Drag, drop_bar_x, drop_index
from ..layout.stack import Row, Spacer
from ..render.buffer import Buffer
from ..render.node import Component, Node, Rect, Text
from ..render.style import Style, StyleLike, as_style
from ..render.text import str_width, truncate
from .charts import Spinner

SELECTED = Style(fg="$bg", bg="$primary", bold=True)
SELECT_MARKER = " ›"  # com um espaço antes, para não colar na borda do dropdown
WIDTH_SAMPLE = 500  # linhas medidas para decidir a largura das colunas
MAX_CELL_WIDTH = 40
WIDTH_CACHE = 16
ALIGNS = ("left", "right", "center")
# (id das linhas, quantidade, cabeçalhos) -> ((primeira, última linha), larguras).
# shortcut: trocar uma linha do meio de uma lista sem mudar o tamanho não refaz a medida;
# passe uma lista nova (ou tupla) quando os dados mudarem.
_WIDTHS: dict = {}
ItemRender = Callable[[Any], "str | Text"]


def _as_text(x: Any, render: ItemRender | None) -> Text:
    v = render(x) if render else x
    if isinstance(v, Text):
        return v
    return Text(v if isinstance(v, str) else str(v), wrap=False)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _scroll(selected: int, height: int) -> int:
    return max(0, selected - height + 1)


class ListView(Node):
    """Lista com item selecionado; rola sozinha para manter a seleção visível.

        ListView(todos, selected, render=lambda t: Text(t.title, style="strike $muted" if t.done else None))

    Com `drag=` (um `tela.drag.Drag`) e `id`, o item arrastado fica apagado e a linha sob o ponteiro
    ganha o marcador de inserção.
    """

    __slots__ = ("drag", "focused", "items", "marker", "render_item", "selected", "selected_style")
    own_targets = True

    def __init__(
        self,
        items: Sequence[Any],
        selected: int = 0,
        *,
        render: ItemRender | None = None,
        style: StyleLike = None,
        selected_style: StyleLike = SELECTED,
        marker: str = "›",
        focused: bool = True,
        drag: Drag | None = None,
        **layout,
    ) -> None:
        super().__init__(style, **layout)
        self.items = items
        self.selected = selected
        self.render_item = render
        self.selected_style = as_style(selected_style)
        self.marker = marker
        self.focused = focused
        self.drag = drag

    def _measure(self, max_w: int) -> tuple[int, int]:
        pad = str_width(self.marker) + 1
        widths = (_as_text(i, self.render_item).measure(max_w)[0] for i in self.items)
        return max(widths, default=0) + pad, len(self.items)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        offset = _scroll(self.selected, rect.h)
        pad = str_width(self.marker) + 1
        sel_style = self.selected_style if self.focused else Style(bg="$surface", bold=True)
        dragged, target = drop_index(self.drag, self.id)
        for r, idx in enumerate(range(offset, min(len(self.items), offset + rect.h))):
            line = Rect(rect.x, rect.y + r, rect.w, 1)
            if self.id is not None:
                buf.regions.append(((self.id, idx), line))
            t = Text(_as_text(self.items[idx], self.render_item), style=self.style, wrap=False)
            if idx == self.selected:
                buf.fill(line, " ", sel_style.cell)
                buf.put(line.x, line.y, self.marker, sel_style.cell, line)
                t._force = sel_style
            if idx == dragged:
                t._force = DRAGGED
            elif idx == target:
                buf.put(line.x, line.y, DROP_MARKER, DROP.cell, line)
                t._force = DROP
            t.render(buf, Rect(line.x + pad, line.y, max(0, rect.w - pad), 1))


class Table(Node):
    """Tabela com cabeçalho, linha selecionada, listras e indicador de ordenação.

    Ordene as linhas no seu model; `sorted_by=(coluna, decrescente)` só desenha a seta.
    `align` dá o alinhamento de cada coluna: "left", "right" ou "center".

        Table.from_records([{"nome": "ana", "idade": 31}])     # dicts ou dataclasses; números à direita
        Table.from_csv(Path("dados.csv"), zebra=True)          # ou o texto do CSV
    """

    __slots__ = ("align", "columns", "gap", "header_style", "rows", "selected", "selected_style", "sorted_by", "zebra")

    def __init__(
        self,
        columns: Sequence[str],
        rows: Sequence[Sequence[str]],
        selected: int | None = None,
        *,
        style: StyleLike = None,
        header_style: StyleLike = "bold $primary",
        selected_style: StyleLike = SELECTED,
        gap: int = 2,
        zebra: bool = False,
        sorted_by: tuple[int, bool] | None = None,
        align: Sequence[str] | None = None,
        **layout,
    ) -> None:
        super().__init__(style, **layout)
        if align is not None and (len(align) != len(columns) or any(a not in ALIGNS for a in align)):
            raise ValueError(f"Table: align precisa de um valor por coluna, entre {ALIGNS} (recebi {align!r})")
        self.align = align
        self.columns = columns
        self.rows = rows
        self.selected = selected
        self.header_style = as_style(header_style)
        self.selected_style = as_style(selected_style)
        self.gap = gap
        self.zebra = zebra
        self.sorted_by = sorted_by

    @classmethod
    def from_records(cls, records: Sequence[Any], columns: Sequence[str] | None = None, **kwargs) -> Table:
        """Tabela de dicts ou dataclasses. As colunas vêm do primeiro registro (ou de `columns`);
        colunas só de números ficam alinhadas à direita, a não ser que `align` diga outra coisa."""
        dicts = [asdict(r) if is_dataclass(r) and not isinstance(r, type) else r for r in records]
        if any(not isinstance(r, Mapping) for r in dicts):
            raise TypeError("Table.from_records: cada registro precisa ser um dict ou uma dataclass")
        names = list(columns) if columns is not None else list(dicts[0]) if dicts else []
        if "align" not in kwargs and dicts:
            kwargs["align"] = ["right" if all(_is_number(r.get(c)) for r in dicts) else "left" for c in names]
        rows = tuple(tuple("" if r.get(c) is None else str(r.get(c)) for c in names) for r in dicts)
        return cls(names, rows, **kwargs)

    @classmethod
    def from_csv(cls, source: str | Path, *, delimiter: str = ",", **kwargs) -> Table:
        """Tabela de um CSV (um `Path` ou o texto). A primeira linha é o cabeçalho."""
        text = source.read_text(encoding="utf-8") if isinstance(source, Path) else source
        lines = [line for line in csv.reader(io.StringIO(text), delimiter=delimiter) if line]
        if not lines:
            raise ValueError("Table.from_csv: o CSV está vazio")
        return cls(lines[0], tuple(tuple(line) for line in lines[1:]), **kwargs)

    def _headers(self) -> list[str]:
        out = list(self.columns)
        if self.sorted_by is not None:
            c, desc = self.sorted_by
            out[c] = f"{out[c]} {'▼' if desc else '▲'}"
        return out

    def _widths(self) -> list[int]:
        """Largura de cada coluna, medida numa amostra das linhas e guardada enquanto os dados não mudam."""
        rows, headers = self.rows, tuple(self._headers())
        key = (id(rows), len(rows), headers)
        ends = (rows[0], rows[-1]) if rows else ()
        hit = _WIDTHS.get(key)
        if hit is not None and all(a is b for a, b in zip(hit[0], ends, strict=True)):
            return hit[1]
        widths = [str_width(c) for c in headers]
        for r in rows[:WIDTH_SAMPLE]:
            for i, cell in enumerate(r):
                widths[i] = max(widths[i], min(MAX_CELL_WIDTH, str_width(cell)))
        if len(_WIDTHS) >= WIDTH_CACHE:
            _WIDTHS.clear()
        _WIDTHS[key] = (ends, widths)
        return widths

    def _measure(self, max_w: int) -> tuple[int, int]:
        ws = self._widths()
        return sum(ws) + self.gap * (len(ws) - 1), len(self.rows) + 2

    def _line(self, buf: Buffer, y: int, rect: Rect, cells: Sequence[str], widths: list[int], cs) -> None:
        line = Rect(rect.x, y, rect.w, 1)
        x = rect.x
        for i, (cell, w) in enumerate(zip(cells, widths, strict=False)):  # linha com menos células é aceita
            text = truncate(cell, w)
            free = w - str_width(text)
            how = self.align[i] if self.align else "left"
            buf.put(x + (free if how == "right" else free // 2 if how == "center" else 0), y, text, cs, line)
            x += w + self.gap

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if rect.h < 3:
            return
        widths = self._widths()
        header = self._headers()
        self._line(buf, rect.y, rect, header, widths, (self.style | self.header_style).cell)
        if self.id is not None:
            x = rect.x
            for i, w in enumerate(widths):
                buf.regions.append(((self.id, "header", i), Rect(x, rect.y, w, 1)))
                x += w + self.gap
        buf.put(rect.x, rect.y + 1, "─" * rect.w, (self.style | Style(fg="$border")).cell, rect)
        body_h = rect.h - 2
        offset = _scroll(self.selected or 0, body_h)
        base, stripe = self.style.cell, (self.style | Style(bg="$surface")).cell
        for r, idx in enumerate(range(offset, min(len(self.rows), offset + body_h))):
            y = rect.y + 2 + r
            line = Rect(rect.x, y, rect.w, 1)
            cs = base
            if idx == self.selected:
                cs = (self.style | self.selected_style).cell
            elif self.zebra and idx % 2:
                cs = stripe
            if cs is not base:
                buf.fill(line, " ", cs)
            if self.id is not None:
                buf.regions.append(((self.id, idx), line))
            self._line(buf, y, rect, self.rows[idx], widths, cs)


class Tabs(Node):
    """Abas com sublinhado na ativa. Ocupa 2 linhas. Com `drag=` e `id`, a aba arrastada fica apagada
    e uma barra mostra onde ela vai cair (reordene com `tela.drag.reorder`)."""

    __slots__ = ("active", "drag", "labels")

    def __init__(self, labels: Sequence[str], active: int = 0, *, style: StyleLike = None,
                 drag: Drag | None = None, **layout) -> None:
        super().__init__(style, **layout)
        self.labels = labels
        self.active = active
        self.drag = drag

    def _measure(self, max_w: int) -> tuple[int, int]:
        return sum(str_width(lbl) + 2 for lbl in self.labels) + len(self.labels) - 1, 2

    def _render(self, buf: Buffer, rect: Rect) -> None:
        on = (self.style | Style(fg="$primary", bold=True)).cell
        off = (self.style | Style(fg="$muted")).cell
        line = (self.style | Style(fg="$border")).cell
        if rect.h > 1:
            buf.put(rect.x, rect.y + 1, "─" * rect.w, line, rect)
        x = rect.x
        dragged, target = drop_index(self.drag, self.id)
        for i, label in enumerate(self.labels):
            w = str_width(label) + 2
            active = i == self.active
            buf.put(x, rect.y, f" {label} ", (self.style | DRAGGED).cell if i == dragged else on if active else off,
                    rect)
            if i == target and i != dragged:
                buf.put(drop_bar_x(x, x + w, dragged, i), rect.y, DROP_BAR, DROP.cell, rect)
            if rect.h > 1 and active:
                buf.put(x, rect.y + 1, "━" * w, on, rect)
            if self.id is not None:
                buf.regions.append(((self.id, i), Rect(x, rect.y, w, min(2, rect.h))))
            x += w + 1


@dataclass(frozen=True)
class TreeNode:
    """Item de árvore. `key` identifica o nó em `expanded` (padrão: o label)."""

    label: str | Text
    children: tuple[TreeNode, ...] = ()
    key: Hashable | None = None
    data: Any = field(default=None, compare=False)

    @property
    def id(self) -> Hashable:
        return self.key if self.key is not None else self.label


@dataclass(frozen=True, slots=True)
class TreeRow:
    node: TreeNode
    depth: int
    prefix: str


def flatten_tree(roots: Sequence[TreeNode], expanded: frozenset | set = frozenset()) -> list[TreeRow]:
    """Linhas visíveis da árvore, na ordem. Use o tamanho para navegar com ↑/↓."""
    out: list[TreeRow] = []

    def walk(nodes: Sequence[TreeNode], depth: int, guides: str) -> None:
        for i, n in enumerate(nodes):
            last = i == len(nodes) - 1
            branch = "" if depth == 0 else ("└─ " if last else "├─ ")
            out.append(TreeRow(n, depth, guides + branch))
            if n.children and n.id in expanded:
                walk(n.children, depth + 1, guides + ("" if depth == 0 else ("   " if last else "│  ")))

    walk(roots, 0, "")
    return out


class Tree(Node):
    """Árvore com nós abrindo/fechando. `expanded` é um conjunto de `TreeNode.id`."""

    __slots__ = ("expanded", "focused", "roots", "selected")
    own_targets = True

    def __init__(self, roots: Sequence[TreeNode], selected: int = 0, expanded: frozenset | set = frozenset(),
                 *, focused: bool = True, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.roots = roots
        self.selected = selected
        self.expanded = expanded
        self.focused = focused

    def _items(self) -> list[Text]:
        out = []
        for r in flatten_tree(self.roots, self.expanded):
            n = r.node
            icon = ("▾ " if n.id in self.expanded else "▸ ") if n.children else "  "
            out.append(Text((r.prefix, "$border"), (icon, "$primary"), n.label, wrap=False))
        return out

    def _list(self) -> ListView:
        return ListView(self._items(), self.selected, style=self.style, marker=" ", focused=self.focused, id=self.id)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._list().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._list().render(buf, rect)


class Select(Node):
    """Caixa de seleção. Fechada mostra o valor; aberta (`open=True`) lista as opções num
    dropdown flutuante, por cima do que estiver abaixo (não empurra o layout)."""

    __slots__ = ("focused", "highlighted", "open", "options", "selected")
    own_targets = True

    def __init__(self, options: Sequence[str], selected: int = 0, *, open: bool = False, focused: bool = False,
                 highlighted: int | None = None, style: StyleLike = None, **layout) -> None:
        super().__init__(style, **layout)
        self.options = options
        self.selected = selected
        self.open = open
        self.focused = focused
        self.highlighted = selected if highlighted is None else highlighted

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max((str_width(o) for o in self.options), default=0) + 4, 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        head = Rect(rect.x, rect.y, rect.w, 1)
        if self.id is not None:
            buf.regions.append((self.id, head))
        style = self.style | Style(bg="$surface")
        if self.focused:
            style = style | Style(fg="$primary", bold=True)
        buf.fill(head, " ", style.cell)
        value = self.options[self.selected] if self.options else ""
        buf.put(rect.x + 1, rect.y, truncate(value, rect.w - 4), style.cell, head)
        buf.put(rect.x + rect.w - 2, rect.y, "▴" if self.open else "▾", style.cell, head)
        if self.open and self.options:
            options = ListView(self.options, self.highlighted, style=Style(bg="$surface"), marker=SELECT_MARKER,
                               id=self.id)
            menu = Dropdown(options)
            buf.float(menu, Rect(rect.x, rect.y + 1, rect.w, len(self.options)))


class Dropdown(Node):
    """Fundo de um menu flutuante: preenche a área, desenha o conteúdo por cima e a sombra
    (uma coluna à direita e uma linha abaixo; `shadow=False` tira)."""

    __slots__ = ("child", "shadow")

    def __init__(self, child: Node, style: StyleLike = "$fg on $surface", *, shadow: bool = True,
                 **layout) -> None:
        super().__init__(style, **layout)
        self.child = child
        self.shadow = shadow

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self.child.measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if self.shadow:
            buf.shadow(rect)
        buf.fill(rect, " ", self.style.cell)
        self.child.render(buf, rect)


class Help(Node):
    """Linha de atalhos: "↑/k sobe · q sai". Aceita um Update ou pares (tecla, descrição).

    Com `wrap=False` fica numa linha só e mostra apenas os atalhos que cabem inteiros.
    """

    __slots__ = ("pairs", "wrap")

    def __init__(self, source, *, style: StyleLike = None, wrap: bool = True, **layout) -> None:
        super().__init__(style, **layout)
        self.pairs = source.bindings() if callable(getattr(source, "bindings", None)) else list(source)
        self.wrap = wrap

    def _text(self, max_w: int | None = None) -> Text:
        parts: list = []
        used = 0
        for i, (k, desc) in enumerate(self.pairs):
            sep = " · " if i else ""
            size = str_width(f"{sep}{k} {desc}")
            if max_w is not None and used + size > max_w:
                break
            if sep:
                parts.append((sep, "$border"))
            parts += [(k, "bold $primary"), (f" {desc}", "$muted")]
            used += size
        return Text(*parts, style=self.style, wrap=max_w is None)

    def _fit(self, w: int) -> Text:
        return self._text(None if self.wrap else w)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._fit(max_w).measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._fit(rect.w).render(buf, rect)


@dataclass(frozen=True)
class Toast:
    message: str
    kind: str = "info"  # info, success, warning, error
    title: str | None = None
    id: int = 0


_TOAST_COLORS = {"info": "$primary", "success": "$success", "warning": "$warning", "error": "$error"}


class Toasts(Node):
    """Pilha de notificações. Coloque com `Overlay(Toasts(...), align="right", valign="bottom")`."""

    __slots__ = ("items", "toast_width")

    def __init__(self, items: Sequence[Toast], *, width: int = 40, **layout) -> None:
        super().__init__(**layout)
        self.items = items
        self.toast_width = width

    def _texts(self, w: int) -> list[Text]:
        out = []
        for t in self.items:
            color = _TOAST_COLORS.get(t.kind, "$primary")
            parts = [(f"{t.title}\n", f"bold {color}")] if t.title else []
            out.append(Text(*parts, t.message, style=Style(bg="$surface", fg="$fg")))
        return out

    def _measure(self, max_w: int) -> tuple[int, int]:
        w = min(self.toast_width, max_w)
        hs = [t.measure(w - 3)[1] + 2 for t in self._texts(w)]
        return w, sum(hs) + max(0, len(hs) - 1)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        y = rect.y
        for toast, t in zip(self.items, self._texts(rect.w), strict=True):
            h = t.measure(rect.w - 3)[1] + 2
            area = Rect(rect.x, y, rect.w, min(h, rect.y + rect.h - y))
            buf.fill(area, " ", Style(bg="$surface").cell)
            bar = Style(fg=_TOAST_COLORS.get(toast.kind, "$primary"), bg="$surface").cell
            for yy in range(area.y, area.y + area.h):
                buf.put(area.x, yy, "▌", bar, area)
            t.render(buf, area.inset(1, 1, 1, 2))
            y += h + 1


class Header(Component):
    """Cabeçalho padrão: [spinner] título · subtítulo ............ direita."""

    __slots__ = ("right", "spinner_frame", "subtitle", "title")

    def __init__(self, title: str, subtitle: str | None = None, *, right: Any = None,
                 spinner_frame: int | None = None, **layout) -> None:
        super().__init__(**layout)
        self.title = title
        self.subtitle = subtitle
        self.right = right
        self.spinner_frame = spinner_frame

    def build(self) -> Node:
        parts: list = []
        if self.spinner_frame is not None:
            parts += [Spinner(self.spinner_frame), Text(" ")]
        parts.append(Text((self.title, "bold $primary"), (f" · {self.subtitle}" if self.subtitle else "", "$muted"),
                          wrap=False))
        parts.append(Spacer())
        if self.right is not None:
            right = self.right
            parts.append(right if isinstance(right, Node) else Text(str(right), style="$muted", wrap=False))
        return Row(*parts)


class Footer(Component):
    """Rodapé padrão: atalhos à esquerda (só os que cabem) e informações à direita.

    `keys` pode ser um Update ou pares (tecla, descrição). Com Update, passe `model`
    para mostrar só os atalhos ativos naquele estado.
    """

    __slots__ = ("gap", "keys", "model", "right")

    def __init__(self, keys, *right: Any, model: Any = None, gap: int = 2, **layout) -> None:
        super().__init__(**layout)
        self.keys = keys
        self.right = right
        self.model = model
        self.gap = gap

    def _pairs(self) -> list[tuple[str, str]]:
        keys = self.keys
        if callable(getattr(keys, "bindings", None)):  # Update
            return keys.bindings(self.model)
        return list(keys)

    def build(self) -> Node:
        extras = [r if isinstance(r, Node) else Text(str(r), style="$muted", wrap=False) for r in self.right if r]
        return Row(Help(self._pairs(), wrap=False, grow=1), *extras, gap=self.gap)
