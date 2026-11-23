"""Pomodoro: relógio grande, barra em gradiente e ciclos de foco e pausa.

    uv run python examples/pomodoro.py

Mostra: assinatura every() que só roda com o relógio ligado, BigText, Progress com gradiente,
Slider para ajustar a duração e toast no fim de cada ciclo.
"""

from __future__ import annotations

from dataclasses import dataclass

from tela import (
    App,
    BigText,
    Footer,
    Header,
    Key,
    Model,
    Panel,
    Progress,
    Slider,
    Text,
    Update,
    center,
    col,
    every,
    quit,
    row,
    slide,
    toast,
)

MIN_MINUTES, MAX_MINUTES = 1, 60
PAUSE_MINUTES = 5


@dataclass(frozen=True)
class Second:
    pass


class Pomodoro(Model):
    minutes: float = 25
    left: int = 25 * 60  # segundos que faltam
    running: bool = False
    resting: bool = False
    done: int = 0  # ciclos de foco concluídos

    @property
    def total(self) -> int:
        return int((PAUSE_MINUTES if self.resting else self.minutes) * 60)


update = Update()


def subscriptions(m: Pomodoro):
    return [every(1, Second())] if m.running else []


@update.on(Second)
def second(m: Pomodoro):
    if m.left > 1:
        return m.set(left=m.left - 1)
    if m.resting:
        return m.set(resting=False, left=int(m.minutes * 60), running=False), toast("Pausa acabou", "info", "Pomodoro")
    return (m.set(resting=True, left=PAUSE_MINUTES * 60, done=m.done + 1),
            toast(f"Ciclo {m.done + 1} concluído: hora da pausa", "success", "Pomodoro"))


@update.key(" ", "enter", help="inicia/pausa")
def toggle(m: Pomodoro) -> Pomodoro:
    return m.set(running=not m.running)


@update.key("r", help="reinicia")
def reset(m: Pomodoro) -> Pomodoro:
    return m.set(left=m.total, running=False)


@update.key("left", "right", "h", "l", help="duração", when=lambda m: not m.running and not m.resting)
def duration(m: Pomodoro, key: Key) -> Pomodoro:
    minutes = slide(m.minutes, key, minimum=MIN_MINUTES, maximum=MAX_MINUTES)
    return m.set(minutes=minutes, left=int(minutes * 60))


update.key("q", help="sai")(quit)


def view(m: Pomodoro):
    colors = ("$success", "$primary") if m.resting else ("$primary", "$secondary")
    clock = f"{m.left // 60:02d}:{m.left % 60:02d}"
    state = "pausa" if m.resting else "foco"
    body = col(
        center(BigText(clock, colors=colors)),
        Progress(1 - m.left / m.total, gradient=colors, fill="█", empty="░"),
        row(Text("duração ", style="$muted"),
            Slider(m.minutes, minimum=MIN_MINUTES, maximum=MAX_MINUTES, focused=not m.running, grow=1),
            Text(" min", style="$muted")),
        Text(f"{'rodando' if m.running else 'parado'} · {state} · ciclos concluídos: {m.done}", style="$muted",
             align="center"),
        gap=1,
    )
    return col(
        Header("pomodoro", state, right=f"{m.done} ciclos"),
        center(Panel(body, title=state.capitalize(), focused=m.running, padding=(1, 3), width=60), grow=1),
        Footer(update, model=m),
        gap=1,
    )


if __name__ == "__main__":
    App(Pomodoro(), update, view, subscriptions=subscriptions, theme_key="ctrl+t", border="square").run()
