"""Log ao vivo: uma assinatura every() que só roda com a página aberta, e um Viewport grudado no fim."""

from __future__ import annotations

from dataclasses import dataclass

from ... import Model, Panel, Text, Update, Viewport, col, every
from ..page import Ctx, Page

EVERY = 0.4
MAX_LINES = 500
LEVELS = (("INFO", "$primary"), ("INFO", "$primary"), ("DEBUG", "$muted"), ("WARN", "$warning"), ("ERROR", "$error"))
COLORS = dict(LEVELS)
EVENTS = ("pedido recebido", "cache atualizado", "usuário entrou", "tarefa concluída", "conexão lenta",
          "nova versão disponível", "arquivo salvo", "tentativa de login falhou")


@dataclass(frozen=True)
class NewLine:
    pass


class State(Model):
    lines: tuple[tuple[str, str, str], ...] = ()  # (hora, nível, texto)
    count: int = 0
    paused: bool = False
    scroll: int = 0


def make_line(n: int) -> tuple[str, str, str]:
    level, _ = LEVELS[(n * 7) % len(LEVELS)]
    return f"{n // 3600:02d}:{n // 60 % 60:02d}:{n % 60:02d}", level, EVENTS[(n * 5) % len(EVENTS)]


def view(s: State, ctx: Ctx):
    lines = [Text((f"{t} ", "$muted"), (f"{lvl:<6}", f"bold {COLORS[lvl]}"), msg, wrap=False)
             for t, lvl, msg in s.lines]
    body = col(*lines) if lines else Text("esperando linhas…", style="$muted")
    return Panel(Viewport(body, s.scroll, anchor="bottom"),
                 title=f"{len(s.lines)} linhas · {'pausado' if s.paused else 'ao vivo'}", focused=ctx.focused, grow=1)


update = Update()


@update.on(NewLine)
def new_line(s: State) -> State:
    return s.set(lines=(s.lines + (make_line(s.count),))[-MAX_LINES:], count=s.count + 1)


@update.key(" ", help="pausa/continua")
def pause(s: State) -> State:
    return s.set(paused=not s.paused)


@update.key("c", help="limpa")
def clear(s: State) -> State:
    return s.set(lines=(), scroll=0)


@update.key("up", "k", help="rola")
def up(s: State) -> State:
    return s.set(scroll=s.scroll + 1)


@update.key("down", "j")
def down(s: State) -> State:
    return s.set(scroll=max(0, s.scroll - 1))


PAGE = Page("Log ao vivo", "App", "assinatura every() + Viewport grudado no fim", view, '''
App(..., subscriptions=lambda m: [every(0.4, NovaLinha())] if m.ao_vivo else [])
Viewport(col(*linhas), m.rolagem, anchor="bottom")    # 0 = mostra o fim
''', State(), update, subscriptions=lambda s: [] if s.paused else [every(EVERY, NewLine())])
