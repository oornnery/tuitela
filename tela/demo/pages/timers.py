"""Tempo: Stopwatch e Countdown com uma assinatura da página, Gauge e Heatmap."""

from __future__ import annotations

from dataclasses import dataclass

from ... import (
    BigText,
    Button,
    Click,
    Countdown,
    Gauge,
    Heatmap,
    Model,
    Panel,
    Stopwatch,
    Text,
    Update,
    col,
    every,
    format_duration,
    row,
)
from ..page import Ctx, Page

STEP = 0.1  # segundos entre dois Pulse
COUNTDOWN = 10.0
WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
WEEKS = 16
HEAT_PERIOD = 9  # o padrão do mapa se repete a cada 9 dias
HEAT_STRIDE = 5  # embaralha os valores para o mapa não parecer uma escada
HEAT = tuple(tuple((week * len(WEEKDAYS) + day) * HEAT_STRIDE % HEAT_PERIOD for week in range(WEEKS))
             for day in range(len(WEEKDAYS)))


@dataclass(frozen=True)
class Pulse:
    """Um passo do relógio desta página (vem de `every`, só enquanto algo está rodando)."""


class State(Model):
    watch: Stopwatch = Stopwatch()
    timer: Countdown = Countdown(COUNTDOWN)


def view(s: State, ctx: Ctx):
    state = "rodando" if s.watch.running else "parado"
    left = "acabou!" if s.timer.done else f"faltam {format_duration(s.timer.remaining)}"
    return col(
        row(
            Panel(BigText(format_duration(s.watch.elapsed)), Text(state, style="$muted"),
                  row(Button("Iniciar/Pausar (espaço)", id="cronometro"), Text(" "), Button("Zerar (r)", id="zerar")),
                  title="Stopwatch", grow=1),
            Panel(Gauge(s.timer.ratio, label="passou", style="$error" if s.timer.done else "$warning"),
                  Text(left, style="bold"), Button("Contagem (c)", id="contagem"),
                  title=f"Countdown de {COUNTDOWN:.0f}s", width=26),
            gap=1,
        ),
        Panel(row(Text("\n".join(WEEKDAYS), style="$muted"), Text(" "), Heatmap(HEAT)),
              title="Heatmap (uma coluna por semana)"),
        gap=1,
    )


def subscriptions(s: State) -> list:
    return [every(STEP, Pulse())] if s.watch.running or s.timer.running else []


update = Update()


@update.on(Pulse)
def pulse(s: State) -> State:
    return s.set(watch=s.watch.tick(STEP), timer=s.timer.tick(STEP))


@update.key(" ", help="inicia/pausa")
def toggle_watch(s: State) -> State:
    return s.set(watch=s.watch.toggle())


@update.key("c", help="contagem")
def toggle_timer(s: State) -> State:
    return s.set(timer=s.timer.reset().start() if s.timer.done else s.timer.toggle())


@update.key("r", help="zera")
def reset(s: State) -> State:
    return s.set(watch=s.watch.reset(), timer=s.timer.reset())


@update.on(Click, target="cronometro")
def click_watch(s: State) -> State:
    return toggle_watch(s)


@update.on(Click, target="zerar")
def click_reset(s: State) -> State:
    return reset(s)


@update.on(Click, target="contagem")
def click_timer(s: State) -> State:
    return toggle_timer(s)


PAGE = Page("Tempo", "Visual", "Stopwatch, Countdown, Gauge e Heatmap", view, '''
subscriptions=lambda m: [every(0.1, Pulse())] if m.relogio.running else []
m.set(relogio=m.relogio.tick(0.1))    Text(format_duration(m.relogio.elapsed))
Gauge(m.contagem.ratio, label="passou")    Heatmap({date(2024, 1, 1): 3})
''', State(), update, subscriptions=subscriptions)
