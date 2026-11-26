"""Custom components: a class with build() that returns the node tree, or yields it."""

from __future__ import annotations

from .... import Col, Panel, Progress, Row, Sparkline, Text
from ....widget import Component
from ...page import Page


class Stat(Component):
    """Card with a number, its change and a small chart. Reusable like any library widget."""

    def __init__(self, title: str, value: str, delta: float, history: list[float], **layout) -> None:
        super().__init__(**layout)
        self.title, self.value, self.delta, self.history = title, value, delta, history

    def build(self):  # build may yield its nodes; `with` fills a container
        up = self.delta >= 0
        with Panel(title=self.title):
            with Row():
                yield Text(self.value, style="bold")
                yield Text(f"  {'▲' if up else '▼'} {abs(self.delta):.0%}", style="$success" if up else "$error")
            yield Sparkline(self.history, style="$primary" if up else "$error")


class Quota(Component):
    """Composition: a component can use other components."""

    def __init__(self, label: str, used: float, **layout) -> None:
        super().__init__(**layout)
        self.label, self.used = label, used

    def build(self):
        color = "$error" if self.used > 0.85 else "$warning" if self.used > 0.6 else "$success"
        with Row():
            yield Text(self.label, style="$muted", width=10)
            yield Progress(self.used, style=color, label=True, grow=1)


def view(_state):
    up = [0.2, 0.3, 0.25, 0.5, 0.6, 0.55, 0.8, 0.9]
    with Col(gap=1):
        with Row(gap=1):
            yield Stat("Sales", "$12.4k", 0.18, up, grow=1)
            yield Stat("Visits", "8,210", 0.05, up[::2] + up[1::2], grow=1)
            yield Stat("Errors", "37", -0.12, up[::-1], grow=1)
        with Panel(title="Quota (component inside a Panel)"):
            yield Quota("disk", 0.42)
            yield Quota("memory", 0.71)
            yield Quota("cpu", 0.93)
        yield Text("Library widgets are classes; yours are too. build() runs once per frame.", style="$muted")


PAGE = Page("Components", "Basics", "build your own widgets with Component and build()", view, '''
class Stat(Component):
    def __init__(self, title, value, **layout):
        super().__init__(**layout)
        self.title, self.value = title, value

    def build(self):
        return Panel(Text(self.value, style="bold"), title=self.title)


class Trend(Component):                   # the same, written with yield
    def build(self):
        with Panel(title=self.title):
            yield Text(self.value, style="bold")
            if self.history:
                yield Sparkline(self.history)
''')
