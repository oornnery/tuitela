"""Arrastar: kanban com Drag e ListView(drag=...), abas reordenáveis e arquivos soltos no terminal."""

from __future__ import annotations

from ... import (
    Box,
    Click,
    Drag,
    ListView,
    Model,
    MouseMove,
    Panel,
    Paste,
    Release,
    Tabs,
    Text,
    Update,
    col,
    drag_ghost,
    dropped_paths,
    layers,
    move_between,
    reorder,
    row,
)
from ..page import Ctx, Page

LISTS = ("afazer", "feito")
MAX_FILES = 4  # arquivos soltos mostrados (os últimos)
LIST_ROWS = 5
MOUSE = (Click, MouseMove, Release)


class State(Model):
    afazer: tuple[str, ...] = ("lavar a louça", "regar as plantas", "ler um livro", "comprar frutas")
    feito: tuple[str, ...] = ("arrumar a mesa",)
    cards: Drag = Drag(accepts=LISTS)
    tabs: tuple[str, ...] = ("segunda", "terça", "quarta", "quinta", "sexta")
    tab: int = 0
    tab_drag: Drag = Drag(accepts=("dias",))
    files: tuple[str, ...] = ()


def column(s: State, name: str) -> Panel:
    items = getattr(s, name)
    body = ListView(items, -1, focused=False, drag=s.cards, id=name) if items else Text("solte aqui", style="$muted")
    return Panel(Box(body, id=name, height=LIST_ROWS), title=f"{name} ({len(items)})", grow=1)


def ghost(s: State):
    for drag, labels in ((s.cards, None), (s.tab_drag, s.tabs)):
        if drag.active:
            name, i = drag.source
            return drag_ghost(drag, (labels or getattr(s, name))[i])
    return None


def view(s: State, ctx: Ctx):
    files = "\n".join(s.files[-MAX_FILES:]) or "arraste arquivos do gerenciador de arquivos para o terminal"
    page = col(
        Tabs(s.tabs, s.tab, drag=s.tab_drag, id="dias"),
        row(column(s, "afazer"), column(s, "feito"), gap=1),
        Panel(Text(files, style="$muted" if not s.files else None), title=f"arquivos soltos ({len(s.files)})"),
        gap=1,
    )
    return layers(page, ghost(s))


update = Update()


@update.on(MOUSE)
def drag_cards(s: State, msg):
    if not s.cards.handles(msg):
        return None  # não é um cartão: segue para as abas
    drag = s.cards.handle(msg)
    lists = move_between({n: getattr(s, n) for n in LISTS}, *drag.dropped) if drag.dropped else {}
    return s.set(cards=drag, **lists)


@update.on(MOUSE)
def drag_tabs(s: State, msg):
    if not s.tab_drag.handles(msg):
        return None
    drag = s.tab_drag.handle(msg)
    if isinstance(msg, Click) and s.tab_drag.draggable(msg.target):  # clicar escolhe a aba; arrastar reordena
        return s.set(tab_drag=drag, tab=msg.target[1])
    if not drag.dropped:
        return s.set(tab_drag=drag)
    (_, src), target = drag.dropped
    dst = target[1] if isinstance(target, tuple) else len(s.tabs) - 1
    return s.set(tab_drag=drag, tabs=reorder(s.tabs, src, dst), tab=dst)


@update.key("left", "right", help="troca de dia")
def switch_tab(s: State, key) -> State:
    return s.set(tab=(s.tab + (1 if key.name == "right" else -1)) % len(s.tabs))


@update.on(Paste)
def dropped(s: State, msg: Paste):
    paths = dropped_paths(msg.text)
    return s.set(files=s.files + tuple(p.name for p in paths)) if paths else None


PAGE = Page("Arrastar", "App", "kanban, abas reordenáveis e arquivos soltos no terminal", view, '''
drag = Drag(accepts=("afazer", "feito"))  ListView(m.afazer, drag=m.drag, id="afazer")
d = m.drag.handle(msg); m.set(drag=d, **move_between(listas, *d.dropped))
layers(tela, drag_ghost(m.drag, "movendo"))      dropped_paths(paste.text)
''', State(), update)
