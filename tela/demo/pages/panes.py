"""Painéis: barra de menus com submenus, SplitPane arrastável, Tooltip e menu de contexto."""

from __future__ import annotations

from ... import (
    Button,
    Cancelled,
    Click,
    Key,
    ListView,
    Menu,
    MenuState,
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
ACTIONS = (("Abrir", "enter"), ("Renomear", "f2"), ("Exportar", ["PNG", "SVG"]), None, ("Copiar", "ctrl+c"),
           ("Apagar", "del"))
BAR = (("Arquivo", ["Novo", ("Salvar", "ctrl+s"), ("Exportar", ["PNG", "SVG", "PDF"]), None, "Fechar"]),
       ("Editar", [("Copiar", "ctrl+c"), ("Colar", "ctrl+v")]),
       ("Ajuda", ["Atalhos", "Sobre"]))
MENU_AT = (40, 14)  # onde o menu abre pelo teclado antes de o mouse passar pela tela
TIP = "abre o menu de contexto (m ou clique)"


class State(Model):
    bar: MenuState = MenuState(items=BAR, horizontal=True, id="barra")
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
        Menu(s.bar, focused=False, style="on $surface"),
        SplitPane(left, right, ratio=s.split.ratio, dragging=s.split.dragging, id="split", height=8),
        row(button, Text(f"  escolhido no menu: {s.picked}", style="$muted")),
        Text("b ou clique abre a barra de menus (setas, enter, esc) · m ou o botão abrem o menu de contexto",
             style="$muted"),
        gap=1,
    )


update = Update()


@update.on((Key, Click), when=lambda s: s.bar.sub is not None)
def bar_picked(s: State, ev):
    """Antes do bind: enter ou clique num item sem submenu é a escolha."""
    item = s.bar.picked(ev)
    return s.set(bar=s.bar.close(), picked=item.label) if item else None


update.bind("bar", when=lambda s: s.bar.sub is not None)  # setas, enter, esc, clique e mouse por cima


@update.key("b", help="barra de menus")
def open_bar(s: State) -> State:
    return s.set(bar=s.bar.open())


@update.on(Click, target=("barra", int))
def click_bar(s: State, msg: Click) -> State:
    return s.set(bar=s.bar.handle(msg))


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


PAGE = Page("Painéis", "Básico", "barra de menus, SplitPane, Tooltip e menu de contexto", view, '''
Menu(m.barra)   # MenuState(items=[("Arquivo", ["Novo", ("Exportar", ["PNG"])])], horizontal=True, id="barra")
item = m.barra.picked(ev)                      # o item escolhido; update.bind("barra") trata o resto
SplitPane(a, b, ratio=m.split.ratio, dragging=m.split.dragging, id="split")
Tooltip(Button("Ações", id="acoes"), "abre o menu", show=m.hover)
return m, menu(["Abrir", ("Copiar", "ctrl+c"), None, "Apagar"], at=(x, y))
''', State(), update)
