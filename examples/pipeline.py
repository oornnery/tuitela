"""Dataflow toy on the node editor: numbers flow through operations into results.

Every time a wire or a number changes, the values are recomputed in topological order and shown in each box.

    uv run python examples/pipeline.py
"""

from tuitela import App, Model, Panel, Text, Update, col, quit
from tuitela.graphics.nodes import NodeBox, NodeEditor, NodeEditorState, Wire

# kind -> (title, inputs, function of the input values); "number" boxes hold their own value
OPERATIONS = {
    "add": ("Add", ("a", "b"), lambda a, b: a + b),
    "mul": ("Multiply", ("a", "b"), lambda a, b: a * b),
    "neg": ("Negate", ("x",), lambda x: -x),
}
NEW_AT = (2, 1)  # where new boxes appear (arrange with "o")


class Pipeline(Model):
    editor: NodeEditorState = NodeEditorState(id="editor")
    numbers: tuple[tuple[str, int], ...] = ()  # (box id, value) of the number boxes
    kinds: tuple[tuple[str, str], ...] = ()  # (box id, kind)
    serial: int = 0
    status: str = "n number · a add · m multiply · x negate · r result · o arrange · +/- change a number"


def kind_of(m: Pipeline, box_id: str) -> str:
    return dict(m.kinds)[box_id]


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


def refresh(m: Pipeline) -> Pipeline:
    """Write each value into its box body."""
    values = evaluate(m)
    boxes = tuple(b.set(body=(f"= {'?' if values[b.id] is None else values[b.id]}",)) for b in m.editor.boxes)
    return m.set(editor=m.editor.set(boxes=boxes))


def add_box(m: Pipeline, kind: str) -> Pipeline:
    box_id = f"{kind}{m.serial}"
    if kind == "number":
        box = NodeBox(box_id, "Number", at=NEW_AT, outputs=("out",))
        m = m.set(numbers=m.numbers + ((box_id, 1),))
    elif kind == "result":
        box = NodeBox(box_id, "Result", at=NEW_AT, inputs=("in",))
    else:
        title, inputs, _ = OPERATIONS[kind]
        box = NodeBox(box_id, title, at=NEW_AT, inputs=inputs, outputs=("out",))
    editor = m.editor.add(box).set(selected=box_id)
    return refresh(m.set(editor=editor, kinds=m.kinds + ((box_id, kind),), serial=m.serial + 1,
                         status=f"added {box.title}"))


def starter() -> Pipeline:
    m = Pipeline()
    for kind in ("number", "number", "add", "neg", "result"):
        m = add_box(m, kind)
    editor = m.editor
    for wire in (Wire("number0", "out", "add2", "a"), Wire("number1", "out", "add2", "b"),
                 Wire("add2", "out", "neg3", "x"), Wire("neg3", "out", "result4", "in")):
        editor = editor.connect(wire)
    numbers = (("number0", 3), ("number1", 4))
    return refresh(m.set(editor=editor.arranged().set(selected=None), numbers=numbers, status="ready"))


update = Update()
update.key("q", help="quit")(quit)

KEYS = {"n": "number", "a": "add", "m": "mul", "x": "neg", "r": "result"}


@update.key(*KEYS, help="add a box")
def new_box(m: Pipeline, key) -> Pipeline:
    return add_box(m, KEYS[key.name])


@update.key("o", help="arrange")
def arrange(m: Pipeline) -> Pipeline:
    return m.set(editor=m.editor.arranged(), status="arranged")


@update.key("+", "-", help="change the selected number")
def change_number(m: Pipeline, key):
    selected = m.editor.selected
    if not isinstance(selected, str) or kind_of(m, selected) != "number":
        return None
    step = 1 if key.name == "+" else -1
    numbers = tuple((i, v + step if i == selected else v) for i, v in m.numbers)
    return refresh(m.set(numbers=numbers, status=f"{selected} = {dict(numbers)[selected]}"))


@update.fallback
def edit(m: Pipeline, msg):
    if not m.editor.handles(msg):
        return None
    editor = m.editor.handle(msg)
    change = editor.change
    if change is None or change.kind == "moved":
        return m.set(editor=editor)
    if change.kind == "refused":
        return m.set(editor=editor, status=change.reason)
    gone = {b.id for b in m.editor.boxes} - {b.id for b in editor.boxes}
    m = m.set(editor=editor, numbers=tuple(n for n in m.numbers if n[0] not in gone),
              kinds=tuple(k for k in m.kinds if k[0] not in gone))
    return refresh(m.set(status=f"{change.kind}: {change.wire or change.box}"))


def view(m: Pipeline):
    return col(
        Panel(NodeEditor(m.editor, grow=1), title="pipeline", focused=True, grow=1),
        Text(m.status, style="$primary"),
        update.help(),
    )


if __name__ == "__main__":
    App(starter(), update, view).run()
