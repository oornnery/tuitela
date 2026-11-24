"""Tree, TreeState, TreeNode and `flatten_tree`: an expandable tree, also over the file system.

    Tree(roots, on_select=show, on_toggle=opened)          # plain roots: the App keeps the mark and what is open
    tree: TreeState = TreeState(roots, expanded={"src"})   # in the model, when the app needs them
    Tree(m.tree, on_select=show)                           # ↑/↓, ←/→ close/open, enter, clicks, wheel
    Tree.files(Path("."), on_pick=open_file)               # the file system: folders load when they open
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

from ...core.keys import PICK_KEYS, ROW_STEPS, Click, Scroll
from ...core.state import Model, clamp
from ...core.wiring import call
from ...render.buffer import Buffer
from ...render.node import UNSET, Rect, Text, Widget, split_events
from ...render.style import StyleLike
from .list import Rows

OPEN_KEYS = ("right", "l")
CLOSE_KEYS = ("left", "h")
ROW_TARGET = 2  # a row's click target: (tag, row)
TREE_KEYS = (*ROW_STEPS, "home", "end", *OPEN_KEYS, *CLOSE_KEYS, *PICK_KEYS)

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


def flatten_tree(roots: Sequence[TreeNode], expanded: frozenset | set = frozenset(),
                 loaded: dict | None = None) -> list[TreeRow]:
    """Visible tree rows, in order. Use the length to navigate with ↑/↓. `loaded` (node id -> children) holds
    children already loaded, so `load` is not called again."""
    out: list[TreeRow] = []

    def walk(nodes: Sequence[TreeNode], depth: int, guides: str) -> None:
        for i, n in enumerate(nodes):
            last = i == len(nodes) - 1
            branch = "" if depth == 0 else ("└─ " if last else "├─ ")
            out.append(TreeRow(n, depth, guides + branch))
            if n.id in expanded and n.expandable:
                kids = loaded[n.id] if loaded and n.id in loaded else n.kids()
                walk(kids, depth + 1, guides + ("" if depth == 0 else ("   " if last else "│  ")))

    walk(roots, 0, "")
    return out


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


def _pick_path(on_pick: Callable, model: Any, node: TreeNode) -> Any:
    return call(on_pick, model, node.data)


# ---------------------------------------------------------------- state


class TreeState(Model):
    """Roots, the marked row, the open nodes and the children already loaded. Immutable.

        tree: TreeState = TreeState(roots, expanded={"src"})     # in the model
        m.tree.current                                          # the marked TreeNode (None when empty)
        TreeState.files(Path("."))                              # the file system

    Keys (routed by the App to the focused `Tree`): ↑/↓ (k/j), pgup/pgdn, home/end move; → (l) opens or goes to the
    first child, ← (h) closes or goes to the parent; enter or space opens/closes a folder ("toggle", node) and
    reports ("select", node) on a leaf. Children of a node with `load` are loaded once, when it opens.
    """

    roots: tuple = ()
    index: int = 0
    expanded: frozenset = frozenset()
    loaded: dict = field(default_factory=dict, compare=False, repr=False)  # node id -> children; never changed in place
    rows: tuple = field(default=(), compare=False, repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "roots", tuple(self.roots))
        object.__setattr__(self, "expanded", frozenset(self.expanded))
        object.__setattr__(self, "rows", tuple(flatten_tree(self.roots, self.expanded, self.loaded)))
        object.__setattr__(self, "index", clamp(self.index, 0, max(0, len(self.rows) - 1)))

    @classmethod
    def files(cls, root: Path | str, *, hidden: bool = False, **kwargs: Any) -> TreeState:
        """A tree over folder `root`: folders load their entries when they open."""
        return cls(file_roots(root, hidden), **kwargs)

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
        return getattr(msg, "name", None) in TREE_KEYS or isinstance(msg, Scroll)

    def handle(self, msg: Any) -> TreeState | tuple[TreeState, Events]:
        if isinstance(msg, Scroll):
            return self.move(msg.delta)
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
        if name == "home":
            return self.to(0)
        if name == "end":
            return self.to(len(self.rows) - 1)
        return self.move(ROW_STEPS.get(name, 0))

    def pick(self) -> tuple[TreeState, Events]:
        """enter on the marked node: a folder opens or closes ("toggle"), a leaf is chosen ("select")."""
        node = self.current
        if node is None:
            return self, ()
        if node.expandable:
            return self.toggle(), (("toggle", node),)
        return self, (("select", node),)


# ---------------------------------------------------------------- widget


class Tree(Widget):
    """Tree with expandable/collapsible nodes.

        Tree(roots, on_select=show, on_toggle=opened)      # plain roots: the App keeps the mark and the open nodes
        Tree(m.tree, on_select=show)                       # m.tree: a TreeState
        Tree.files(Path("."), on_pick=open_file)           # open_file(m, path)

    enter, space or a click on the marked row opens/closes a folder (`on_toggle(model, node)`) or chooses a leaf
    (`on_select(model, node)`); a click on another row marks it. The wheel moves the mark. Plain roots in a
    layout that does not give the tree its height (no `grow`, no `height`) need an `id` or `key`, so the App
    finds what is open before it measures the tree.
    """

    __slots__ = ("_view",)
    own_targets = True

    def __init__(self, roots: TreeState | Sequence[TreeNode], *, on_select: Callable | None = None,
                 on_toggle: Callable | None = None, value: Any = UNSET, key: Hashable | None = None,
                 focused: bool | None = None, style: StyleLike = None, **layout) -> None:
        state = roots if isinstance(roots, TreeState) else TreeState(tuple(roots))
        if not isinstance(roots, TreeState) and key is None:
            key = layout.get("id")  # kept by the App: with an id it is found before it is measured
        super().__init__(style, state=state, focused=focused, key=key, value=value,
                         on={"select": on_select, "toggle": on_toggle}, **layout)
        self._view: Rows | None = None

    @classmethod
    def files(cls, root: Path | str, *, hidden: bool = False, on_pick: Callable | None = None,
              **kwargs: Any) -> Tree:
        """A tree over folder `root`; folders load their entries when they open. Choosing a file calls
        `on_pick(model, path)`. Keep a `TreeState.files(root)` in the model to read the marked node."""
        if on_pick is not None:
            kwargs["on_select"] = partial(_pick_path, on_pick)
        return cls(file_roots(root, hidden), **kwargs)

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
        if isinstance(msg, Click):
            i = msg.target[1]
            return (state.to(i), ()) if i != state.index else state.pick()
        return split_events(state.handle(msg))

    def _items(self) -> list[Text]:
        out = []
        state = self.state
        for r in state.rows:
            n = r.node
            icon = ("▾ " if n.id in state.expanded else "▸ ") if n.expandable else "  "
            out.append(Text((r.prefix, "$border"), (icon, "$primary"), n.label, wrap=False))
        return out

    def _list(self) -> Rows:
        if self._view is None:
            self._view = Rows(self._items(), self.state.index, style=self.style, marker=" ", focused=self.focused,
                              id=self._tag())
        return self._view

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._list().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._view = None  # the App set the focus (and maybe the state) after the measure
        self._list().render(buf, rect)

