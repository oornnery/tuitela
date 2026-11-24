"""Node editor: boxes with ports, wires dragged from an output to an input, keyboard wiring."""

from __future__ import annotations

from .... import Model, Panel, Text, Update, col
from ....graphics.nodes import NodeBox, NodeEditor, NodeEditorState, Wire
from ...page import Ctx, Page

EDITOR_HEIGHT = 16
HINT = ("drag a title to move · drag out ○ → in ○ to wire · drag the canvas to pan · click to select\n"
        "tab select · arrows move · c wire from the keyboard (tab target, ↑↓ input, enter) · del remove · "
        "o arrange")

BOXES = (
    NodeBox("read", "Read CSV", at=(1, 1), outputs=("rows",), body=("sales.csv",)),
    NodeBox("filter", "Filter", at=(22, 1), inputs=("rows",), outputs=("kept", "dropped"), body=("year ≥ 2020",)),
    NodeBox("group", "Group by", at=(46, 1), inputs=("rows",), outputs=("groups",), body=("region",)),
    NodeBox("log", "Log", at=(46, 9), inputs=("rows",)),
    NodeBox("chart", "Bar chart", at=(68, 4), inputs=("data", "labels")),
)
WIRES = (
    Wire("read", "rows", "filter", "rows"),
    Wire("filter", "kept", "group", "rows"),
    Wire("filter", "dropped", "log", "rows"),
    Wire("group", "groups", "chart", "data"),
)


def describe(editor: NodeEditorState) -> str:
    change = editor.change
    if change is None:
        return ""
    if change.kind == "refused":
        return change.reason
    return f"{change.kind}: {change.wire or change.box}"


class State(Model):
    editor: NodeEditorState = NodeEditorState(boxes=BOXES, wires=WIRES, id="nodes")
    status: str = "no changes yet"


def view(s: State, ctx: Ctx):
    title = f"pipeline ({len(s.editor.boxes)} boxes, {len(s.editor.wires)} wires)"
    return col(
        Panel(NodeEditor(s.editor, height=EDITOR_HEIGHT), title=title, focused=ctx.focused),
        Text(f"last change: {s.status}", style="$primary"),
        Text(HINT, style="$muted"),
        gap=1,
    )


update = Update()


@update.key("o", help="arrange")
def arrange(s: State) -> State:
    return s.set(editor=s.editor.arranged(), status="arranged")


@update.fallback
def edit(s: State, msg):
    if not s.editor.handles(msg):
        return None
    editor = s.editor.handle(msg)
    return s.set(editor=editor, status=describe(editor) or s.status)


PAGE = Page("Node editor", "Visual", "boxes with ports and wires you drag", view, '''
boxes = (NodeBox("a", outputs=("out",)), NodeBox("b", at=(20, 0), inputs=("in",)))
editor = NodeEditorState(boxes=boxes, id="editor")
editor = editor.connect(Wire("a", "out", "b", "in"))
NodeEditor(m.editor, height=16)          update.bind("editor")
m.editor.change            # Change("connected", wire=...)
m.editor.order()           m.editor.arranged()
''', State(), update)
