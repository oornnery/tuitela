"""Node editor: boxes with input and output ports, and wires dragged between them.

    editor = NodeEditorState(boxes=(NodeBox("src", outputs=("out",)), NodeBox("sink", at=(24, 0), inputs=("in",))))
    editor = editor.connect(Wire("src", "out", "sink", "in"))
    NodeEditor(m.editor, on_connect=wired, on_remove=dropped, height=20)    # in the view: mouse and keys work

Events: `on_change(model, Edit)` for every change, or one kind: `on_connect(model, wire)`,
`on_disconnect(model, wire)`, `on_move(model, box_id)`, `on_remove(model, box_id)`, `on_refuse(model, Edit)`
(`change.reason` says why the wire was refused).

Mouse: drag a box (its title or body) to move it, drag from an output port to an input port to wire them (releasing
anywhere else cancels), click a box or a wire to select it, drag the empty canvas to pan, the wheel scrolls.
Keys: tab/shift+tab select the boxes, arrows move the selected box (or pan when nothing is selected); the
canvas scrolls to keep the box they select or move in view,
delete/backspace removes the selection, `c` starts a wire from the selected box (`c` again picks the next
output, tab or left/right the target box, up/down its input, enter connects, esc cancels). From the last
box, tab moves the focus on.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import pairwise
from typing import Any

from ..core.keys import WHEEL_LINES, Click, Key, MouseMove, Release, Scroll
from ..core.state import Model
from ..render.buffer import Buffer
from ..render.geometry import Rect
from ..render.node import UNSET, Widget
from ..render.style import BORDERS, Style, themed
from ..render.text import str_width, truncate
from .graph import Graph, GraphEdge, GraphNode, layout_graph
from .graphview import JUNCTIONS, Lines
from .routes import RUN, Cell, band, route, span, spread

# ---------------------------------------------------------------- sizes and characters

INSET = 2  # border + one space before a port name or a body line
TITLE_PAD = 4  # "┌ " + title + " ┐"
PORT_GAP = 2  # columns between an input name and an output name on the same row
MIN_WIDTH = 8
MIN_HEIGHT = 3
PAN_STEP = 4  # cells per arrow key when nothing is selected
ARRANGE_GAP = 6  # columns between layers in `arranged()`
ARRANGE_MARGIN = 1
FOLLOW_MARGIN = 1  # cells kept around a box the keyboard selects or moves into view
CACHE = 64

PORT_FREE = "○"
PORT_HOT = "●"  # the input a wire being dragged would land on
CORNERS = BORDERS["square"]  # (top-left, top-right, bottom-left, bottom-right, horizontal, vertical)

BORDER_STYLE = Style(fg="$border")
TITLE_STYLE = Style(fg="$fg", bold=True)
PORT_STYLE = Style(fg="$muted")
BODY_STYLE = Style(fg="$fg")
WIRE_STYLE = Style(fg="$muted")
SELECTED_STYLE = Style(fg="$primary", bold=True)
BAND_STYLE = Style(fg="$primary")

ARROWS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
NEXT_KEYS = ("tab",)
PREV_KEYS = ("shift+tab",)
DELETE_KEYS = ("delete", "backspace")
CONNECT_KEY = "c"
CONNECT_KEYS = (*NEXT_KEYS, *PREV_KEYS, *ARROWS, "enter", "esc", CONNECT_KEY)
PARTS = ("title", "body", "in", "out", "wire")
EVENTS = {"connected": "connect", "disconnected": "disconnect", "moved": "move", "removed": "remove",
          "refused": "refuse"}  # Edit.kind -> the event that calls on_<event>
HERE: Any = object()  # the click tag of a NodeEditor's parts


# ---------------------------------------------------------------- model


class NodeBox(Model):
    """A box on the canvas: id, title, top-left corner `at` (x, y), input and output port names and body lines.

        NodeBox("add", "Add", at=(20, 4), inputs=("a", "b"), outputs=("sum",), body=("= 7",))

    Without `title`, the title is the id. `body` also takes one text with line breaks.
    """

    id: str
    title: str = ""
    at: tuple[int, int] = (0, 0)
    inputs: Sequence[str] = ()  # any sequence: kept as a tuple
    outputs: Sequence[str] = ()
    body: Sequence[str] | str = ()  # lines, or one text with line breaks: kept as a tuple of lines

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id:
            raise ValueError(f"NodeBox: the id must be a non-empty text (got {self.id!r})")
        body = self.body.split("\n") if isinstance(self.body, str) else self.body
        object.__setattr__(self, "body", tuple(body))
        object.__setattr__(self, "inputs", tuple(self.inputs))
        object.__setattr__(self, "outputs", tuple(self.outputs))
        if len(self.at) != 2 or any(not isinstance(v, int) or v < 0 for v in self.at):
            raise ValueError(f"NodeBox {self.id!r}: at must be (x, y) with integers >= 0 (got {self.at!r})")
        object.__setattr__(self, "at", tuple(self.at))
        for side, ports in (("inputs", self.inputs), ("outputs", self.outputs)):
            if any(not isinstance(p, str) or not p for p in ports) or len(set(ports)) != len(ports):
                raise ValueError(f"NodeBox {self.id!r}: {side} must be distinct non-empty texts (got {ports!r})")
        if not self.title:
            object.__setattr__(self, "title", self.id)


@dataclass(frozen=True)
class Wire:
    """Wire from the `output` port of box `source` to the `input` port of box `target`.

        Wire("numbers", "out", "sum", "a")
    """

    source: str
    output: str
    target: str
    input: str

    def __str__(self) -> str:
        return f"{self.source}.{self.output} → {self.target}.{self.input}"


@dataclass(frozen=True)
class Edit:
    """What a message did to a `NodeEditorState`: `kind` is one of "connected", "disconnected", "moved",
    "removed" (a box, with its wires) or "refused" (a wire that was not added; `reason` says why)."""

    kind: str
    box: str | None = None
    wire: Wire | None = None
    reason: str = ""


@dataclass(frozen=True)
class Grab:
    """Mouse interaction in progress: "move" a box, "pan" the canvas or drag a "wire" out of a port.
    `start` is the pointer at the press and `origin` the box position (or scroll) at that moment."""

    kind: str
    start: Cell
    origin: Cell = (0, 0)
    box: str | None = None
    port: str | None = None
    pointer: Cell = (0, 0)
    over: Any = None


@dataclass(frozen=True)
class Connecting:
    """Keyboard wiring: output `output` of box `box` toward input `input` of box `target`."""

    box: str
    output: int = 0
    target: str | None = None
    input: int = 0


class DrawnSize:
    """Mutable holder shared by the copies of a `NodeEditorState`: the size (w, h) the `NodeEditor` was drawn
    at last frame, so keys can scroll a box into view. Not meant to be used directly."""

    __slots__ = ("size",)

    def __init__(self) -> None:
        self.size: Cell | None = None


# ---------------------------------------------------------------- geometry


@lru_cache(maxsize=1024)
def box_rect(box: NodeBox) -> Rect:
    """Rect of the box on the canvas: one row per port pair, then the body lines, inside a border."""
    widest_in = max(map(str_width, box.inputs), default=0)
    widest_out = max(map(str_width, box.outputs), default=0)
    widest_body = max(map(str_width, box.body), default=0)
    w = max(MIN_WIDTH, str_width(box.title) + TITLE_PAD, widest_in + widest_out + PORT_GAP + 2 * INSET,
            widest_body + 2 * INSET)
    h = max(MIN_HEIGHT, 2 + max(len(box.inputs), len(box.outputs)) + len(box.body))
    return Rect(box.at[0], box.at[1], w, h)


def port_cell(box: NodeBox, side: str, port: str) -> Cell:
    """Border cell of a port: inputs on the left edge, outputs on the right edge, one per row."""
    r = box_rect(box)
    if side == "in":
        return r.x, r.y + 1 + box.inputs.index(port)
    return r.x + r.w - 1, r.y + 1 + box.outputs.index(port)


@lru_cache(maxsize=CACHE)
def wire_routes(boxes: tuple[NodeBox, ...], wires: tuple[Wire, ...]) -> tuple[tuple[Cell, ...], ...]:
    """Points of each wire (canvas cells), in the order of `wires`. Wires from different outputs do not share
    a stretch where one can move aside. Cached: the editor redraws every frame."""
    by_id = {b.id: b for b in boxes}
    rects = tuple(box_rect(b) for b in boxes)
    out = []
    taken: dict[tuple[str, str], list[tuple[Cell, Cell]]] = {}  # stretches of the wires from each output
    for w in wires:
        src, dst = by_id[w.source], by_id[w.target]
        start, end = port_cell(src, "out", w.output), port_cell(dst, "in", w.input)
        points = route(start, end, box_rect(src), box_rect(dst), rects)
        others = [s for key, spans in taken.items() if key != (w.source, w.output) for s in spans]
        points = spread(points, others, rects) if others else points
        taken.setdefault((w.source, w.output), []).extend(pairwise(points))
        out.append(points)
    return tuple(out)


@themed
@lru_cache(maxsize=CACHE)
def wire_cells(boxes: tuple[NodeBox, ...], wires: tuple[Wire, ...],
               selected: Any) -> tuple[tuple[int, int, str, tuple], ...]:
    """(x, y, character, cell style) of every wire cell on the canvas, with junctions where wires meet.
    Cached apart from the scroll, so panning does not redraw the lines from scratch."""
    lines = Lines()
    routes = wire_routes(boxes, wires)
    order = sorted(range(len(wires)), key=lambda k: wires[k] != selected)  # selected first: its style wins
    for k in order:
        style = (WIRE_STYLE | (SELECTED_STYLE if wires[k] == selected else None)).cell
        for a, b in pairwise(routes[k]):
            lines.segment(a, b, "line", style)
    return tuple((x, y, lines.char((x, y)), style) for (x, y), style in lines.styles.items())


# ---------------------------------------------------------------- graph helpers


def _sized_label(box: NodeBox) -> str:
    """Label whose box in `layout_graph` has the size of the NodeBox (title on the first line)."""
    r = box_rect(box)
    width = max(1, r.w - 4)
    lines = [box.title[:width].ljust(width)] + [" " * width] * max(0, r.h - 3)
    return "\n".join(lines)


def to_graph(state: NodeEditorState) -> Graph:
    """The boxes and wires as a `Graph` (direction "right"); each node is as large as its box,
    so `layout_graph(to_graph(state))` places them without overlaps."""
    nodes = tuple(GraphNode(b.id, _sized_label(b)) for b in state.boxes)
    pairs = dict.fromkeys((w.source, w.target) for w in state.wires)  # one edge per pair of boxes
    return Graph(nodes, tuple(GraphEdge(s, t) for s, t in pairs), direction="right")


def _successors(boxes: tuple[NodeBox, ...], wires: tuple[Wire, ...]) -> dict[str, list[str]]:
    succ: dict[str, list[str]] = {b.id: [] for b in boxes}
    for w in wires:
        succ[w.source].append(w.target)
    return succ


def _reaches(succ: dict[str, list[str]], start: str, goal: str) -> bool:
    seen, queue = {start}, deque([start])
    while queue:
        node = queue.popleft()
        if node == goal:
            return True
        for nxt in succ[node]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return False


def _into_view(start: int, size: int, scroll: int, view: int) -> int:
    """Scroll along one axis that shows start..start+size (and a margin); the start wins if it cannot all fit."""
    scroll = max(scroll, start + size + FOLLOW_MARGIN - view)
    return max(0, min(scroll, start - FOLLOW_MARGIN))


def _kept_in(value: int, scroll: int, view: int, origin: int) -> int:
    """One axis of a dragged box's corner: inside the view drawn last frame, so its title can be grabbed again
    after the pointer left the editor; a box that started outside it goes no further out and is not pulled in."""
    return min(max(value, min(scroll, origin)), max(scroll + view - 1, origin))


# ---------------------------------------------------------------- state


class NodeEditorState(Model):
    """Boxes, wires, the selection (a box id or a `Wire`), the canvas `scroll` (x, y) and the interaction
    in progress, drawn by `NodeEditor` (which reports each `change` to its callbacks).

        editor = NodeEditorState(boxes=(...), wires=(...))

    An input takes one wire (a new one replaces it); an output feeds many. Wires that would close a cycle
    are refused unless `cycles=True` (the reason is in `change.reason`).
    """

    boxes: tuple[NodeBox, ...] = ()
    wires: tuple[Wire, ...] = ()
    selected: str | Wire | None = None
    scroll: Cell = (0, 0)
    cycles: bool = False
    grab: Grab | None = None
    connecting: Connecting | None = None
    change: Edit | None = None
    drawn: DrawnSize = field(default_factory=DrawnSize, compare=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "boxes", tuple(self.boxes))
        object.__setattr__(self, "wires", tuple(self.wires))
        by_id = {b.id: b for b in self.boxes}
        if len(by_id) != len(self.boxes):
            ids = [b.id for b in self.boxes]
            raise ValueError(f"NodeEditorState: repeated box id: {sorted({i for i in ids if ids.count(i) > 1})}")
        for w in self.wires:
            src, dst = by_id.get(w.source), by_id.get(w.target)
            if src is None or dst is None or w.output not in src.outputs or w.input not in dst.inputs:
                raise ValueError(f"NodeEditorState: wire {w} joins a box or port that does not exist")

    # ------------------------------------------------------------ queries

    def box(self, box_id: str) -> NodeBox:
        for b in self.boxes:
            if b.id == box_id:
                return b
        raise ValueError(f"NodeEditorState: box {box_id!r} does not exist")

    def wire_into(self, box_id: str, port: str) -> Wire | None:
        """The wire connected to an input, if any."""
        return next((w for w in self.wires if w.target == box_id and w.input == port), None)

    def order(self) -> tuple[str, ...]:
        """Box ids in topological order (every box after the boxes that feed it). Raises on a cycle."""
        succ = _successors(self.boxes, self.wires)
        indegree = {b.id: 0 for b in self.boxes}
        for w in self.wires:
            indegree[w.target] += 1
        queue = deque(b.id for b in self.boxes if indegree[b.id] == 0)
        found = []
        while queue:
            node = queue.popleft()
            found.append(node)
            for nxt in succ[node]:
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)
        if len(found) != len(self.boxes):
            stuck = ", ".join(b.id for b in self.boxes if indegree[b.id] > 0)
            raise ValueError(f"NodeEditorState.order: the wires form a cycle through {stuck}")
        return tuple(found)

    def arranged(self) -> NodeEditorState:
        """Boxes placed by the layered layout of `layout_graph` (left to right, following the wires)."""
        lay = layout_graph(to_graph(self), rank_gap=ARRANGE_GAP)
        boxes = tuple(b.set(at=(lay.box(b.id).x + ARRANGE_MARGIN, lay.box(b.id).y + ARRANGE_MARGIN))
                      for b in self.boxes)
        return self.set(boxes=boxes)

    # ------------------------------------------------------------ edits

    def add(self, *boxes: NodeBox) -> NodeEditorState:
        return self.set(boxes=self.boxes + boxes)

    def place(self, box_id: str, at: Cell) -> NodeEditorState:
        """Move a box to `at` (clamped to the canvas); `change` is "moved" when it did move."""
        box = self.box(box_id)
        at = (max(0, at[0]), max(0, at[1]))
        if at == box.at:
            return self
        boxes = tuple(b.set(at=at) if b.id == box_id else b for b in self.boxes)
        return self.set(boxes=boxes, change=Edit("moved", box=box_id))

    def remove(self, box_id: str) -> NodeEditorState:
        """Remove a box and its wires."""
        self.box(box_id)
        wires = tuple(w for w in self.wires if box_id not in (w.source, w.target))
        gone = self.selected == box_id or (isinstance(self.selected, Wire) and self.selected not in wires)
        selected = None if gone else self.selected
        return self.set(boxes=tuple(b for b in self.boxes if b.id != box_id), wires=wires, selected=selected,
                        change=Edit("removed", box=box_id))

    def disconnect(self, wire: Wire) -> NodeEditorState:
        if wire not in self.wires:
            return self
        selected = None if self.selected == wire else self.selected
        return self.set(wires=tuple(w for w in self.wires if w != wire), selected=selected,
                        change=Edit("disconnected", wire=wire))

    def refusal(self, wire: Wire) -> str:
        """Why `wire` cannot be added ("" when it can)."""
        if wire.source == wire.target and not self.cycles:
            return f"{wire} would wire a box to itself"
        kept = tuple(w for w in self.wires if (w.target, w.input) != (wire.target, wire.input))
        if not self.cycles and _reaches(_successors(self.boxes, kept), wire.target, wire.source):
            return f"{wire} would close a cycle"
        return ""

    def connect(self, wire: Wire) -> NodeEditorState:
        """Add a wire, replacing the one already in its input. A refused wire leaves the wires as they are
        and sets `change` to Edit("refused", wire=..., reason=...)."""
        self.set(wires=self.wires + (wire,))  # validates the boxes and ports
        reason = self.refusal(wire)
        if reason:
            return self.set(change=Edit("refused", wire=wire, reason=reason))
        kept = tuple(w for w in self.wires if (w.target, w.input) != (wire.target, wire.input))
        return self.set(wires=kept + (wire,), change=Edit("connected", wire=wire))

    def remove_selected(self) -> NodeEditorState:
        if isinstance(self.selected, Wire):
            return self.disconnect(self.selected)
        if isinstance(self.selected, str):
            return self.remove(self.selected)
        return self

    # ------------------------------------------------------------ messages

    @property
    def keeps(self) -> tuple[str, ...]:
        """tab walks the boxes and, from the last one, moves the focus on (also while a wire is being made)."""
        last = self.boxes[-1].id if self.boxes else None
        return ("tab",) if self.connecting is not None or (self.boxes and self.selected != last) else ()

    def hints(self) -> tuple[tuple[str, str], ...]:
        if self.connecting is not None:
            return (("c", "output"), ("tab", "target"), ("↑/↓", "input"), ("enter", "connect"), ("esc", "cancel"))
        return (("tab", "select"), ("arrows", "move"), ("c", "connect"), ("del", "remove"), ("esc", "deselect"))

    def _part(self, target: Any) -> tuple | None:
        """(kind, ...) of a target drawn by this editor: ("canvas",), ("title", box), ("in", box, port)..."""
        if target is HERE:
            return ("canvas",)
        if isinstance(target, tuple) and len(target) >= 3 and target[0] is HERE and target[1] in PARTS:
            return target[1:]
        return None

    def _wants_key(self, name: str) -> bool:
        if self.connecting is not None:
            return name in CONNECT_KEYS
        if name in NEXT_KEYS + PREV_KEYS:
            return bool(self.boxes)
        if name in DELETE_KEYS:
            return self.selected is not None
        if name == CONNECT_KEY:
            return isinstance(self.selected, str) and bool(self.box(self.selected).outputs)
        if name == "esc":
            return self.selected is not None
        return name in ARROWS

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Key):
            return self._wants_key(msg.name)
        if isinstance(msg, Click):
            return self.grab is not None or self._part(msg.target) is not None
        if isinstance(msg, (MouseMove, Release)):
            return self.grab is not None
        if isinstance(msg, Scroll):
            return self._part(msg.target) is not None
        return False

    def handle(self, msg: Any) -> NodeEditorState:
        state = self.set(change=None)
        match msg:
            case Key(name=name):
                return state._connect_key(name) if state.connecting is not None else state._key(name)
            case Click():
                return state.set(grab=None, connecting=None)._click(msg)
            case MouseMove(button=None) | Release():  # a move without a button: the release was missed
                return state._release(msg)
            case MouseMove():
                return state._drag(msg)
            case Scroll(delta=delta):
                return state._pan(0, delta * WHEEL_LINES)
        return state

    def _pan(self, dx: int, dy: int) -> NodeEditorState:
        return self.set(scroll=(max(0, self.scroll[0] + dx), max(0, self.scroll[1] + dy)))

    def _key(self, name: str) -> NodeEditorState:
        if name in NEXT_KEYS + PREV_KEYS:
            return self._cycle(1 if name in NEXT_KEYS else -1)
        if name in DELETE_KEYS:
            return self.remove_selected()
        if name == "esc":
            return self.set(selected=None)
        if name == CONNECT_KEY:
            return self._start_connecting()
        dx, dy = ARROWS[name]
        if isinstance(self.selected, str):
            box = self.box(self.selected)
            return self.place(box.id, (box.at[0] + dx, box.at[1] + dy)).follow(box.id)
        return self._pan(dx * PAN_STEP, dy * PAN_STEP)

    def _cycle(self, step: int) -> NodeEditorState:
        ids = [b.id for b in self.boxes]
        i = ids.index(self.selected) if self.selected in ids else (-1 if step > 0 else 0)
        return self.set(selected=ids[(i + step) % len(ids)]).follow(ids[(i + step) % len(ids)])

    def follow(self, box_id: str) -> NodeEditorState:
        """Scroll so box `box_id` shows (with a margin) in the size the editor was last drawn at; unchanged
        before the first frame."""
        if self.drawn.size is None:
            return self
        r, (w, h) = box_rect(self.box(box_id)), self.drawn.size
        x = _into_view(r.x, r.w, self.scroll[0], w)
        y = _into_view(r.y, r.h, self.scroll[1], h)
        return self if (x, y) == self.scroll else self.set(scroll=(x, y))

    # ------------------------------------------------------------ keyboard wiring

    def _targets(self, source: str) -> list[str]:
        """Boxes a wire from `source` can go to, starting after the source in the box order."""
        ids = [b.id for b in self.boxes]
        start = ids.index(source)
        ring = ids[start + 1:] + ids[:start]
        return [i for i in ring if self.box(i).inputs]

    def _start_connecting(self) -> NodeEditorState:
        source = str(self.selected)
        targets = self._targets(source)
        return self.set(connecting=Connecting(source, 0, targets[0] if targets else None, 0))

    def _connect_key(self, name: str) -> NodeEditorState:
        c = self.connecting
        if c is None:
            raise RuntimeError("_connect_key: no wire is being connected")
        if name == "esc":
            return self.set(connecting=None)
        if name == "enter":
            return self._finish_connecting(c)
        if name == CONNECT_KEY:
            outputs = self.box(c.box).outputs
            return self.set(connecting=Connecting(c.box, (c.output + 1) % len(outputs), c.target, c.input))
        if c.target is None:
            return self
        if name in ("up", "down"):
            count = len(self.box(c.target).inputs)
            step = 1 if name == "down" else -1
            return self.set(connecting=Connecting(c.box, c.output, c.target, (c.input + step) % count))
        targets = self._targets(c.box)
        step = 1 if name in NEXT_KEYS or name == "right" else -1
        target = targets[(targets.index(c.target) + step) % len(targets)]
        return self.set(connecting=Connecting(c.box, c.output, target, 0))

    def _finish_connecting(self, c: Connecting) -> NodeEditorState:
        done = self.set(connecting=None)
        if c.target is None:
            return done
        wire = Wire(c.box, self.box(c.box).outputs[c.output], c.target, self.box(c.target).inputs[c.input])
        return done.connect(wire)

    # ------------------------------------------------------------ mouse

    def _click(self, msg: Click) -> NodeEditorState:
        part = self._part(msg.target)
        start = (msg.x, msg.y)
        match part:
            case ("title", box) | ("body", box):
                return self.set(selected=box, grab=Grab("move", start, self.box(box).at, box=box))
            case ("in", box, _):
                return self.set(selected=box)
            case ("out", box, port):
                return self.set(grab=Grab("wire", start, box=box, port=port, pointer=start, over=msg.target))
            case ("wire", wire):
                return self.set(selected=wire)
            case ("canvas",):
                return self.set(selected=None, grab=Grab("pan", start, self.scroll))
        return self

    def _drag(self, msg: MouseMove) -> NodeEditorState:
        grab = self.grab
        if grab is None:
            return self
        dx, dy = msg.x - grab.start[0], msg.y - grab.start[1]
        if grab.kind == "move" and grab.box is not None:
            return self.place(grab.box, self._in_view((grab.origin[0] + dx, grab.origin[1] + dy), grab.origin))
        if grab.kind == "pan":
            return self.set(scroll=(max(0, grab.origin[0] - dx), max(0, grab.origin[1] - dy)))
        moved = Grab(grab.kind, grab.start, grab.origin, grab.box, grab.port, (msg.x, msg.y), msg.target)
        return self.set(grab=moved)

    def _in_view(self, at: Cell, origin: Cell) -> Cell:
        """Where a box dragged to `at` from `origin` goes: its corner kept in the view (see `_kept_in`)."""
        if self.drawn.size is None:
            return at
        (sx, sy), (w, h) = self.scroll, self.drawn.size
        return _kept_in(at[0], sx, w, origin[0]), _kept_in(at[1], sy, h, origin[1])

    def _drop_input(self, target: Any) -> tuple[str, str] | None:
        """(box, input) a dragged wire would land on, or None."""
        grab = self.grab
        part = self._part(target)
        if grab is None or grab.kind != "wire" or part is None or part[0] != "in" or part[1] == grab.box:
            return None
        return part[1], part[2]

    def _release(self, msg: Release | MouseMove) -> NodeEditorState:
        grab = self.grab
        done = self.set(grab=None)
        drop = self._drop_input(msg.target)
        if grab is None or grab.box is None or grab.port is None or drop is None:
            return done
        return done.connect(Wire(grab.box, grab.port, *drop))

    def hot_input(self) -> tuple[str, str] | None:
        """(box, input) highlighted as the landing place of the wire being made (mouse or keyboard)."""
        c = self.connecting
        if c is not None and c.target is not None:
            return c.target, self.box(c.target).inputs[c.input]
        return self._drop_input(self.grab.over) if self.grab is not None else None


# ---------------------------------------------------------------- drawing


def _clipped(r: Rect, clip: Rect) -> Rect | None:
    x0, y0 = max(r.x, clip.x), max(r.y, clip.y)
    x1, y1 = min(r.x + r.w, clip.x + clip.w), min(r.y + r.h, clip.y + clip.h)
    return Rect(x0, y0, x1 - x0, y1 - y0) if x1 > x0 and y1 > y0 else None


def _bounds(points: tuple[Cell, ...]) -> Rect:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return Rect(min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


def _event_value(change: Edit) -> Any:
    """What the callback of a change's kind receives: the box id, the wire, or the Edit of a refused wire."""
    if change.kind in ("moved", "removed"):
        return change.box
    return change if change.kind == "refused" else change.wire


class NodeEditor(Widget):
    """Drawing of a `NodeEditorState`: boxes with ports, wires, the selection in `$primary` and, while a wire is
    being made, a dotted line to the pointer (or to the input picked from the keyboard).

        NodeEditor(m.graph, on_change=changed, height=20)       # changed(m, Edit)

    The mouse and the keys work with no code in the app (a click focuses it); each change calls `on_change`
    and the callback of its kind (`on_connect`, `on_disconnect`, `on_move`, `on_remove`, `on_refuse`).
    Targets: the canvas is the state's `id`; each box has `(id, "title", box)` and `(id, "body", box)`, each
    port `(id, "in"|"out", box, port)` and each wire `(id, "wire", wire)`. The canvas scrolls with
    `state.scroll`; nothing is drawn outside the widget's rect.
    """

    __slots__ = ()
    own_targets = True

    def __init__(self, state: NodeEditorState, *, on_change: Callable | None = None,
                 on_connect: Callable | None = None, on_disconnect: Callable | None = None,
                 on_move: Callable | None = None, on_remove: Callable | None = None, on_refuse: Callable | None = None,
                 value: Any = UNSET, key: Hashable | None = None, **layout) -> None:
        if not isinstance(state, NodeEditorState):
            raise TypeError(f"NodeEditor: expected an NodeEditorState, got {type(state).__name__}")
        on = {"change": on_change, "connect": on_connect, "disconnect": on_disconnect, "move": on_move,
              "remove": on_remove, "refuse": on_refuse}
        super().__init__(state=state, key=key, value=value, on=on, **layout)

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        new = self.state.handle(msg)
        change = new.change
        if change is None:
            return new, ()
        return new, (("change", change), (EVENTS[change.kind], _event_value(change)))

    def _measure(self, max_w: int) -> tuple[int, int]:
        bottom = max((r.y + r.h for r in map(box_rect, self.state.boxes)), default=1)
        return max_w, max(1, bottom - self.state.scroll[1])

    def _render(self, buf: Buffer, rect: Rect) -> None:
        s = self.state
        s.drawn.size = (rect.w, rect.h)
        ox, oy = rect.x - s.scroll[0], rect.y - s.scroll[1]
        buf.regions.append((HERE, rect))
        self._wires(buf, rect, ox, oy)
        self._preview(buf, rect, ox, oy)
        linked = {(w.source, "out", w.output) for w in s.wires} | {(w.target, "in", w.input) for w in s.wires}
        hot = s.hot_input()
        for box in s.boxes:
            r = box_rect(box)
            screen = Rect(r.x + ox, r.y + oy, r.w, r.h)
            if _clipped(screen, rect) is not None:
                self._box(buf, rect, box, screen, linked, hot)

    def _target(self, buf: Buffer, clip: Rect, target: tuple, r: Rect) -> None:
        area = _clipped(r, clip)
        if area is not None:
            buf.regions.append(((HERE, *target), area))

    def _wires(self, buf: Buffer, clip: Rect, ox: int, oy: int) -> None:
        s = self.state
        x0, y0 = clip.x - ox, clip.y - oy  # visible part of the canvas
        x1, y1 = x0 + clip.w, y0 + clip.h
        selected = s.selected if isinstance(s.selected, Wire) else None  # a box selection keeps the cache
        for x, y, ch, style in wire_cells(s.boxes, s.wires, selected):
            if x0 <= x < x1 and y0 <= y < y1:
                buf.put(x + ox, y + oy, ch, style, clip)
        view = Rect(x0, y0, clip.w, clip.h)
        for wire, points in zip(s.wires, wire_routes(s.boxes, s.wires), strict=True):
            if _clipped(_bounds(points), view) is None:
                continue
            for a, b in pairwise(points):
                self._target(buf, clip, ("wire", wire), span((a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy)))

    def _preview(self, buf: Buffer, clip: Rect, ox: int, oy: int) -> None:
        """Dotted line of the wire being made: to the pointer, or to the input picked from the keyboard."""
        s = self.state
        g, c = s.grab, s.connecting
        if g is not None and g.kind == "wire" and g.box is not None and g.port is not None:
            x, y = port_cell(s.box(g.box), "out", g.port)
            points = band((x + ox, y + oy), g.pointer)
        elif c is not None:
            src = s.box(c.box)
            x, y = port_cell(src, "out", src.outputs[c.output])
            if c.target is None:
                points = ((x + ox, y + oy), (x + ox + RUN, y + oy))
            else:
                dst = s.box(c.target)
                path = route((x, y), port_cell(dst, "in", dst.inputs[c.input]), box_rect(src), box_rect(dst),
                             tuple(map(box_rect, s.boxes)))
                points = tuple((px + ox, py + oy) for px, py in path)
        else:
            return
        lines = Lines()
        for a, b in pairwise(points):
            lines.segment(a, b, "dotted", BAND_STYLE.cell)
        for cell in lines.masks:
            buf.put(cell[0], cell[1], lines.char(cell), BAND_STYLE.cell, clip)

    def _box(self, buf: Buffer, clip: Rect, box: NodeBox, r: Rect, linked: set, hot: tuple | None) -> None:
        selected = box.id == self.state.selected
        border = (BORDER_STYLE | (SELECTED_STYLE if selected else None)).cell
        tl, tr, bl, br, hz, vt = CORNERS
        x, y, w, h = r
        inner = _clipped(Rect(x + 1, y + 1, w - 2, h - 2), clip)
        if inner is not None:
            buf.fill(inner, " ", Style().cell)
        buf.put(x, y, tl + hz * (w - 2) + tr, border, clip)
        buf.put(x, y + h - 1, bl + hz * (w - 2) + br, border, clip)
        for yy in range(y + 1, y + h - 1):
            buf.put(x, yy, vt, border, clip)
            buf.put(x + w - 1, yy, vt, border, clip)
        title = truncate(box.title, w - TITLE_PAD)
        buf.put(x + 1, y, f" {title} ", (TITLE_STYLE | (SELECTED_STYLE if selected else None)).cell, clip)
        self._target(buf, clip, ("body", box.id), r)
        self._target(buf, clip, ("title", box.id), Rect(x, y, w, 1))
        self._ports(buf, clip, box, r, linked, hot)
        rows = max(len(box.inputs), len(box.outputs))
        for i, line in enumerate(box.body):
            buf.put(x + INSET, y + 1 + rows + i, truncate(line, w - 2 * INSET), BODY_STYLE.cell, clip)

    def _ports(self, buf: Buffer, clip: Rect, box: NodeBox, r: Rect, linked: set, hot: tuple | None) -> None:
        border = (BORDER_STYLE | (SELECTED_STYLE if box.id == self.state.selected else None)).cell
        for side, names in (("in", box.inputs), ("out", box.outputs)):
            for i, name in enumerate(names):
                is_hot = side == "in" and hot == (box.id, name)
                self._port(buf, clip, box, r, (side, i, name), (box.id, side, name) in linked, is_hot, border)

    def _port(self, buf: Buffer, clip: Rect, box: NodeBox, r: Rect, port: tuple[str, int, str], linked: bool,
              is_hot: bool, border: Any) -> None:
        """One port of a box: its mark on the edge (a junction when a wire reaches it) and its name beside it.
        `port` is (side, row, name); a hot one is where the wire being made would land."""
        side, i, name = port
        inside = side == "in"
        mark = PORT_HOT if is_hot else JUNCTIONS["left" if inside else "right"] if linked else PORT_FREE
        label = truncate(name, r.w - 2 * INSET)
        yy = r.y + 1 + i
        edge = r.x if inside else r.x + r.w - 1
        lx = r.x + INSET if inside else r.x + r.w - INSET - str_width(label)
        buf.put(edge, yy, mark, SELECTED_STYLE.cell if is_hot else border, clip)
        buf.put(lx, yy, label, (SELECTED_STYLE if is_hot else PORT_STYLE).cell, clip)
        self._target(buf, clip, (side, box.id, name), Rect(min(edge, lx), yy, INSET + str_width(label), 1))
