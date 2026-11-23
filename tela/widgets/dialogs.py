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
    field: Field = Field()  # filtro; salvando, é o nome do arquivo
    sel: int = 0
    save: bool = False
    confirm: Path | None = None  # arquivo que já existe, esperando o "sobrescrever?"

    def _list(self, path: Path) -> tuple[Entry, ...]:
        return dict(self.listings).get(path) or ()

    def _with_listing(self, path: Path) -> FileDialog:
        if path in dict(self.listings):
            return self
        entries = list_entries(path, show_hidden=self.show_hidden, only_dirs=self.only_dirs)
        return replace(self, listings=self.listings + ((path, entries),))

    def at(self, root: Path) -> FileDialog:
        """Recomeça a árvore em outra pasta."""
        field = self.field if self.save else Field()
        fresh = replace(self, root=root, listings=(), expanded=frozenset(), field=field, sel=0)
        return fresh._with_listing(root)

    def rows(self) -> list[FileRow]:
        out: list[FileRow] = []

        def walk(path: Path, depth: int) -> None:
            for child, is_dir in self._list(path):
                out.append(FileRow(child, is_dir, depth))
                if is_dir and child in self.expanded:
                    walk(child, depth + 1)

        walk(self.root, 0)
        query = "" if self.save else self.field.value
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

    def folder(self, found: list[FileRow]) -> Path:
        """Pasta de destino ao salvar: a pasta marcada, se estiver aberta; senão a pasta onde o item marcado está."""
        if not found:
            return self.root
        chosen = found[min(self.sel, len(found) - 1)]
        return chosen.path if chosen.path in self.expanded else chosen.path.parent

    def _save(self, found: list[FileRow]):
        name = self.field.value.strip()
        if not name or Path(name).name != name or name in (".", ".."):
            return self, []  # vazio ou com separador de pasta: não é um nome de arquivo
        path = self.folder(found) / name
        if path.is_dir():
            return self, []
        if path.exists():
            return replace(self, confirm=path), []
        return None, [Picked(self.tag, path)]

    def _handle_save(self, ev: Any, found: list[FileRow]):
        """O que muda ao salvar; None deixa o evento com o tratamento comum (setas, pastas, rolagem)."""
        if self.confirm is not None:
            if isinstance(ev, Key) and ev.name == "enter":
                return None, [Picked(self.tag, self.confirm)]
            return (replace(self, confirm=None), []) if isinstance(ev, (Key, Click)) else (self, [])
        match ev:
            case Key(name="enter"):
                return self._save(found)
            case Click(target=("file-item", int(i))) if 0 <= i < len(found) and not found[i].is_dir:
                return replace(self, sel=i, field=Field(found[i].path.name)), []
            case Paste() if self.field.handles(ev):
                return replace(self, field=self.field.handle(ev)), []
        return None

    def handle(self, ev: Any):
        found = self.rows()
        if self.save and (handled := self._handle_save(ev, found)) is not None:
            return handled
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
                return replace(self, field=self.field.handle(ev), sel=self.sel if self.save else 0), []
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

    def _footer(self, found: list[FileRow]) -> list[Node]:
        if not self.save:
            return [Help([("enter", "pick/open"), ("←/→", "close/open"), ("⌫", "up"), ("esc", "cancel")],
                         wrap=False)]
        if self.confirm is not None:
            return [Text((f"{self.confirm.name} already exists. ", "bold $warning"), "enter overwrites · esc back")]
        return [Text(("save to ", "$muted"), f"{self.folder(found).name}/", wrap=False),
                Help([("enter", "save"), ("↑/↓", "folder"), ("←/→", "close/open"), ("esc", "cancel")], wrap=False)]

    def view(self) -> Node:
        found = self.rows()
        if found:
            body: Node = ListView([self._label(r) for r in found], min(self.sel, len(found) - 1), marker=" ",
                                  height=min(len(found), FILE_ROWS), id="file-item")
        else:
            body = Text("nothing found" if self.field.value and not self.save else "empty folder or no permission",
                        style="$muted")
        placeholder = "file name…" if self.save else "filter…"
        title = "Save file" if self.save else "Choose folder" if self.only_dirs else "Open file"
        return Modal(
            Breadcrumbs(self.root.parts[-MAX_CRUMBS:], id="file-crumbs"),
            row(Text("› ", style="$primary"), Input(self.field.value, self.field.cursor, placeholder, grow=1)),
            Text(""),
            body,
            Text(""),
            *self._footer(found),
            title=title,
            width=FILE_DIALOG_WIDTH,
            id="dialog",
        )


def pick_file(start: str | Path = ".", *, tag: Hashable = "file", show_hidden: bool = False,
              only_dirs: bool = False, save: bool = False, name: str = "") -> OpenDialog:
    """Árvore de pastas a partir de `start`; digite para filtrar. Responde Picked(tag, Path) ou Cancelled(tag).

    Com `save=True` o campo é o nome do arquivo (começa em `name`) e o destino é a pasta aberta com → (ou a raiz); se o
    arquivo já existe, pede confirmação antes de responder. O diálogo não grava nada: quem salva é o app.
    """
    root = Path(start).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"pick_file: {str(root)!r} não é uma pasta")
    if save and only_dirs:
        raise ValueError("pick_file: save=True e only_dirs=True não combinam")
    return OpenDialog(FileDialog(root, tag, show_hidden, only_dirs, field=Field(name), save=save).at(root))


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
            Help([("←↑↓→", "day"), ("pgup/pgdn", "month"), ("{ }", "year"), ("t", "today"), ("enter", "pick")],
                 wrap=False),
            title="Pick a date",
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
    own_targets = True

    def __init__(self, grid: tuple[tuple[str, ...], ...], row: int, col: int, **layout) -> None:
        super().__init__(**layout)
        self.grid, self.row, self.col = grid, row, col

    def _measure(self, max_w: int) -> tuple[int, int]:
        return min(max_w, max(len(r) for r in self.grid) * SWATCH + 1), len(self.grid)

    def _render(self, buf: Buffer, rect: Rect) -> None:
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
        preview = Text(("before ", "$muted"), (PREVIEW, Style(bg=self.initial)), f" {self.initial}   ",
                       ("now ", "$muted"), (PREVIEW, Style(bg=color)), (f" {color}", "bold"), wrap=False)
        return Modal(
            _Swatches(self.grid, self.row, self.col, id="color"),
            Text(""),
            preview,
            Text(""),
            Help([("←↑↓→", "move"), ("enter", "pick"), ("esc", "cancel")], wrap=False),
            title="Pick a color",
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
