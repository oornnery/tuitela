"""Diagrams written as text: flowchart and sequence, redrawn while you type."""

from __future__ import annotations

from .... import Click, Diagram, Field, Model, Panel, Tabs, Text, TextArea, Update, col, row
from ...page import Ctx, Page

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
EDITOR_WIDTH = 34
HEIGHT = 16  # fixed height: the code sample stays visible below


class State(Model):
    sample: int = 0
    source: Field = Field(SAMPLES[0][1], multiline=True)
    selected: str | None = None

    def show(self, sample: int) -> State:
        return self.set(sample=sample, source=Field(SAMPLES[sample][1], multiline=True), selected=None)


def view(s: State, ctx: Ctx):
    editor = Panel(TextArea(s.source, focused=ctx.focused, id="source"), title="text", focused=ctx.focused,
                   width=EDITOR_WIDTH)
    drawing = Panel(Diagram(s.source.value, selected=s.selected, id="drawing"), title="drawing", grow=1)
    return col(
        Tabs(NAMES, s.sample, id="sample"),
        row(editor, drawing, gap=1, height=HEIGHT),
        Text("edit the text: the drawing follows · click a node to mark it · f2 switches the sample", style="$muted"),
        gap=1,
    )


update = Update()


@update.key("f2", help="switch sample")
def next_sample(s: State) -> State:
    return s.show((s.sample + 1) % len(SAMPLES))


@update.on(Click, target=("sample", int))
def click_sample(s: State, msg: Click) -> State:
    return s.show(msg.target[1])


@update.on(Click, target=("drawing", str))
def click_node(s: State, msg: Click) -> State:
    return s.set(selected=msg.target[1])


update.bind("source")


PAGE = Page("Diagrams", "Visual", "flowchart and sequence as text", view, '''
Diagram("""
flow right
  A[Start] --> B{Decision}
  B -->|yes| C(Process)
""", selected=m.node, id="drawing")            # click: Click(target=("drawing", "B"))
Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b"))   # the same, in code
Sequence(("Client", "API")).message("Client", "API", "GET")
''', State(), update, typing=lambda s: True)
