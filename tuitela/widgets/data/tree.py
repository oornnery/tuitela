"""Tree, TreeState, TreeNode and `flatten_tree`: an expandable tree, also over the file system.

    Tree(roots, on_pick=show, on_toggle=opened)          # plain roots: the App keeps the mark and what is open
    tree: TreeState = TreeState(roots, expanded={"src"})   # in the model, when the app needs them
    Tree(m.tree, on_pick=show, on_move=marked)           # ↑/↓, ←/→ close/open, enter, clicks, wheel
    Tree(file_roots("."), on_pick=open_node)             # the file system: folders load when they open
    Tree(json_tree(data)) / Tree(ast_tree(source))         # a JSON value, Python source
    Tree(roots, guides="ascii")                           # the lines to the parent: bold, double, ascii, none
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache, partial
from pathlib import Path
from typing import Any

from ...core.keys import PICK_KEYS, Click, row_step
from ...core.state import Model, clamp
from ...render.buffer import Buffer
from ...render.look import defaults
from ...render.node import UNSET, Node, Rect, Text, Widget, split_events
from ...render.options import TreeGuides
from ...render.style import StyleLike
from ...render.text import str_width
from ..common import empty_node
from .list import Rows

OPEN_KEYS = ("right", "l")
CLOSE_KEYS = ("left", "h")
ROW_TARGET = 2  # a row's click target: (tag, row)
TREE_KEYS = (*OPEN_KEYS, *CLOSE_KEYS, *PICK_KEYS)  # besides the list keys (`row_step`)
WIDTH_CACHE = 8  # rows tuples whose widest row is kept
LEAD_CACHE = 1024  # guides + icon strings whose width is kept

Events = tuple[tuple[str, Any], ...]


@dataclass(frozen=True)
class TreeNode:
    """Tree item. `key` identifies the node in `expanded` (default: the label).

    Children are either given (`children`) or loaded on demand by `load(node)`, which is only called
    while the node is expanded (a `TreeState` loads them once, when the node opens). A node with `load` shows
    as expandable before its children are known:

        TreeNode("src/", key="src", data=path, load=list_folder)
    """

    label: str | Text
    children: tuple[TreeNode, ...] = ()
    key: Hashable | None = None
    data: Any = field(default=None, compare=False)
    load: Callable[[TreeNode], Sequence[TreeNode]] | None = field(default=None, compare=False)

    @property
    def id(self) -> Hashable:
        return self.key if self.key is not None else self.label

    @property
    def expandable(self) -> bool:
        return bool(self.children) or self.load is not None

    def kids(self) -> tuple[TreeNode, ...]:
        """The given children, or the loaded ones (calls `load`)."""
        if self.children or self.load is None:
            return self.children
        return tuple(self.load(self))


@dataclass(frozen=True, slots=True)
class TreeRow:
    node: TreeNode
    depth: int
    prefix: str


# (the branch drawn before a row, what goes under it for its children), by [a level below the roots][the last
# row of its level]: the roots have no branch
BRANCHES = ((("", ""), ("", "")), (("├─ ", "│  "), ("└─ ", "   ")))
GUIDE_CHARS = "├└│─"  # the characters of BRANCHES, and what each guide style draws instead
GUIDES: dict[str, dict[int, int]] = {
    "normal": {},
    "bold": str.maketrans(GUIDE_CHARS, "┣┗┃━"),
    "double": str.maketrans(GUIDE_CHARS, "╠╚║═"),
    "ascii": str.maketrans(GUIDE_CHARS, "|`|-"),
    "none": str.maketrans(GUIDE_CHARS, " " * len(GUIDE_CHARS)),
}


def flatten_tree(roots: Sequence[TreeNode], expanded: frozenset | set = frozenset(),
                 loaded: dict | None = None) -> list[TreeRow]:
    """Visible tree rows, in order. Use the length to navigate with ↑/↓. `loaded` (node id -> children) holds
    children already loaded, so `load` is not called again."""
    out: list[TreeRow] = []
    _walk(out, roots, 0, "", expanded, loaded or {})
    return out


def _walk(out: list[TreeRow], nodes: Sequence[TreeNode], depth: int, guides: str, expanded: frozenset | set,
          loaded: dict) -> None:
    """Add the rows of `nodes` and, under each open one, of its children. `guides` is what is drawn before
    the branch of a row: the lines of the levels above it."""
    last_index = len(nodes) - 1
    for i, n in enumerate(nodes):
        branch, below = BRANCHES[depth > 0][i == last_index]
        out.append(TreeRow(n, depth, guides + branch))
        if n.id in expanded and n.expandable:
            kids = loaded[n.id] if n.id in loaded else n.kids()
            _walk(out, kids, depth + 1, guides + below, expanded, loaded)


# ---------------------------------------------------------------- the file system


def _entries(folder: Path, hidden: bool) -> list[Path]:
    try:
        found = [p for p in folder.iterdir() if hidden or not p.name.startswith(".")]
    except OSError:  # no permission, gone: an empty folder
        return []
    return sorted(found, key=_folders_first)


def _folders_first(path: Path) -> tuple[bool, str]:
    return not path.is_dir(), path.name.lower()


def _file_node(path: Path, hidden: bool) -> TreeNode:
    if path.is_dir():
        return TreeNode(f"{path.name}/", key=str(path), data=path, load=partial(_folder, hidden=hidden))
    return TreeNode(path.name, key=str(path), data=path)


def _folder(node: TreeNode, hidden: bool = False) -> tuple[TreeNode, ...]:
    return tuple(_file_node(p, hidden) for p in _entries(node.data, hidden))


def file_roots(root: Path | str, hidden: bool = False) -> tuple[TreeNode, ...]:
    """The entries of folder `root` as tree nodes (folders first); each folder loads its entries when it opens.
    Each node's `data` is its `Path` and its key the path as text. `hidden=True` shows names that start with "."."""
    return tuple(_file_node(p, hidden) for p in _entries(Path(root), hidden))


# ---------------------------------------------------------------- state


class TreeState(Model):
    """Roots, the marked row, the open nodes and the children already loaded. Immutable.

        tree: TreeState = TreeState(roots, expanded={"src"})     # in the model
        m.tree.current                                          # the marked TreeNode (None when empty)
        TreeState(file_roots(Path(".")))                        # the file system

    Keys (routed by the App to the focused `Tree`): ↑/↓ (k/j), pgup/pgdn, home/end move; → (l) opens or goes to the
    first child, ← (h) closes or goes to the parent; enter or space opens/closes a folder ("toggle", node) and
    reports ("pick", node) on a leaf. Children of a node with `load` are loaded once, when it opens.
    """

    roots: tuple = ()
    index: int = 0
    expanded: frozenset = frozenset()
    loaded: dict = field(default_factory=dict, compare=False, repr=False)  # node id -> children; never changed in place
    rows: tuple = field(default=(), compare=False, repr=False)
    flattened_for: Any = field(default=None, compare=False, repr=False)  # (roots, expanded, loaded) `rows` show

    def __post_init__(self) -> None:
        roots, expanded = tuple(self.roots), frozenset(self.expanded)
        object.__setattr__(self, "roots", roots)
        object.__setattr__(self, "expanded", expanded)
        made = self.flattened_for
        # moving the mark keeps the rows: flattening a big open tree on every key costs more than the frame
        if made is None or made[0] is not roots or made[1] is not expanded or made[2] is not self.loaded:
            object.__setattr__(self, "rows", tuple(flatten_tree(roots, expanded, self.loaded)))
            object.__setattr__(self, "flattened_for", (roots, expanded, self.loaded))
        object.__setattr__(self, "index", clamp(self.index, 0, max(0, len(self.rows) - 1)))

    hints = (("↑/↓", "move"), ("←/→", "close/open"), ("enter", "select"))

    def __len__(self) -> int:
        return len(self.rows)

    @property
    def current(self) -> TreeNode | None:
        return self.rows[self.index].node if self.rows else None

    def to(self, index: int) -> TreeState:
        return self.set(index=index)

    def move(self, delta: int) -> TreeState:
        return self.set(index=self.index + delta)

    def with_roots(self, roots: Sequence[TreeNode]) -> TreeState:
        """New roots; what is open stays, the mark follows its node (by id) if it is still shown."""
        current = self.current
        new = self.set(roots=tuple(roots), loaded={})
        if current is not None:
            for i, row in enumerate(new.rows):
                if row.node.id == current.id:
                    return new.set(index=i)
        return new

    def toggle(self, node: TreeNode | None = None) -> TreeState:
        """Open or close `node` (default: the marked one). Opening a node with `load` loads its children once."""
        node = self.current if node is None else node
        if node is None or not node.expandable:
            return self
        if node.id in self.expanded:
            return self.set(expanded=self.expanded - {node.id})
        loaded = self.loaded
        if not node.children and node.id not in loaded:
            loaded = {**loaded, node.id: node.kids()}
        return self.set(expanded=self.expanded | {node.id}, loaded=loaded)

    def _parent(self) -> int:
        depth = self.rows[self.index].depth
        for i in range(self.index - 1, -1, -1):
            if self.rows[i].depth < depth:
                return i
        return self.index

    def handles(self, msg: Any) -> bool:
        return getattr(msg, "name", None) in TREE_KEYS or row_step(msg, 0, 0) is not None

    def handle(self, msg: Any) -> TreeState | tuple[TreeState, Events]:
        name = getattr(msg, "name", None)
        node = self.current
        if node is None:
            return self
        if name in PICK_KEYS:
            return self.pick()
        opened = node.id in self.expanded
        if name in OPEN_KEYS and node.expandable:
            return self.move(1) if opened else (self.toggle(), (("toggle", node),))
        if name in CLOSE_KEYS:
            return (self.toggle(), (("toggle", node),)) if opened else self.to(self._parent())
        step = row_step(msg, self.index, len(self.rows))
        return self if step is None else self.to(step)

    def pick(self) -> tuple[TreeState, Events]:
        """enter on the marked node: a folder opens or closes ("toggle"), a leaf is chosen ("pick")."""
        node = self.current
        if node is None:
            return self, ()
        if node.expandable:
            return self.toggle(), (("toggle", node),)
        return self, (("pick", node),)


# ---------------------------------------------------------------- widget


class Tree(Widget):
    """Tree with expandable/collapsible nodes.

        Tree(roots, on_pick=show, on_toggle=opened)      # plain roots: the App keeps the mark and the open nodes
        Tree(m.tree, on_pick=show, on_move=marked)       # m.tree: a TreeState
        Tree(file_roots("."), on_pick=open_node)         # node.data: the Path
        Tree(json_tree(data)) / Tree(ast_tree(source))     # node.key: "$.users[0]"; node.data: the line span

    enter, space or a click on the marked row opens/closes a folder (`on_toggle(model, node)`) or chooses a leaf
    (`on_pick(model, node)`); a click on another row marks it. The wheel moves the mark. Each time the mark
    moves to another row (keys, wheel, click) `on_move(model, node)` is called. With no rows it shows `empty`.
    `guides` draws the lines from a node to its parent: "normal", "bold", "double", "ascii" or "none"
    (left out, the library's `look.guides`). Plain roots in a layout that does not give the tree its height (no
    `grow`, no `height`) need an `id` or `key`, so the App finds what is open before it measures the tree.
    """

    __slots__ = ("_view", "empty", "guides")
    own_targets = True

    def __init__(self, roots: TreeState | Sequence[TreeNode], *, on_pick: Callable | None = None,
                 on_toggle: Callable | None = None, on_move: Callable | None = None, empty: str | Node = "",
                 guides: TreeGuides | None = None, value: Any = UNSET, key: Hashable | None = None,
                 style: StyleLike = None, **layout) -> None:
        guides = defaults().guides if guides is None else guides
        if guides not in GUIDES:
            raise ValueError(f"Tree: guides must be one of {tuple(GUIDES)} (got {guides!r})")
        state = roots if isinstance(roots, TreeState) else TreeState(tuple(roots))
        if not isinstance(roots, TreeState) and key is None:
            key = layout.get("id")  # kept by the App: with an id it is found before it is measured
        super().__init__(style, state=state, key=key, value=value,
                         on={"pick": on_pick, "toggle": on_toggle, "move": on_move}, **layout)
        self.empty = empty
        self.guides = guides
        self._view: Rows | None = None

    def wired(self) -> bool:
        return self.pinned is None

    def adopt(self, state: Any) -> None:
        if not isinstance(state, TreeState):
            return
        mine = self.state.roots
        self.state = state if state.roots is mine or state.roots == mine else state.with_roots(mine)
        self._view = None

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            target = msg.target
            return self._mine(target, ROW_TARGET)
        return self.state.handles(msg)

    def react(self, msg: Any) -> tuple[Any, Events]:
        state = self.state
        if isinstance(msg, Click) and msg.target[1] == state.index:
            return state.pick()
        new, events = (state.to(msg.target[1]), ()) if isinstance(msg, Click) else split_events(state.handle(msg))
        moved = (("move", new.current),) if new.index != state.index and new.current is not None else ()
        return new, events + moved

    def _list(self) -> Rows:
        if self._view is None:
            state = self.state
            self._view = Rows(state.rows, state.index, render=partial(_row_text, state.expanded, GUIDES[self.guides]),
                              natural=_widest(state.rows, state.expanded), style=self.style, marker=" ",
                              focused=self.focused, id=self._tag())
        return self._view

    def _measure(self, max_w: int) -> tuple[int, int]:
        if not self.state.rows:
            return empty_node(self.empty).measure(max_w)
        return self._list().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        if not self.state.rows:
            empty_node(self.empty).render(buf, rect)
            return
        self._view = None  # the App set the focus (and maybe the state) after the measure
        self._list().render(buf, rect)


def _icon(node: TreeNode, expanded: frozenset) -> str:
    return ("▾ " if node.id in expanded else "▸ ") if node.expandable else "  "


def _row_text(expanded: frozenset, guides: dict[int, int], row: TreeRow) -> Text:
    """A row as drawn: only the rows on screen are built, not every row of a big open tree. `guides` turns the
    lines into another style (they keep their width)."""
    n = row.node
    prefix = row.prefix.translate(guides) if guides else row.prefix
    return Text((prefix, "$border"), (_icon(n, expanded), "$primary"), n.label, wrap=False)


def _row_width(row: TreeRow, expanded: frozenset) -> int:
    """Columns of `_row_text(expanded, row)` (its widest line), from the plain strings."""
    label = row.node.label
    plain = label.plain if isinstance(label, Text) else label.expandtabs(4)
    lead = _lead_width(row.prefix + _icon(row.node, expanded))
    if "\n" not in plain:
        return lead + str_width(plain)
    first, *rest = plain.split("\n")
    return max(lead + str_width(first), *map(str_width, rest))


@lru_cache(maxsize=LEAD_CACHE)
def _lead_width(lead: str) -> int:
    """Columns of a row's guides and icon: a few strings repeated on every row, slow to measure (box drawing)."""
    return str_width(lead)


_WIDTHS: dict[int, tuple[tuple, int]] = {}  # id(rows) -> (rows, widest row): the rows stay while the mark moves


def _widest(rows: tuple, expanded: frozenset) -> int:
    found = _WIDTHS.get(id(rows))
    if found is not None and found[0] is rows:
        return found[1]
    widest = max((_row_width(r, expanded) for r in rows), default=0)
    if len(_WIDTHS) >= WIDTH_CACHE:
        del _WIDTHS[next(iter(_WIDTHS))]
    _WIDTHS[id(rows)] = (rows, widest)
    return widest
