"""O contrato de uma página do demo: estado próprio, Update próprio, view e o código de exemplo."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .. import Code, Node, Panel, Update

GROUPS = ("Básico", "Entrada", "Dados", "Visual", "App")


@dataclass(frozen=True)
class Tick:
    """Um passo de animação (o shell manda para a página visível)."""


@dataclass(frozen=True)
class Ctx:
    """O que o shell passa para a view da página."""

    frame: int
    focused: bool  # a página tem o foco (e não o menu lateral)
    query: str = ""  # texto da busca (/), para páginas `searchable`
    events: tuple[str, ...] = ()  # últimas teclas e cliques (para a página Eventos)

    def matches(self, *texts: str) -> bool:
        q = self.query.strip().lower()
        return not q or any(q in t.lower() for t in texts)


@dataclass(frozen=True)
class Page:
    name: str
    group: str
    about: str
    view: Callable[[Any, Ctx], Node]
    code: str
    state: Any = None  # model inicial da página (None se ela não guarda nada)
    update: Update = field(default_factory=Update)  # handlers recebem (estado da página, mensagem)
    searchable: bool = False
    typing: Callable[[Any], bool] = lambda s: False  # está num campo de texto? (q e t viram texto)
    subscriptions: Callable[[Any], list] = lambda s: []


def code_box(code: str) -> Panel:
    return Panel(Code(code.strip("\n"), "python", line_numbers=False), title="código", style="on $surface",
                 border_style="$border", title_style="$muted")
