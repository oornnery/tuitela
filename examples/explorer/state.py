"""The explorer's model and its tree: folders load on demand, filtered by the search, sorted and with or without
hidden entries."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from explorer.files import SORTS, folders_of, is_folder, key_of, listing, safe_lstat
from tuitela import Field, Model, TreeNode, TreeState
from tuitela.widget import Node


@dataclass(frozen=True)
class Lister:
    """How folders are listed: it also loads a folder's children when the tree opens it (`TreeNode(load=...)`)."""

    root: Path
    hidden: bool = False
    sort: str = "name"
    shown: frozenset | None = None  # under a search: only these keys (matches and the folders that hold them)

    def node(self, path: Path) -> TreeNode:
        key = key_of(self.root, path)
        if path.is_symlink():
            return TreeNode(f"{path.name}@", key=key, data=path)  # a link is never opened
        if is_folder(path):
            return TreeNode(f"{path.name}/", key=key, data=path, load=self)
        return TreeNode(path.name, key=key, data=path)

    def children(self, path: Path) -> tuple[TreeNode, ...]:
        return tuple(self.node(p) for p in listing(path, self.hidden, self.sort)
                     if self.shown is None or key_of(self.root, p) in self.shown)

    def __call__(self, parent: TreeNode) -> tuple[TreeNode, ...]:
        return self.children(parent.data)


class Explorer(Model):
    root: Path = Path()
    tree: TreeState = TreeState()
    hidden: bool = False  # dotfiles and SKIP folders are listed
    sort: int = 0  # index into SORTS
    searching: bool = False
    query: Field = Field()
    before: frozenset | None = None  # folders open before the search (restored when it is cleared)
    shown: frozenset | None = None  # what the search leaves in the tree (None: everything)
    files: tuple[str, ...] | None = None  # every file, from the background scan (None: not scanned yet)
    finder_wanted: bool = False  # ctrl+f arrived before the scan finished
    bookmarks: tuple[str, ...] = ()  # shortcut: kept for the session only; save them to a file to keep them
    sizes: tuple[tuple[str, int], ...] = ()  # folder sizes measured on demand (key, bytes)
    sizing: str | None = None  # the folder being measured
    preview: Node | None = None  # built in a background job for `previewed`
    previewed: tuple | None = None  # the stamp of the entry `preview` shows (see `stamp`)
    looked: tuple | None = None  # the stamp of the last preview asked for because the file changed on disk

    @property
    def lister(self) -> Lister:
        return Lister(self.root, self.hidden, SORTS[self.sort], self.shown)

    @property
    def path(self) -> Path:
        found = self.tree.current
        return found.data if found is not None else self.root

    @property
    def key(self) -> str | None:
        found = self.tree.current
        return str(found.key) if found is not None else None

    @property
    def marked(self) -> bool:
        return self.tree.current is not None

    @property
    def on_file(self) -> bool:
        return self.marked and not is_folder(self.path) and not self.path.is_symlink()

    @property
    def on_folder(self) -> bool:
        return self.marked and is_folder(self.path)

    @property
    def folder(self) -> Path:
        """Where a new entry goes: the marked folder, else the folder of the marked file."""
        path = self.path
        return path if is_folder(path) else path.parent

    @property
    def stamp(self) -> tuple:
        """What the preview depends on: the marked path, the hidden flag, and the entry's change time and size."""
        info = safe_lstat(self.path)
        return str(self.path), self.hidden, info and (info.st_mtime_ns, info.st_size)

    @property
    def preview_stale(self) -> bool:
        return self.previewed != self.stamp

    @property
    def changed_on_disk(self) -> bool:
        """The previewed entry was written by another program, and no new preview was asked for yet."""
        now, before = self.stamp, self.previewed
        return before is not None and before[0] == now[0] and now not in (before, self.looked)

    def size_of(self, key: str) -> int | None:
        return next((n for k, n in self.sizes if k == key), None)


def start(root: Path) -> Explorer:
    root = root.resolve()
    return Explorer(root=root, tree=TreeState(Lister(root).children(root)))


def settled(tree: TreeState) -> TreeState:
    """Load the children of every open folder once, so moving the mark does not list them again."""
    while True:
        missing = {r.node.id: r.node.kids() for r in tree.rows if r.node.id in tree.expanded and r.node.expandable
                   and not r.node.children and r.node.id not in tree.loaded}
        if not missing:
            return tree
        tree = tree.set(loaded={**tree.loaded, **missing})


def relisted(m: Explorer, expanded: frozenset | None = None, index: int | None = None) -> Explorer:
    """List the tree again (after a change on disk, a new sort, a search): what is open stays open."""
    tree = m.tree.with_roots(m.lister.children(m.root))
    if expanded is not None:
        tree = tree.set(expanded=expanded)
    if index is not None:
        tree = tree.set(index=index)
    return m.set(tree=settled(tree))


def marked_at(m: Explorer, key: str | None) -> Explorer:
    """Mark the row of `key` (the first row if it is not shown)."""
    rows = m.tree.rows
    return m.set(tree=m.tree.to(next((i for i, r in enumerate(rows) if r.node.key == key), 0)))


def revealed(m: Explorer, key: str) -> Explorer:
    """Open the folders that hold `key` and mark it."""
    return marked_at(m.set(tree=settled(m.tree.set(expanded=m.tree.expanded | folders_of(key)))), key)
