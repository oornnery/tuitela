"""Abas: Tabs com conteúdo por aba e um Paginator para trocar de página dentro da aba."""

from __future__ import annotations

from ... import BarChart, Click, Model, Paginator, Panel, Tabs, Text, Update, col, row
from ..page import Ctx, Page

LABELS = ("Resumo", "Números", "Notas")
NOTES = ("Tabs ocupa duas linhas: os rótulos e a barra da aba ativa.",
         "O estado é só um inteiro no model: a aba ativa.",
         "Clique nos rótulos também troca de aba.")


class State(Model):
    tab: int = 0
    note: int = 0


def view(s: State, ctx: Ctx):
    if s.tab == 0:
        body = col(Text("Cada aba mostra um conteúdo diferente.", style="bold"),
                   Text("Use ←/→ ou clique nos rótulos acima.", style="$muted"), gap=1)
    elif s.tab == 1:
        body = BarChart([("jan", 40), ("fev", 65), ("mar", 52), ("abr", 88)], maximum=100)
    else:
        body = col(Text(NOTES[s.note]), row(Paginator(s.note, len(NOTES)), Text("   n próxima nota", style="$muted")),
                   gap=1)
    return col(Tabs(LABELS, s.tab, id="tabs"), Panel(body, title=LABELS[s.tab], focused=ctx.focused, grow=1), grow=1)


update = Update()


@update.key("right", "l", "tab", help="próxima aba")
def next_tab(s: State) -> State:
    return s.set(tab=(s.tab + 1) % len(LABELS))


@update.key("left", "h", "shift+tab", help="aba anterior")
def prev_tab(s: State) -> State:
    return s.set(tab=(s.tab - 1) % len(LABELS))


@update.key("n", help="próxima nota", when=lambda s: s.tab == 2)
def next_note(s: State) -> State:
    return s.set(note=(s.note + 1) % len(NOTES))


@update.on(Click, target=("tabs", int))
def click_tab(s: State, msg: Click) -> State:
    return s.set(tab=msg.target[1])


PAGE = Page("Abas", "Dados", "Tabs com conteúdo por aba e Paginator", view, '''
Tabs(("Resumo", "Números", "Notas"), m.aba, id="abas")
@update.on(Click, target=("abas", int))        # clique no rótulo
Paginator(m.pagina, total)                     Paginator(m.pagina, total, kind="numbers")
''', State(), update)
