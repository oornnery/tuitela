"""Custom components: a class with build() that returns the node tree."""

from __future__ import annotations

from .... import Component, Panel, Progress, Sparkline, Text, col, row
from ...page import Ctx, Page


class Stat(Component):
    """Card with a number, its change and a small chart. Reusable like any library widget."""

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
    """Composition: a component can use other components."""

    def __init__(self, label: str, used: float, **layout) -> None:
        super().__init__(**layout)
        self.label, self.used = label, used

    def build(self):
        color = "$error" if self.used > 0.85 else "$warning" if self.used > 0.6 else "$success"
        return row(Text(self.label, style="$muted", width=10), Progress(self.used, style=color, label=True, grow=1))


def view(_state, ctx: Ctx):
    up = [0.2, 0.3, 0.25, 0.5, 0.6, 0.55, 0.8, 0.9]
    return col(
        row(Stat("Sales", "$12.4k", 0.18, up, grow=1), Stat("Visits", "8,210", 0.05, up[::2] + up[1::2], grow=1),
            Stat("Errors", "37", -0.12, up[::-1], grow=1), gap=1),
        Panel(Quota("disk", 0.42), Quota("memory", 0.71), Quota("cpu", 0.93),
              title="Quota (component inside a Panel)"),
        Text("Library widgets are classes; yours are too. build() runs once per frame.", style="$muted"),
        gap=1,
    )


PAGE = Page("Components", "Basics", "build your own widgets with Component and build()", view, '''
class Stat(Component):
    def __init__(self, title, value, **layout):
        super().__init__(**layout)
        self.title, self.value = title, value

    def build(self):
        return Panel(Text(self.value, style="bold"), title=self.title)
''')
