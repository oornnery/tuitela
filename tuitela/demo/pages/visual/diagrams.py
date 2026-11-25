"""Diagrams written as text: flowchart and sequence, redrawn while you type."""

from __future__ import annotations

from .... import Col, Diagram, Field, Model, Panel, Row, Tabs, Text, TextArea, Update
from ...page import Page

SAMPLES = (
    ("Flow", """\
flow right
  A[Start] --> B{Ready?}
  B -->|yes| C(Send)
  B -.->|no| D((End))"""),
    ("Sequence", """\
sequence
  Client -> API: GET /users
  API -> Database: SELECT
  Database --> API: rows
  API --> Client: 200 OK
  note API: cached for 60 s"""),
)
NAMES = tuple(name for name, _ in SAMPLES)
EDITOR_WIDTH = "35%"  # the drawing gets the rest
HEIGHT = 16  # fixed height: the code sample stays visible below


class State(Model):
    sample: int = 0
    source: Field = Field(SAMPLES[0][1], multiline=True)
    selected: str | None = None

    def show(self, sample: int) -> State:
        return self.set(sample=sample, source=Field(SAMPLES[sample][1], multiline=True), selected=None)


def show_sample(s: State, sample: int) -> State:
    return s.show(sample)


def mark(s: State, node: str) -> State:
    return s.set(selected=node)


def view(s: State):
    with Col(gap=1):
        yield Tabs(NAMES, s.sample, on_change=show_sample)
        with Row(gap=1, height=HEIGHT):
            with Panel(title="text", width=EDITOR_WIDTH):
                yield TextArea(s.source)
            with Panel(title="drawing", grow=1):
                yield Diagram(s.source.value, selected=s.selected, on_select=mark)
        yield Text("edit the text: the drawing follows · click a node to mark it · f2 switches the sample",
                   style="$muted")


update = Update()


@update.key("f2", help="switch sample")
def next_sample(s: State) -> State:
    return s.show((s.sample + 1) % len(SAMPLES))


PAGE = Page("Diagrams", "Visual", "flowchart and sequence as text", view, '''
Diagram("""
flow right
  A[Start] --> B{Decision}
  B -->|yes| C(Process)
""", selected=m.node, on_select=mark)     # mark(m, "B"): a click or ←/→ and enter
Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b"))   # the same, in code
Sequence(("Client", "API")).message("Client", "API", "GET")
''', State(), update)
