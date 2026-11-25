"""Node editor: boxes with ports, wires dragged from an output to an input, keyboard wiring."""

from __future__ import annotations

from .... import Col, Model, Panel, Text, Update
from ....graphics.nodes import NodeBox, NodeEditor, NodeEditorState, Wire
from ...page import Page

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
    editor: NodeEditorState = NodeEditorState(boxes=BOXES, wires=WIRES)
    status: str = "no changes yet"


def changed(s: State) -> State:
    return s.set(status=describe(s.editor) or s.status)


def view(s: State):
    title = f"pipeline ({len(s.editor.boxes)} boxes, {len(s.editor.wires)} wires)"
    with Col(gap=1):
        with Panel(title=title):
            yield NodeEditor(s.editor, on_change=changed, height=EDITOR_HEIGHT)
        yield Text(f"last change: {s.status}", style="$primary")
        yield Text(HINT, style="$muted")


update = Update()


@update.key("o", help="arrange")
def arrange(s: State) -> State:
    return s.set(editor=s.editor.arranged(), status="arranged")


PAGE = Page("Node editor", "Visual", "boxes with ports and wires you drag", view, '''
boxes = (NodeBox("a", outputs=("out",)), NodeBox("b", at=(20, 0), inputs=("in",)))
editor = NodeEditorState(boxes=boxes).connect(Wire("a", "out", "b", "in"))
NodeEditor(m.editor, on_change=changed, height=16)     # changed(m, Edit)
m.editor.change            # Edit("connected", wire=...)
m.editor.order()           m.editor.arranged()
''', State(), update)
