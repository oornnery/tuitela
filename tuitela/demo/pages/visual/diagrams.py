"""Diagrams written as text (flowchart and sequence, redrawn while you type) or built in code: a Graph drawn by
GraphView and a Sequence drawn by SequenceView."""

from __future__ import annotations

from .... import (
    Code,
    Col,
    Diagram,
    Field,
    Graph,
    GraphEdge,
    GraphNode,
    GraphView,
    Model,
    Panel,
    Row,
    Sequence,
    SequenceView,
    Tabs,
    Text,
    TextArea,
    Update,
)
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
GRAPH = Graph(direction="right").add(
    GraphNode("draft", "Draft"), GraphNode("review", "Review", shape="diamond"),
    GraphNode("done", "Done", shape="round"), GraphEdge("draft", "review"), GraphEdge("review", "done", "ok"),
    GraphEdge("review", "draft", "fix", kind="dotted"))
CALLS = (Sequence(("App", "Worker")).message("App", "Worker", "start").note("Worker", "runs in a thread")
         .reply("Worker", "App", "done"))
# (tab name, the code shown beside the drawing): the diagrams above, as they are built
BUILT = (
    ("Graph()", """\
Graph(direction="right").add(
  GraphNode("draft", "Draft"),
  GraphNode("review", "Review",
            shape="diamond"),
  GraphNode("done", "Done",
            shape="round"),
  GraphEdge("draft", "review"),
  GraphEdge("review", "done", "ok"),
  GraphEdge("review", "draft", "fix",
            kind="dotted"))"""),
    ("Sequence()", """\
Sequence(("App", "Worker"))
  .message("App", "Worker", "start")
  .note("Worker", "runs in a thread")
  .reply("Worker", "App", "done")"""),
)
NAMES = (*(name for name, _ in SAMPLES), *(name for name, _ in BUILT))
EDITOR_WIDTH = "35%"  # the drawing gets the rest
CODE_WIDTH = "45%"  # the code of a diagram built in code needs more columns than the text of a written one
WRITTEN_HINT = "edit the text: the drawing follows · click a node to mark it · f2 switches the sample"
BUILT_HINT = "built in code · ←/→ and enter, or a click, mark a node · f2 switches the sample"
HEIGHT = 16  # fixed height: the code sample stays visible below


class State(Model):
    sample: int = 0
    source: Field = Field(SAMPLES[0][1], multiline=True)
    selected: str | None = None

    @property
    def written(self) -> bool:
        """The open tab is a diagram written as text (the others are built in code)."""
        return self.sample < len(SAMPLES)

    def show(self, sample: int) -> State:
        source = SAMPLES[sample][1] if sample < len(SAMPLES) else self.source.value
        return self.set(sample=sample, source=Field(source, multiline=True), selected=None)


def show_sample(s: State, sample: int) -> State:
    return s.show(sample)


def mark(s: State, node: str) -> State:
    return s.set(selected=node)


def built(s: State):
    """The code of a diagram built with the classes, and its view."""
    name, code = BUILT[s.sample - len(SAMPLES)]
    with Panel(title="code", width=CODE_WIDTH):
        yield Code(code, "python", line_numbers=False)
    with Panel(title="GraphView" if name == "Graph()" else "SequenceView", grow=1):
        if name == "Graph()":
            yield GraphView(GRAPH, selected=s.selected, on_select=mark)
        else:
            yield SequenceView(CALLS, selected=s.selected, on_select=mark)


def view(s: State):
    with Col(gap=1):
        yield Tabs(NAMES, s.sample, on_change=show_sample)
        with Row(gap=1, height=HEIGHT):
            if s.written:
                with Panel(title="text", width=EDITOR_WIDTH):
                    yield TextArea(s.source)
                with Panel(title="drawing", grow=1):
                    yield Diagram(s.source.value, selected=s.selected, on_select=mark)
            else:
                yield from built(s)
        yield Text(WRITTEN_HINT if s.written else BUILT_HINT, style="$muted")


update = Update()


@update.key("f2", help="switch sample")
def next_sample(s: State) -> State:
    return s.show((s.sample + 1) % len(NAMES))


PAGE = Page("Diagrams", "Visual", "flowchart and sequence as text", view, '''
Diagram("""
flow right
  A[Start] --> B{Decision}
  B -->|yes| C(Process)
""", selected=m.node, on_select=mark)     # mark(m, "B"): a click or ←/→ and enter
GraphView(Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b")))  # in code
SequenceView(Sequence(("Client", "API")).message("Client", "API", "GET"))
''', State(), update)
