"""Dados assíncronos: Resource (carregando, pronto ou falhou) e load(), que roda a busca numa thread."""

from __future__ import annotations

import time

from ... import Button, Click, ListView, Loaded, Model, Panel, Resource, Spinner, Text, Update, col, load, row
from ..page import Ctx, Page, Tick

DELAY = 1.5  # segundos que a busca falsa demora
LANGS = ("Python", "Rust", "Go", "Elixir", "Haskell", "Zig")
PANEL_BORDER = 2  # linhas da moldura do Panel


def fetch(fail: bool) -> tuple[str, ...]:
    """Busca falsa e lenta. Roda numa thread (o App chama funções comuns fora do event loop)."""
    time.sleep(DELAY)
    if fail:
        raise ConnectionError("o servidor não respondeu (falha de propósito)")
    return LANGS


class State(Model):
    data: Resource = Resource.loading()
    started: bool = False
    fail_next: bool = False
    loads: int = 0


def body(s: State, ctx: Ctx):
    if s.data.is_loading:
        return row(Spinner(ctx.frame), Text(" carregando linguagens…", style="$muted"))
    if s.data.error is not None:
        return col(Text(f"falhou: {s.data.error}", style="$error"), Text("aperte r para tentar de novo",
                                                                        style="$muted"))
    return ListView(s.data.value, -1, focused=False)


def view(s: State, ctx: Ctx):
    armed = "a próxima carga vai falhar" if s.fail_next else "a próxima carga vai dar certo"
    return col(
        Panel(body(s, ctx), title=f"Resource · {s.data.status}", height=len(LANGS) + PANEL_BORDER),
        row(Button("Recarregar (r)", variant="primary", id="recarregar"), Text(" "),
            Button("Falhar a próxima (f)", variant="error", id="falhar")),
        Text(f"{armed} · cargas feitas: {s.loads}", style="$muted"),
        gap=1,
    )


def start(s: State):
    fresh = s.set(data=Resource.loading(), started=True, fail_next=False, loads=s.loads + 1)
    return fresh, load(lambda: fetch(s.fail_next), "linguas")


update = Update()


@update.on(Tick, when=lambda s: not s.started)
def first_load(s: State):
    return start(s)  # a página carrega no primeiro passo depois de aberta


@update.key("r", help="recarrega", when=lambda s: not s.data.is_loading)
def reload(s: State):
    return start(s)


@update.key("f", help="falha a próxima")
def arm_failure(s: State) -> State:
    return s.set(fail_next=not s.fail_next)


@update.on(Click, target="recarregar", when=lambda s: not s.data.is_loading)
def click_reload(s: State):
    return start(s)


@update.on(Click, target="falhar")
def click_fail(s: State) -> State:
    return arm_failure(s)


@update.on(Loaded, tag="linguas")
def loaded(s: State, msg: Loaded) -> State:
    return s.set(data=msg.resource)


PAGE = Page("Dados assíncronos", "App", "Resource e load(): carregando, pronto ou falhou", view, '''
return m.set(dados=Resource.loading()), load(buscar, "dados")   # numa thread
@update.on(Loaded, tag="dados")    # m.set(dados=msg.resource)
m.dados.is_loading / m.dados.value / m.dados.error             # na view
''', State(), update)
