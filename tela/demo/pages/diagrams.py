"""Diagramas escritos em texto: fluxograma e sequência, redesenhados enquanto se digita."""

from __future__ import annotations

from ... import Click, Diagram, Field, Model, Panel, Tabs, Text, TextArea, Update, col, row
from ..page import Ctx, Page

SAMPLES = (
    ("Fluxo", """\
fluxo direita
  A[Início] --> B{Pronto?}
  B -->|sim| C(Envia)
  B -.->|não| D((Fim))"""),
    ("Sequência", """\
sequencia
  Cliente -> API: GET /users
  API -> Banco: SELECT
  Banco --> API: linhas
  API --> Cliente: 200 OK
  nota API: cache por 60 s"""),
)
NAMES = tuple(name for name, _ in SAMPLES)
EDITOR_WIDTH = 34
HEIGHT = 16  # altura fixa: o exemplo de código continua visível abaixo


class State(Model):
    sample: int = 0
    source: Field = Field(SAMPLES[0][1], multiline=True)
    selected: str | None = None

    def show(self, sample: int) -> State:
        return self.set(sample=sample, source=Field(SAMPLES[sample][1], multiline=True), selected=None)


def view(s: State, ctx: Ctx):
    editor = Panel(TextArea(s.source, focused=ctx.focused, id="fonte"), title="texto", focused=ctx.focused,
                   width=EDITOR_WIDTH)
    drawing = Panel(Diagram(s.source.value, selected=s.selected, id="desenho"), title="desenho", grow=1)
    return col(
        Tabs(NAMES, s.sample, id="exemplo"),
        row(editor, drawing, gap=1, height=HEIGHT),
        Text("edite o texto: o desenho acompanha · clique num nó para marcar · f2 troca o exemplo", style="$muted"),
        gap=1,
    )


update = Update()


@update.key("f2", help="troca o exemplo")
def next_sample(s: State) -> State:
    return s.show((s.sample + 1) % len(SAMPLES))


@update.on(Click, target=("exemplo", int))
def click_sample(s: State, msg: Click) -> State:
    return s.show(msg.target[1])


@update.on(Click, target=("desenho", str))
def click_node(s: State, msg: Click) -> State:
    return s.set(selected=msg.target[1])


update.bind("source")


PAGE = Page("Diagramas", "Visual", "fluxograma e sequência em texto", view, '''
Diagram("""
fluxo direita
  A[Início] --> B{Decisão}
  B -->|sim| C(Processa)
""", selected=m.no, id="desenho")              # clique: Click(target=("desenho", "B"))
Graph().add(GraphNode("a"), GraphNode("b"), GraphEdge("a", "b"))   # o mesmo, em código
Sequence(("Cliente", "API")).message("Cliente", "API", "GET")
''', State(), update, typing=lambda s: True)
