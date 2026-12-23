"""Dataflow toy on the node editor: numbers flow through operations into results.

Every time a wire or a number changes, the values are recomputed in topological order and shown in each box; a box
with an input left open says which one it needs.

Shows: a `NodeEditor` over a state in the model, its one `on_change` callback, and undo as a tuple of earlier graphs.

Keys: n, a, m, x, r add a box · tab select · arrows move · c connect · delete remove · +/- change a number ·
u undo · o arrange. The mouse drags boxes, and wires from one port to another.

    uv run python examples/pipeline.py
"""

import itertools
import operator
from collections.abc import Callable

from tuitela import App, Footer, Header, Help, Model, Panel, Update
from tuitela.graphics.nodes import Edit, NodeBox, NodeEditor, NodeEditorState, Wire, box_rect

# kind -> (title, inputs, function of the input values); "number" boxes hold their own value
OPERATIONS: dict[str, tuple[str, tuple[str, ...], Callable[..., int]]] = {
    "add": ("Add", ("a", "b"), operator.add),
    "mul": ("Multiply", ("a", "b"), operator.mul),
    "neg": ("Negate", ("x",), operator.neg),
}
STEP_X, STEP_Y = 14, 5  # cells between the places tried for a new box
ACROSS = 5  # places tried on each row, from the left edge of what is on screen
UNDO_LIMIT = 100  # changes that `u` can take back
BOX_KEYS = "n number · a add · m multiply · x negate · r result"
KEYS = (("tab", "select"), ("c", "connect"), ("del", "remove"), ("+/-", "number"), ("u", "undo"), ("o", "arrange"))
ALWAYS = (("?", "help"), ("q", "quit"))


class Graph(Model):
    """What undo brings back: the boxes, their wires and what each box holds."""

    boxes: tuple[NodeBox, ...] = ()
    wires: tuple[Wire, ...] = ()
    numbers: tuple[tuple[str, int], ...] = ()  # (box id, value) of the number boxes
    kinds: tuple[tuple[str, str], ...] = ()  # (box id, kind)


class Pipeline(Model):
    editor: NodeEditorState = NodeEditorState()
    numbers: tuple[tuple[str, int], ...] = ()
    kinds: tuple[tuple[str, str], ...] = ()
    serial: int = 0
    status: str = ""
    kept: Graph = Graph()  # the graph after the last change
    past: tuple[Graph, ...] = ()  # the ones before it, newest last

    @property
    def graph(self) -> Graph:
        return Graph(boxes=self.editor.boxes, wires=self.editor.wires, numbers=self.numbers, kinds=self.kinds)


def kind_of(m: Pipeline, box_id: str) -> str:
    return dict(m.kinds)[box_id]


def title_of(m: Pipeline, box_id: str) -> str:
    kind = kind_of(m, box_id)
    return OPERATIONS[kind][0] if kind in OPERATIONS else kind.capitalize()


# ---------------------------------------------------------------- values


def evaluate(m: Pipeline) -> dict[str, int | None]:
    """Value of each box, in topological order; None when an input is not wired."""
    numbers = dict(m.numbers)
    values: dict[str, int | None] = {}
    for box_id in m.editor.order():
        box = m.editor.box(box_id)
        args = [m.editor.wire_into(box_id, port) for port in box.inputs]
        given = [values.get(w.source) if w is not None else None for w in args]
        kind = kind_of(m, box_id)
        if kind == "number":
            values[box_id] = numbers[box_id]
        elif None in given:
            values[box_id] = None
        elif kind == "result":
            values[box_id] = given[0]
        else:
            values[box_id] = OPERATIONS[kind][2](*given)
    return values


def body(m: Pipeline, box: NodeBox, value: int | None) -> str:
    """The value of a box, the inputs it still needs, or `= ?` when a box before it has no value."""
    missing = [port for port in box.inputs if m.editor.wire_into(box.id, port) is None]
    if missing:
        return f"needs {', '.join(missing)}"
    return "= ?" if value is None else f"= {value}"


def refresh(m: Pipeline) -> Pipeline:
    """Write each value into its box body."""
    values = evaluate(m)
    return m.set(editor=m.editor.set(boxes=tuple(b.set(body=(body(m, b, values[b.id]),)) for b in m.editor.boxes)))


def graph_changed(m: Pipeline, status: str) -> Pipeline:
    """Recompute, and keep the graph as it was before the change for `u`."""
    m = refresh(m)
    return m.set(past=(*m.past, m.kept)[-UNDO_LIMIT:], kept=m.graph, status=status)


# ---------------------------------------------------------------- boxes


def free_place(editor: NodeEditorState, box: NodeBox) -> NodeBox:
    """`box` at the first free place of what is on screen, or below it when the screen is full."""
    taken = [box_rect(b) for b in editor.boxes]
    left, top = editor.scroll
    for place in itertools.count():  # ends: the boxes are finite and the rows are not
        row, column = divmod(place, ACROSS)
        placed = box.set(at=(left + 1 + column * STEP_X, top + 1 + row * STEP_Y))
        overlaps = (box_rect(placed).intersect(r) for r in taken)
        if not any(r.w > 0 and r.h > 0 for r in overlaps):
            break
    return placed


def add_box(m: Pipeline, kind: str) -> Pipeline:
    box_id = f"{kind}{m.serial}"
    m = m.set(kinds=(*m.kinds, (box_id, kind)), serial=m.serial + 1)
    title = title_of(m, box_id)
    if kind == "number":
        box = NodeBox(box_id, title, outputs=("out",))
        m = m.set(numbers=(*m.numbers, (box_id, 1)))
    elif kind == "result":
        box = NodeBox(box_id, title, inputs=("in",))
    else:
        box = NodeBox(box_id, title, inputs=OPERATIONS[kind][1], outputs=("out",))
    box = box.set(body=(body(m, box, None),))  # its full size, to find a place for it
    editor = m.editor.add(free_place(m.editor, box)).set(selected=box_id)
    return graph_changed(m.set(editor=editor.follow(box_id)), f"added {title}")


def starter() -> Pipeline:
    """(3 + 4) negated in one result and doubled in the other."""
    m = Pipeline()
    for kind in ("number", "number", "add", "neg", "result", "number", "mul", "result"):
        m = add_box(m, kind)
    editor = m.editor
    for wire in (Wire("number0", "out", "add2", "a"), Wire("number1", "out", "add2", "b"),
                 Wire("add2", "out", "neg3", "x"), Wire("neg3", "out", "result4", "in"),
                 Wire("add2", "out", "mul6", "a"), Wire("number5", "out", "mul6", "b"),
                 Wire("mul6", "out", "result7", "in")):
        editor = editor.connect(wire)
    numbers = (("number0", 3), ("number1", 4), ("number5", 2))
    m = refresh(m.set(editor=editor, numbers=numbers))
    m = m.set(editor=m.editor.arranged().set(selected=None))
    return m.set(kept=m.graph, past=(), status="")


# ---------------------------------------------------------------- changes

update = Update()


@update.key("n", help="add a number")
def new_number(m: Pipeline) -> Pipeline:
    return add_box(m, "number")


@update.key("a", help="add an addition")
def new_addition(m: Pipeline) -> Pipeline:
    return add_box(m, "add")


@update.key("m", help="add a multiplication")
def new_multiplication(m: Pipeline) -> Pipeline:
    return add_box(m, "mul")


@update.key("x", help="add a negation")
def new_negation(m: Pipeline) -> Pipeline:
    return add_box(m, "neg")


@update.key("r", help="add a result")
def new_result(m: Pipeline) -> Pipeline:
    return add_box(m, "result")


@update.key("+", "-", help="change the selected number")
def change_number(m: Pipeline, key) -> Pipeline:
    selected = m.editor.selected
    if not isinstance(selected, str) or kind_of(m, selected) != "number":
        return m.set(status="select a Number box first (tab)")
    step = 1 if key.name == "+" else -1
    numbers = tuple((i, v + step if i == selected else v) for i, v in m.numbers)
    return graph_changed(m.set(numbers=numbers), f"Number is now {dict(numbers)[selected]}")


@update.key("u", help="undo")
def undo(m: Pipeline) -> Pipeline:
    if not m.past:
        return m.set(status="nothing to undo")
    back = m.past[-1]
    editor = m.editor.set(boxes=back.boxes, wires=back.wires, selected=None)
    return m.set(editor=editor, numbers=back.numbers, kinds=back.kinds, kept=back, past=m.past[:-1], status="undone")


@update.key("o", help="arrange the boxes")
def arrange(m: Pipeline) -> Pipeline:
    return graph_changed(m.set(editor=m.editor.arranged().set(scroll=(0, 0))), "arranged")


def told(m: Pipeline, change: Edit) -> str:
    """The change in the words on the screen: the titles of the boxes, not their ids."""
    if change.wire is None:
        return f"{change.kind} {title_of(m, str(change.box))}"
    wire = f"{title_of(m, change.wire.source)} → {title_of(m, change.wire.target)} ({change.wire.input})"
    return f"{wire} would make a loop" if change.kind == "refused" else f"{change.kind} {wire}"


def placed(graph: Graph, places: dict) -> Graph:
    """The same graph with its boxes where they are now: undo keeps a box where it was moved to."""
    return graph.set(boxes=tuple(b.set(at=places.get(b.id, b.at)) for b in graph.boxes))


def changed(m: Pipeline, change: Edit) -> Pipeline:
    """A wire or a box changed (already applied to `m.editor`): forget removed boxes and recompute."""
    if change.kind == "moved":
        places = {b.id: b.at for b in m.editor.boxes}
        past = tuple(placed(graph, places) for graph in m.past)
        while past and past[-1] == m.graph:  # it was only an arrangement: nothing left to undo
            past = past[:-1]
        return m.set(kept=m.graph, past=past)
    status = told(m, change)
    if change.kind == "refused":
        return m.set(status=status)
    alive = {b.id for b in m.editor.boxes}
    m = m.set(numbers=tuple(n for n in m.numbers if n[0] in alive), kinds=tuple(k for k in m.kinds if k[0] in alive))
    return graph_changed(m, status)


# ---------------------------------------------------------------- view


def counted(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def view(m: Pipeline):
    counts = f"{counted(len(m.editor.boxes), 'box', 'boxes')} · {counted(len(m.editor.wires), 'wire', 'wires')}"
    yield Header("pipeline", m.status, right=counts)
    with Panel(title="dataflow", subtitle=BOX_KEYS, grow=1):
        yield NodeEditor(m.editor, on_change=changed, grow=1)
    yield Footer(m.editor.hints() if m.editor.connecting else KEYS, Help(ALWAYS, wrap=False))


if __name__ == "__main__":
    App(starter(), update, view).run()
