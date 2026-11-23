"""Painéis: SplitPane com divisor arrastável, Tooltip ao passar o mouse e Menu de contexto."""

from __future__ import annotations

from ... import (
    Button,
    Cancelled,
    Click,
    ListView,
    Model,
    MouseMove,
    Panel,
    Picked,
    SplitPane,
    SplitState,
    Text,
    Tooltip,
    Update,
    col,
    menu,
    row,
)
from ..page import Ctx, Page

FRUITS = ("maçã", "banana", "uva", "pera", "manga", "kiwi")
ACTIONS = (("Abrir", "enter"), ("Renomear", "f2"), None, ("Copiar", "ctrl+c"), ("Apagar", "del"))
MENU_AT = (40, 14)  # onde o menu abre pelo teclado antes de o mouse passar pela tela
TIP = "abre o menu de contexto (m ou clique)"


class State(Model):
    split: SplitState = SplitState(ratio=0.4, id="split")
    hover: bool = False
    pointer: tuple[int, int] = MENU_AT
    picked: str = "—"


def view(s: State, ctx: Ctx):
    left = Panel(ListView(FRUITS, 0, focused=False), title="frutas", grow=1)
    right = Panel(Text("arraste a barra │ com o mouse", style="$muted"),
                  Text("ou use ctrl+← e ctrl+→", style="$muted"), Text(""),
                  Text(f"proporção: {s.split.ratio:.0%}", style="bold"), title="detalhe", grow=1)
    button = Tooltip(Button("Ações", variant="primary", focused=s.hover, id="contexto"), TIP, show=s.hover)
    return col(
        SplitPane(left, right, ratio=s.split.ratio, dragging=s.split.dragging, id="split", height=8),
        row(button, Text(f"  escolhido no menu: {s.picked}", style="$muted")),
        Text("passe o mouse no botão para ver a dica; clique (ou m) para abrir o menu", style="$muted"),
        gap=1,
    )


update = Update()
update.bind("split")  # ctrl+←/→, clique no divisor, arrasto e soltar


@update.key("m", help="menu")
def open_by_key(s: State):
    return s, menu(ACTIONS, tag="acoes", at=s.pointer)


@update.on(Click, target="contexto")
def open_by_click(s: State, msg: Click):
    return s, menu(ACTIONS, tag="acoes", at=(msg.x, msg.y + 1))


@update.on(Picked, tag="acoes")
def picked(s: State, msg: Picked) -> State:
    return s.set(picked=msg.value)


@update.on(Cancelled, tag="acoes")
def cancelled(s: State) -> State:
    return s.set(picked="(cancelado)")


@update.on(MouseMove)
def hover(s: State, msg: MouseMove) -> State:
    return s.set(hover=msg.target == "contexto", pointer=(msg.x, msg.y))


PAGE = Page("Painéis", "Básico", "SplitPane arrastável, Tooltip e Menu de contexto", view, '''
SplitPane(a, b, ratio=m.split.ratio, dragging=m.split.dragging, id="split")
Tooltip(Button("Ações", id="acoes"), "abre o menu", show=m.hover)
return m, menu(["Abrir", ("Copiar", "ctrl+c"), None, "Apagar"], at=(x, y))
''', State(), update)
