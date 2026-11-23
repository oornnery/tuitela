"""Arrastar e soltar com o mouse, e arquivos soltos no terminal.

O estado do arrasto mora no seu model (`Drag`); as listas e abas só desenham o que ele diz.
Os itens arrastáveis são os alvos `(id, índice)` dos widgets cujo `id` está em `accepts`, e são
também onde dá para soltar (um alvo que é só o `id`, como a caixa em volta de uma lista vazia,
solta no fim). Exemplo de kanban, movendo cartões entre duas listas:

    class Quadro(Model):
        afazer: tuple = ("lavar", "passar")
        feito: tuple = ()
        drag: Drag = Drag(accepts=("afazer", "feito"))

    @update.on((Click, MouseMove, Release))
    def arrasta(m, msg):
        if not m.drag.handles(msg):
            return None                                      # clique fora: segue para outros handlers
        drag = m.drag.handle(msg)
        listas = move_between({"afazer": m.afazer, "feito": m.feito}, *drag.dropped) if drag.dropped else {}
        return m.set(drag=drag, **listas)

    layers(row(ListView(m.afazer, drag=m.drag, id="afazer"), Box(ListView(m.feito, drag=m.drag, id="feito"),
               id="feito")), drag_ghost(m.drag, "movendo"))   # na view

Arquivo arrastado do gerenciador de arquivos para o terminal chega como texto colado (`Paste`):

    @update.on(Paste)
    def colou(m, msg):
        return m.set(anexos=m.anexos + dropped_paths(msg.text)) if dropped_paths(msg.text) else None
"""

from __future__ import annotations

import os
import shlex
from collections.abc import Hashable, Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import url2pathname

from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import Node, Text
from ..render.style import Style
from ..render.text import str_width
from .keys import Click, MouseMove, Release
from .state import Model, insert_at, move, remove_at

DRAGGED = Style(fg="$muted", dim=True)  # o item que está sendo arrastado
DROP = Style(fg="$primary", bold=True)  # onde ele vai cair
DROP_MARKER = "▶"  # na linha de uma lista sob o ponteiro
DROP_BAR = "┃"  # entre duas abas
GHOST = Style(fg="$bg", bg="$primary", bold=True)
GHOST_OFFSET = 2  # colunas entre o ponteiro e o rótulo que o segue
FILE_URL = "file://"


class Drag(Model):
    """Estado de um arrasto. `source` é o alvo apertado (None parado), `over` o alvo sob o ponteiro,
    (`x`, `y`) a posição. No estado devolvido para o `Release`, `dropped` é `(origem, destino)`;
    só vale nessa mensagem (o próximo `handle` limpa).

        drag: Drag = Drag(accepts=("afazer", "feito"))     # ids de listas/abas arrastáveis
        m.set(drag=m.drag.handle(msg))                     # Click, MouseMove e Release
    """

    accepts: tuple = ()
    source: Hashable | None = None
    over: Hashable | None = None
    x: int = 0
    y: int = 0
    moved: bool = False
    dropped: tuple | None = None

    @property
    def active(self) -> bool:
        """Apertou num item e já mexeu o ponteiro (um clique parado não é arrasto)."""
        return self.source is not None and self.moved

    def draggable(self, target: Any) -> bool:
        """Item `(id, índice)` de um widget com `id` em `accepts`."""
        return isinstance(target, tuple) and len(target) == 2 and target[0] in self.accepts \
            and isinstance(target[1], int)

    def droppable(self, target: Any) -> bool:
        """Um item aceito ou o próprio `id` (a área da lista: solta no fim)."""
        return self.draggable(target) or target in self.accepts

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self.draggable(msg.target) or self.source is not None
        return isinstance(msg, (MouseMove, Release)) and self.source is not None

    def handle(self, msg: Any) -> Drag:
        idle = self.set(source=None, over=None, moved=False, dropped=None)
        match msg:
            case Click(target=target) if self.draggable(target):
                return idle.set(source=target, over=target, x=msg.x, y=msg.y)
            case Release() | MouseMove(button=None) if self.source is not None:
                return idle.set(x=msg.x, y=msg.y, dropped=self._drop(msg.target))
            case MouseMove() if self.source is not None:
                return self.set(over=msg.target, x=msg.x, y=msg.y, moved=True, dropped=None)
        return idle

    def _drop(self, target: Any) -> tuple | None:
        if not self.moved or target == self.source or not self.droppable(target):
            return None
        return self.source, target


def _check_index(items: tuple, i: int, what: str, *, end: bool = False) -> None:
    top = len(items) if end else len(items) - 1
    if not isinstance(i, int) or not 0 <= i <= top:
        raise ValueError(f"{what}: índice {i!r} fora da lista de {len(items)} itens")


def reorder(items: tuple, source_index: int, target_index: int) -> tuple:
    """Tira o item de `source_index` e o põe em `target_index` (onde foi solto)."""
    _check_index(items, source_index, "reorder: origem")
    _check_index(items, target_index, "reorder: destino")
    return move(tuple(items), source_index, target_index - source_index)[0]


def move_between(lists: Mapping[Hashable, tuple], source: tuple, target: Any) -> dict:
    """Move o item `source = (lista, índice)` para `target = (lista, índice)` ou para o fim de `target = lista`.
    Devolve um dict novo com as listas mudadas (o original não muda).

        m.set(**move_between({"afazer": m.afazer, "feito": m.feito}, *drag.dropped))
    """
    src, i = source
    dst, j = target if isinstance(target, tuple) else (target, None)
    for name in (src, dst):
        if name not in lists:
            raise ValueError(f"move_between: lista {name!r} não existe (tenho {list(lists)})")
    _check_index(lists[src], i, "move_between: origem")
    if src == dst:
        last = len(lists[src]) - 1
        return {**lists, src: reorder(lists[src], i, last if j is None else j)}
    dest = tuple(lists[dst])
    j = len(dest) if j is None else j
    _check_index(dest, j, "move_between: destino", end=True)
    return {**lists, src: remove_at(tuple(lists[src]), i), dst: insert_at(dest, j, lists[src][i])}


def drop_index(drag: Drag | None, widget_id: Hashable) -> tuple[int | None, int | None]:
    """(índice arrastado, índice sob o ponteiro) de um widget, ou None em cada um quando não é dele."""
    if drag is None or not drag.active or widget_id is None:
        return None, None
    source = drag.source[1] if drag.source[0] == widget_id else None
    over = drag.over
    target = over[1] if drag.draggable(over) and over[0] == widget_id else None
    return source, target


def drop_bar_x(start: int, end: int, source: int | None, target: int) -> int:
    """Coluna da barra de inserção entre abas: antes da aba alvo, ou depois quando a origem vem antes.
    Antes da primeira aba não há vão: a barra fica na própria margem dela."""
    if source is not None and source < target:
        return end
    return start - 1 if target > 0 else start


class _Ghost(Node):
    """Rótulo que segue o ponteiro, por cima de tudo."""

    __slots__ = ("at", "label")

    def __init__(self, label: str, at: tuple[int, int]) -> None:
        super().__init__()
        self.label, self.at = label, at

    def _render(self, buf: Buffer, rect: Rect) -> None:
        text = Text(f" {self.label} ", style=GHOST, wrap=False)
        buf.float(text, Rect(self.at[0] + GHOST_OFFSET, self.at[1], str_width(text.plain), 1))


def drag_ghost(drag: Drag, label: str) -> Node | None:
    """Rótulo flutuante junto ao ponteiro durante o arrasto; None parado. Use em `layers(view, ...)`."""
    return _Ghost(label, (drag.x, drag.y)) if drag.active else None


# ---------------------------------------------------------------- arquivos soltos


def _words(text: str) -> list[str]:
    """Separa como um shell; aspas sem par caem para separar por espaços."""
    posix = os.name != "nt"  # no Windows a barra invertida é separador de pasta, não escape
    try:
        words = shlex.split(text, posix=posix)
    except ValueError:
        words = text.split()
    return words if posix else [w.strip('"') for w in words]


def _as_path(word: str) -> Path | None:
    if word.startswith(FILE_URL):
        word = url2pathname(urlparse(word).path)
    try:
        path = Path(word)
        return path if word and path.exists() else None
    except (OSError, ValueError):  # nome longo demais, byte nulo...
        return None


def dropped_paths(text: str) -> tuple[Path, ...]:
    """Caminhos que existem num texto colado: arquivos arrastados para o terminal chegam assim,
    entre aspas, com espaços escapados (`\\ `), vários de uma vez ou como `file://` com %20.
    Texto comum devolve (); nunca levanta erro."""
    found = (_as_path(w) for w in _words(text))
    return tuple(p for p in found if p is not None)
