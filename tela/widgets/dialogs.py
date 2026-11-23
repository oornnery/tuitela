"""Diálogos de seleção: arquivo (árvore de pastas), data (calendário) e cor (grade de amostras).

    return m, pick_file(".", tag="abrir")            # depois chega Picked("abrir", Path) ou Cancelled("abrir")
                                                     # (arquivo arrastado para o terminal é escolhido na hora)
    return m, pick_date(tag="vencimento")            # Picked("vencimento", date)
    return m, pick_color("#7aa2f7", tag="cor")       # Picked("cor", "#rrggbb")
"""

from __future__ import annotations

import colorsys
import os
import re
from collections.abc import Hashable
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

from ..core.drag import dropped_paths
from ..core.effects import Cancelled, OpenDialog, Picked, fuzzy
from ..core.keys import Click, Key, Paste, Scroll
from ..core.state import Field, clamp
from ..layout.overlay import Modal
from ..layout.stack import row
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node, Text
from ..render.style import Style
from ..render.theme import current_theme
from .controls import Breadcrumbs
from .forms import Input
from .lists import Help, ListView
from .visual import Calendar, DateState

# ---------------------------------------------------------------- arquivo

MAX_ENTRIES = 500  # entradas listadas por pasta (pastas enormes ficam cortadas)
FILE_ROWS = 12
PAGE = 10
INDENT = 2
FILE_DIALOG_WIDTH = 72
MAX_CRUMBS = 4  # partes do caminho mostradas (as últimas)

Entry = tuple[Path, bool]  # (caminho, é pasta)


def list_entries(path: Path, *, show_hidden: bool = False, only_dirs: bool = False) -> tuple[Entry, ...]:
    """Conteúdo de uma pasta: pastas primeiro, depois arquivos, em ordem alfabética.
    Pasta ilegível devolve (); links simbólicos não são seguidos (não viram pasta)."""
    found: list[Entry] = []
    try:
        with os.scandir(path) as it:
            for entry in it:
                if not show_hidden and entry.name.startswith("."):
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                if is_dir or not only_dirs:
                    found.append((Path(entry.path), is_dir))
    except OSError:
        return ()
    found.sort(key=lambda e: (not e[1], e[0].name.lower()))
    return tuple(found[:MAX_ENTRIES])


@dataclass(frozen=True)
class FileRow:
    path: Path
    is_dir: bool
    depth: int


@dataclass(frozen=True)
class FileDialog:
    root: Path
    tag: Hashable
    show_hidden: bool
    only_dirs: bool
    listings: tuple[tuple[Path, tuple[Entry, ...]], ...] = ()  # só das pastas já abertas
    expanded: frozenset = frozenset()
    field: Field = Field()
    sel: int = 0

    def _list(self, path: Path) -> tuple[Entry, ...]:
        return dict(self.listings).get(path) or ()

    def _with_listing(self, path: Path) -> FileDialog:
        if path in dict(self.listings):
            return self
        entries = list_entries(path, show_hidden=self.show_hidden, only_dirs=self.only_dirs)
        return replace(self, listings=self.listings + ((path, entries),))

    def at(self, root: Path) -> FileDialog:
        """Recomeça a árvore em outra pasta."""
        fresh = replace(self, root=root, listings=(), expanded=frozenset(), field=Field(), sel=0)
        return fresh._with_listing(root)

    def rows(self) -> list[FileRow]:
        out: list[FileRow] = []

        def walk(path: Path, depth: int) -> None:
            for child, is_dir in self._list(path):
                out.append(FileRow(child, is_dir, depth))
                if is_dir and child in self.expanded:
                    walk(child, depth + 1)

        walk(self.root, 0)
        query = self.field.value
        return [r for r in out if fuzzy(query, r.path.name) is not None] if query else out

    def toggle(self, path: Path) -> FileDialog:
        if path in self.expanded:
            return replace(self, expanded=self.expanded - {path})
        return replace(self._with_listing(path), expanded=self.expanded | {path})

    def _activate(self, found: list[FileRow], index: int):
        if not 0 <= index < len(found):
            return self, []
        chosen = found[index]
        if chosen.is_dir and not self.only_dirs:
            return replace(self.toggle(chosen.path), sel=index), []
        return None, [Picked(self.tag, chosen.path)]

    def _move(self, found: list[FileRow], delta: int):
        return replace(self, sel=clamp(self.sel + delta, 0, max(0, len(found) - 1))), []

    def _side(self, found: list[FileRow], name: str):
        """→ abre a pasta marcada; ← fecha."""
        if not found:
            return self, []
        chosen = found[min(self.sel, len(found) - 1)]
        opened = chosen.path in self.expanded
        if chosen.is_dir and opened != (name == "right"):
            return self.toggle(chosen.path), []
        return self, []

    def _dropped(self, paste: Paste):
        """Arquivo solto no terminal (chega colado): arquivo é escolhido, pasta vira a raiz.
        Escolhendo pasta (`only_dirs`), a pasta solta já é a resposta. Texto comum filtra."""
        for path in dropped_paths(paste.text):
            if path.is_dir() and not self.only_dirs:
                return self.at(path.resolve()), []
            if path.is_dir() == self.only_dirs:
                return None, [Picked(self.tag, path.resolve())]
        if self.field.handles(paste):
            return replace(self, field=self.field.handle(paste), sel=0), []
        return self, []

    def handle(self, ev: Any):
        found = self.rows()
        moves = {"up": -1, "down": 1, "pgup": -PAGE, "pgdn": PAGE}
        match ev:
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Key(name="enter"):
                return self._activate(found, min(self.sel, len(found) - 1))
            case Key(name=name) if name in moves:
                return self._move(found, moves[name])
            case Key(name="left" | "right"):
                return self._side(found, ev.name)
            case Key(name="backspace") if not self.field.value:
                return self.at(self.root.parent), []
            case Key():
                return replace(self, field=self.field.handle(ev), sel=0), []
            case Click(target=("file-item", int(i))):
                return self._activate(found, i)
            case Click(target=("file-crumbs", int(i))):
                hidden = max(0, len(self.root.parts) - MAX_CRUMBS)
                return self.at(Path(*self.root.parts[: hidden + i + 1])), []
            case Scroll(delta=d):
                return self._move(found, d)
            case Paste():
                return self._dropped(ev)
        return self, []

    def _label(self, r: FileRow) -> Text:
        indent = " " * (INDENT * r.depth)
        if r.is_dir:
            icon = "▾ " if r.path in self.expanded else "▸ "
            return Text(indent, (icon, "$primary"), (r.path.name + "/", "bold"), wrap=False)
        return Text(indent + "  ", r.path.name, wrap=False)

    def view(self) -> Node:
        found = self.rows()
        if found:
            body: Node = ListView([self._label(r) for r in found], min(self.sel, len(found) - 1), marker=" ",
                                  height=min(len(found), FILE_ROWS), id="file-item")
        else:
            body = Text("nada encontrado" if self.field.value else "pasta vazia ou sem permissão", style="$muted")
        return Modal(
            Breadcrumbs(self.root.parts[-MAX_CRUMBS:], id="file-crumbs"),
            row(Text("› ", style="$primary"), Input(self.field.value, self.field.cursor, "filtrar…", grow=1)),
            Text(""),
            body,
            Text(""),
            Help([("enter", "escolhe/abre"), ("←/→", "fecha/abre"), ("⌫", "sobe"), ("esc", "cancela")], wrap=False),
            title="Escolher pasta" if self.only_dirs else "Abrir arquivo",
            width=FILE_DIALOG_WIDTH,
            id="dialog",
        )


def pick_file(start: str | Path = ".", *, tag: Hashable = "file", show_hidden: bool = False,
              only_dirs: bool = False) -> OpenDialog:
    """Árvore de pastas a partir de `start`; digite para filtrar. Responde Picked(tag, Path) ou Cancelled(tag)."""
    root = Path(start).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"pick_file: {str(root)!r} não é uma pasta")
    return OpenDialog(FileDialog(root, tag, show_hidden, only_dirs).at(root))


# ---------------------------------------------------------------- data

DATE_DIALOG_WIDTH = 46


@dataclass(frozen=True)
class DateDialog:
    state: DateState
    tag: Hashable

    @property
    def value(self) -> date:
        return self.state.value

    def handle(self, ev: Any):
        match ev:
            case Key(name="enter" | " "):
                return None, [Picked(self.tag, self.value)]
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Key() if self.state.handles(ev):
                return replace(self, state=self.state.handle(ev)), []
            case Click(target=("date", int(day))):
                return None, [Picked(self.tag, self.value.replace(day=day))]
            case Click(target=("date", str(arrow))):
                return replace(self, state=self.state.click(arrow)), []
        return self, []

    def view(self) -> Node:
        return Modal(
            Calendar(self.state, id="date"),
            Text(""),
            Help([("←↑↓→", "dia"), ("pgup/pgdn", "mês"), ("{ }", "ano"), ("t", "hoje"), ("enter", "escolhe")],
                 wrap=False),
            title="Escolher data",
            width=DATE_DIALOG_WIDTH,
            id="dialog",
        )


def pick_date(initial: date | None = None, *, tag: Hashable = "date") -> OpenDialog:
    """Calendário do mês; setas andam por dia/semana, pgup/pgdn por mês. Responde Picked(tag, date)."""
    if initial is not None and not isinstance(initial, date):
        raise ValueError(f"pick_date: initial precisa ser uma data (recebi {initial!r})")
    return OpenDialog(DateDialog(DateState(initial or date.today()), tag))


# ---------------------------------------------------------------- cor

HUES = 12
LIGHTNESS = (0.2, 0.35, 0.5, 0.65, 0.8)
SATURATION = 0.75
THEME_TOKENS = ("$primary", "$secondary", "$success", "$warning", "$error", "$fg", "$muted", "$border",
                "$surface", "$bg")
SWATCH = 3  # colunas por amostra: 2 de cor + 1 de espaço
COLOR_DIALOG_WIDTH = HUES * SWATCH + 16
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
PREVIEW = " " * 4


def _hex(r: float, g: float, b: float) -> str:
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def color_grid() -> tuple[tuple[str, ...], ...]:
    """Linhas de cores: matiz x luminosidade, uma linha de cinzas e os tokens do tema."""
    hues = tuple(tuple(_hex(*colorsys.hls_to_rgb(h / HUES, light, SATURATION)) for h in range(HUES))
                 for light in LIGHTNESS)
    grays = tuple(_hex(v, v, v) for v in (i / (HUES - 1) for i in range(HUES)))
    return (*hues, grays, THEME_TOKENS)


def resolve_color(color: str) -> str:
    """Token do tema ("$primary") vira o #rrggbb do tema atual; #rrggbb fica igual."""
    return current_theme().palette()[color[1:]] if color.startswith("$") else color


class _Swatches(Node):
    """Grade de amostras; a marcada fica entre [ ]. Cada amostra é alvo `(id, linha, coluna)`."""

    __slots__ = ("col", "grid", "row")

    def __init__(self, grid: tuple[tuple[str, ...], ...], row: int, col: int, **layout) -> None:
        super().__init__(**layout)
        self.grid, self.row, self.col = grid, row, col

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, max(len(r) for r in self.grid) * SWATCH + 1), len(self.grid)

    def render(self, buf: Buffer, rect: Rect) -> None:
        mark = Style(fg="$fg", bold=True).cell
        for r, colors in enumerate(self.grid[: rect.h]):
            y = rect.y + r
            for c, color in enumerate(colors):
                x = rect.x + c * SWATCH + 1
                buf.put(x, y, "  ", Style(bg=color).cell, rect)
                if (r, c) == (self.row, self.col):
                    buf.put(x - 1, y, "[", mark, rect)
                    buf.put(x + 2, y, "]", mark, rect)
                if self.id is not None:
                    buf.regions.append(((self.id, r, c), Rect(x, y, 2, 1)))


@dataclass(frozen=True)
class ColorDialog:
    initial: str
    tag: Hashable
    grid: tuple[tuple[str, ...], ...]
    row: int = 0
    col: int = 0

    @property
    def color(self) -> str:
        return resolve_color(self.grid[self.row][self.col])

    def _go(self, row: int, col: int) -> ColorDialog:
        row = clamp(row, 0, len(self.grid) - 1)
        return replace(self, row=row, col=clamp(col, 0, len(self.grid[row]) - 1))

    def handle(self, ev: Any):
        steps = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}
        match ev:
            case Key(name=name) if name in steps:
                dr, dc = steps[name]
                return self._go(self.row + dr, self.col + dc), []
            case Key(name="enter" | " "):
                return None, [Picked(self.tag, self.color)]
            case Key(name="esc") | Click(target=("dialog", "backdrop")):
                return None, [Cancelled(self.tag)]
            case Click(target=("color", int(r), int(c))):
                return None, [Picked(self.tag, self._go(r, c).color)]
        return self, []

    def view(self) -> Node:
        color = self.color
        preview = Text(("antes ", "$muted"), (PREVIEW, Style(bg=self.initial)), f" {self.initial}   ",
                       ("agora ", "$muted"), (PREVIEW, Style(bg=color)), (f" {color}", "bold"), wrap=False)
        return Modal(
            _Swatches(self.grid, self.row, self.col, id="color"),
            Text(""),
            preview,
            Text(""),
            Help([("←↑↓→", "move"), ("enter", "escolhe"), ("esc", "cancela")], wrap=False),
            title="Escolher cor",
            width=COLOR_DIALOG_WIDTH,
            id="dialog",
        )


def _find(grid: tuple[tuple[str, ...], ...], color: str) -> tuple[int, int]:
    for r, colors in enumerate(grid):
        for c, value in enumerate(colors):
            if resolve_color(value).lower() == color.lower():
                return r, c
    return 0, 0


def pick_color(initial: str = "#7aa2f7", *, tag: Hashable = "color") -> OpenDialog:
    """Grade de cores (matiz x luminosidade, cinzas e tokens do tema). Responde Picked(tag, "#rrggbb")."""
    if not isinstance(initial, str) or not HEX_COLOR.fullmatch(initial):
        raise ValueError(f"pick_color: initial precisa ser uma cor #rrggbb (recebi {initial!r})")
    grid = color_grid()
    row_, col_ = _find(grid, initial)
    return OpenDialog(ColorDialog(initial.lower(), tag, grid, row_, col_))
