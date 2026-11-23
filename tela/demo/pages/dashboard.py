"""Dashboard: Grid de cartões com dados animados e seções que abrem e fecham."""

from __future__ import annotations

import math

from ... import BarChart, Click, Collapsible, Grid, Model, Panel, Sparkline, Table, Text, Update, col
from ..page import Ctx, Page
from .charts import WEEK, wave

SERVICES = (("api", "ok"), ("fila", "ok"), ("busca", "lento"), ("e-mail", "ok"))
SECTIONS = ("Resumo", "Serviços", "Carga por dia")


class State(Model):
    open: frozenset = frozenset({"Resumo"})


def stat(title: str, value: str, values: list[float], color: str) -> Panel:
    return Panel(Text(value, style=f"bold {color}"), Sparkline(values, maximum=1, style=color), title=title, grow=1)


def view(s: State, ctx: Ctx):
    cpu, mem, req = wave(ctx.frame, 40), wave(ctx.frame, 40, 2.1), wave(ctx.frame, 40, 4.2)
    services = [[n, st if st == "ok" else f"{st} ({120 + ctx.frame % 80} ms)"] for n, st in SERVICES]

    def section(name: str, summary: str, *body):
        return Collapsible(name, *body, open=name in s.open, summary=summary, id=("section", name))

    return col(
        Grid(stat("CPU", f"{cpu[-1]:.0%}", cpu, "$primary"),
             stat("Memória", f"{2 + mem[-1] * 6:.1f} GB", mem, "$secondary"),
             stat("Requisições/s", f"{int(300 + req[-1] * 900)}", req, "$success"),
             stat("Erros", f"{int(req[-1] * 4)}", [v * 0.2 for v in req], "$error"), columns=4, gap=1),
        section("Resumo", "4 serviços, 1 lento",
                Text("A busca está mais lenta que o normal; os outros serviços respondem bem.", style="$muted")),
        section("Serviços", f"{len(SERVICES)} itens", Table(["serviço", "estado"], services, zebra=True)),
        section("Carga por dia", "7 dias",
                BarChart([(d, round(40 + 30 * math.sin(i))) for i, d in enumerate(WEEK)], maximum=100)),
        Text("enter abre/fecha todas; clique abre uma (Collapsible)", style="$muted"),
        gap=1,
    )


update = Update()


@update.key("enter", " ", help="abre/fecha todas")
def toggle_all(s: State) -> State:
    return s.set(open=frozenset() if s.open else frozenset(SECTIONS))


@update.on(Click, target=("section", str))
def toggle(s: State, msg: Click) -> State:
    return s.set(open=s.open ^ {msg.target[1]})


PAGE = Page("Dashboard", "Visual", "Grid de cartões, dados animados e seções que abrem e fecham", view, '''
Grid(*cartoes, columns=4, gap=1)
Collapsible("Serviços", tabela, open=aberto, summary="4 itens", id="servicos")
''', State(), update)
