"""Componentes próprios: uma classe com build() que devolve a árvore de nós."""

from __future__ import annotations

from ... import Component, Panel, Progress, Sparkline, Text, col, row
from ..page import Ctx, Page


class Stat(Component):
    """Cartão com um número, a variação e um minigráfico. Reutilizável como qualquer widget da lib."""

    def __init__(self, title: str, value: str, delta: float, history: list[float], **layout) -> None:
        super().__init__(**layout)
        self.title, self.value, self.delta, self.history = title, value, delta, history

    def build(self):
        up = self.delta >= 0
        return Panel(
            row(Text(self.value, style="bold"), Text(f"  {'▲' if up else '▼'} {abs(self.delta):.0%}",
                                                    style="$success" if up else "$error")),
            Sparkline(self.history, style="$primary" if up else "$error"),
            title=self.title,
        )


class Quota(Component):
    """Composição: um componente pode usar outros componentes."""

    def __init__(self, label: str, used: float, **layout) -> None:
        super().__init__(**layout)
        self.label, self.used = label, used

    def build(self):
        color = "$error" if self.used > 0.85 else "$warning" if self.used > 0.6 else "$success"
        return row(Text(self.label, style="$muted", width=10), Progress(self.used, style=color, label=True, grow=1))


def view(_state, ctx: Ctx):
    up = [0.2, 0.3, 0.25, 0.5, 0.6, 0.55, 0.8, 0.9]
    return col(
        row(Stat("Vendas", "R$ 12,4 mil", 0.18, up, grow=1), Stat("Visitas", "8.210", 0.05, up[::2] + up[1::2], grow=1),
            Stat("Erros", "37", -0.12, up[::-1], grow=1), gap=1),
        Panel(Quota("disco", 0.42), Quota("memória", 0.71), Quota("cpu", 0.93),
              title="Quota (componente dentro de Panel)"),
        Text("Widgets da lib são classes; os seus também. build() roda uma vez por frame.", style="$muted"),
        gap=1,
    )


PAGE = Page("Componentes", "Básico", "crie widgets próprios com Component e build()", view, '''
class Stat(Component):
    def __init__(self, title, value, **layout):
        super().__init__(**layout)
        self.title, self.value = title, value

    def build(self):
        return Panel(Text(self.value, style="bold"), title=self.title)
''')
