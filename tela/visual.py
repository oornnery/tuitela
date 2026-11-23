"""Widgets visuais inspirados no Ratatui, Bubble Tea e OpenTUI.

LineChart (braille), BigText (fonte em blocos), Paginator, Calendar e Diff.
"""

from __future__ import annotations

import calendar
import difflib
import json
from collections.abc import Sequence
from datetime import date
from typing import Any

from .anim import blend, gradient
from .buffer import Buffer
from .node import Component, Node, Rect, Text
from .style import Style, StyleLike, as_style
from .text import str_width
from .widgets import Tree, TreeNode

# ---------------------------------------------------------------- braille

# bit de cada ponto num caractere braille (coluna, linha) -> deslocamento a partir de U+2800
_DOTS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))


class BrailleCanvas:
    """Grade de pontos com resolução 2x4 por célula."""

    def __init__(self, cols: int, rows: int) -> None:
        self.cols, self.rows = cols, rows
        self.w, self.h = cols * 2, rows * 4
        self.cells = [[0] * cols for _ in range(rows)]

    def set(self, x: int, y: int) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.cells[y // 4][x // 2] |= _DOTS[y % 4][x % 2]

    def line(self, x0: int, y0: int, x1: int, y1: int) -> None:
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self.set(x0, y0)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def rows_text(self) -> list[str]:
        return ["".join(chr(0x2800 + c) for c in r) for r in self.cells]


class LineChart(Node):
    """Gráfico de linhas com pontos braille. Várias séries, cada uma com sua cor.

        LineChart([cpu, memoria], colors=("$primary", "$secondary"), labels=True)
    """

    __slots__ = ("colors", "labels", "maximum", "minimum", "series")

    def __init__(self, series: Sequence[Sequence[float]], *, colors: Sequence[StyleLike] = ("$primary",),
                 minimum: float | None = None, maximum: float | None = None, labels: bool = True,
                 **layout) -> None:
        super().__init__(**layout)
        self.series = [list(s) for s in series]
        self.colors = colors
        self.minimum = minimum
        self.maximum = maximum
        self.labels = labels

    def _range(self) -> tuple[float, float]:
        values = [v for s in self.series for v in s]
        lo = self.minimum if self.minimum is not None else min(values, default=0)
        hi = self.maximum if self.maximum is not None else max(values, default=1)
        return lo, hi if hi > lo else lo + 1

    def _label_w(self) -> int:
        lo, hi = self._range()
        return max(len(f"{lo:g}"), len(f"{hi:g}")) + 1 if self.labels else 0

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 8

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lo, hi = self._range()
        lw = self._label_w()
        cols = max(1, rect.w - lw)
        if self.labels:
            muted = Style(fg="$muted").cell
            buf.put(rect.x, rect.y, f"{hi:g}".rjust(lw - 1), muted, rect)
            buf.put(rect.x, rect.y + rect.h - 1, f"{lo:g}".rjust(lw - 1), muted, rect)
        for i, s in enumerate(self.series):
            if len(s) < 2:
                continue
            canvas = BrailleCanvas(cols, rect.h)
            pts = [(round(j * (canvas.w - 1) / (len(s) - 1)),
                    round((1 - (v - lo) / (hi - lo)) * (canvas.h - 1))) for j, v in enumerate(s)]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                canvas.line(x0, y0, x1, y1)
            cell = as_style(self.colors[i % len(self.colors)]).cell
            for r, line in enumerate(canvas.rows_text()):
                for c, ch in enumerate(line):
                    if ch != "⠀":  # célula vazia não apaga a série anterior
                        buf.put(rect.x + lw + c, rect.y + r, ch, cell, rect)


# ---------------------------------------------------------------- texto grande

_FONT = {
    "0": ("███", "█ █", "█ █", "█ █", "███"), "1": (" █ ", "██ ", " █ ", " █ ", "███"),
    "2": ("███", "  █", "███", "█  ", "███"), "3": ("███", "  █", " ██", "  █", "███"),
    "4": ("█ █", "█ █", "███", "  █", "  █"), "5": ("███", "█  ", "███", "  █", "███"),
    "6": ("███", "█  ", "███", "█ █", "███"), "7": ("███", "  █", " █ ", " █ ", " █ "),
    "8": ("███", "█ █", "███", "█ █", "███"), "9": ("███", "█ █", "███", "  █", "███"),
    ":": ("   ", " █ ", "   ", " █ ", "   "), ".": ("   ", "   ", "   ", "   ", " █ "),
    "-": ("   ", "   ", "███", "   ", "   "), "%": ("█ █", "  █", " █ ", "█  ", "█ █"),
    " ": ("   ", "   ", "   ", "   ", "   "), "A": (" █ ", "█ █", "███", "█ █", "█ █"),
    "B": ("██ ", "█ █", "██ ", "█ █", "██ "), "C": ("███", "█  ", "█  ", "█  ", "███"),
    "D": ("██ ", "█ █", "█ █", "█ █", "██ "), "E": ("███", "█  ", "██ ", "█  ", "███"),
    "F": ("███", "█  ", "██ ", "█  ", "█  "), "G": ("███", "█  ", "█ █", "█ █", "███"),
    "H": ("█ █", "█ █", "███", "█ █", "█ █"), "I": ("███", " █ ", " █ ", " █ ", "███"),
    "K": ("█ █", "██ ", "█  ", "██ ", "█ █"), "L": ("█  ", "█  ", "█  ", "█  ", "███"),
    "M": ("█ █", "███", "█ █", "█ █", "█ █"), "N": ("██ ", "█ █", "█ █", "█ █", "█ █"),
    "O": ("███", "█ █", "█ █", "█ █", "███"), "P": ("███", "█ █", "███", "█  ", "█  "),
    "R": ("██ ", "█ █", "██ ", "█ █", "█ █"), "S": ("███", "█  ", "███", "  █", "███"),
    "T": ("███", " █ ", " █ ", " █ ", " █ "), "U": ("█ █", "█ █", "█ █", "█ █", "███"),
    "V": ("█ █", "█ █", "█ █", "█ █", " █ "), "X": ("█ █", "█ █", " █ ", "█ █", "█ █"),
    "Y": ("█ █", "█ █", " █ ", " █ ", " █ "), "Z": ("███", "  █", " █ ", "█  ", "███"),
}
BIG_HEIGHT = 5
SHIMMER_WIDTH = 4  # meia largura do brilho, em caracteres


class BigText(Node):
    """Texto grande em blocos (números, letras sem acento, : . - %). Com `colors`, gradiente por coluna."""

    __slots__ = ("colors", "text")

    def __init__(self, text: str, *, style: StyleLike = "$primary", colors: Sequence[str] | None = None,
                 **layout) -> None:
        super().__init__(style, **layout)
        self.text = text.upper()
        self.colors = colors

    def _lines(self) -> list[str]:
        glyphs = [_FONT.get(ch, _FONT[" "]) for ch in self.text]
        return [" ".join(g[r] for g in glyphs) for r in range(BIG_HEIGHT)]

    def _measure(self, max_w: int) -> tuple[int, int]:
        return str_width(self._lines()[0]) if self.text else 0, BIG_HEIGHT

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lines = self._lines()
        width = len(lines[0]) if lines else 0
        colors = gradient(self.colors, width) if self.colors else None
        for r, line in enumerate(lines[: rect.h]):
            if colors is None:
                buf.put(rect.x, rect.y + r, line, self.style.cell, rect)
                continue
            for c, ch in enumerate(line):
                if ch != " ":
                    buf.put(rect.x + c, rect.y + r, ch, Style(fg=colors[c]).cell, rect)


# ---------------------------------------------------------------- paginador, calendário, diff


class Paginator(Node):
    """Indicador de página: "● ○ ○" (kind="dots") ou "2/5" (kind="numbers")."""

    __slots__ = ("kind", "page", "total")

    def __init__(self, page: int, total: int, *, kind: str = "dots", **layout) -> None:
        super().__init__(**layout)
        self.page, self.total, self.kind = page, total, kind

    def _text(self) -> Text:
        if self.kind == "numbers":
            return Text((f"{self.page + 1}", "bold $primary"), (f"/{self.total}", "$muted"))
        return Text(*((("●" if i == self.page else "○") + (" " if i < self.total - 1 else ""),
                       "$primary" if i == self.page else "$muted") for i in range(self.total)))

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._text().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._text().render(buf, rect)


MONTHS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro")
WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


class Calendar(Node):
    """Mês em grade. `selected` é marcado; `today` fica sublinhado. Cada dia é alvo de clique: (id, dia)."""

    __slots__ = ("month", "selected", "today", "year")

    def __init__(self, year: int, month: int, *, selected: int | None = None, today: date | None = None,
                 **layout) -> None:
        super().__init__(**layout)
        self.year, self.month, self.selected = year, month, selected
        self.today = today or date.today()

    def _measure(self, max_w: int) -> tuple[int, int]:
        return 4 * 7, 2 + len(calendar.monthcalendar(self.year, self.month))

    def _render(self, buf: Buffer, rect: Rect) -> None:
        title = f"{MONTHS[self.month - 1]} {self.year}"
        buf.put(rect.x + max(0, (28 - len(title)) // 2), rect.y, title, Style(bold=True).cell, rect)
        muted = Style(fg="$muted").cell
        for i, d in enumerate(WEEKDAYS):
            buf.put(rect.x + i * 4, rect.y + 1, d, muted, rect)
        for r, week in enumerate(calendar.monthcalendar(self.year, self.month)):
            y = rect.y + 2 + r
            for c, day in enumerate(week):
                if not day:
                    continue
                x = rect.x + c * 4
                st = Style(fg="$muted") if c >= 5 else Style()
                if (self.year, self.month, day) == (self.today.year, self.today.month, self.today.day):
                    st = st | Style(underline=True, fg="$primary")
                if day == self.selected:
                    st = Style(fg="$bg", bg="$primary", bold=True)
                buf.put(x, y, f"{day:>3}", st.cell, rect)
                if self.id is not None:
                    buf.regions.append(((self.id, day), Rect(x, y, 3, 1)))


class Diff(Node):
    """Diferença entre dois textos, linha a linha (+ verde, - vermelho)."""

    __slots__ = ("lines",)

    def __init__(self, old: str, new: str, *, context: int = 3, **layout) -> None:
        super().__init__(**layout)
        diff = difflib.unified_diff(old.splitlines(), new.splitlines(), "antes", "depois", n=context, lineterm="")
        self.lines = list(diff)[2:]  # sem o cabeçalho ---/+++

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max((str_width(line) for line in self.lines), default=0), len(self.lines)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        for i, line in enumerate(self.lines[: rect.h]):
            if line.startswith("@@"):
                st = Style(fg="$secondary")
            elif line.startswith("+"):
                st = Style(fg="$success", bg=None)
            elif line.startswith("-"):
                st = Style(fg="$error")
            else:
                st = Style(fg="$muted")
            buf.put(rect.x, rect.y + i, line, st.cell, rect)


# ---------------------------------------------------------------- JSON e brilho


def json_tree(data: Any, path: str = "$") -> tuple[TreeNode, ...]:
    """Nós de árvore para um valor JSON. A chave de cada nó é o caminho ("$.users[0].name")."""

    def scalar(value: Any) -> tuple[str, str]:
        if isinstance(value, str):
            return json.dumps(value, ensure_ascii=False), "$success"
        if isinstance(value, bool) or value is None:
            return json.dumps(value), "$secondary"
        return json.dumps(value), "$warning"

    def node(label: str, value: Any, where: str) -> TreeNode:
        key = (label, "$primary") if label else ("", None)
        if isinstance(value, dict):
            kids = tuple(node(str(k), v, f"{where}.{k}") for k, v in value.items())
            return TreeNode(Text(key, (f" {{{len(value)}}}", "$muted")), kids, key=where)
        if isinstance(value, list):
            kids = tuple(node(f"[{i}]", v, f"{where}[{i}]") for i, v in enumerate(value))
            return TreeNode(Text(key, (f" [{len(value)}]", "$muted")), kids, key=where)
        text, color = scalar(value)
        return TreeNode(Text(key, (": " if label else "", "$muted"), (text, color)), key=where)

    root = node("", data, path)
    return root.children if root.children else (root,)


class JsonView(Component):
    """Árvore de um valor JSON, com chaves e valores coloridos. Navegue com `flatten_tree(json_tree(dados), abertos)`."""

    __slots__ = ("data", "expanded", "focused", "selected", "tree_id")

    def __init__(self, data: Any, selected: int = 0, expanded: frozenset | set = frozenset(), *,
                 focused: bool = True, **layout) -> None:
        tree_id = layout.pop("id", None)
        super().__init__(**layout)
        self.data, self.selected, self.expanded, self.focused = data, selected, expanded, focused
        self.tree_id = tree_id

    def build(self) -> Node:
        return Tree(json_tree(self.data), self.selected, self.expanded, focused=self.focused, id=self.tree_id)


class Shimmer(Node):
    """Texto com um brilho que passa por ele (bom para "carregando…"). Passe um contador que cresce."""

    __slots__ = ("base", "frame", "glow", "text")

    def __init__(self, text: str, frame: int, *, base: str = "$muted", glow: str = "$fg", **layout) -> None:
        super().__init__(**layout)
        self.text, self.frame, self.base, self.glow = text, frame, base, glow

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, str_width(self.text)), 1

    def _render(self, buf: Buffer, rect: Rect) -> None:
        span = len(self.text) + SHIMMER_WIDTH * 2
        center = self.frame % span - SHIMMER_WIDTH
        for i, ch in enumerate(self.text[: rect.w]):
            near = max(0.0, 1 - abs(i - center) / SHIMMER_WIDTH)
            buf.put(rect.x + i, rect.y, ch, Style(fg=blend(self.base, self.glow, near)).cell, rect)
