"""File explorer: tree, breadcrumbs, search across folders, a fuzzy finder and a preview.

    uv run python examples/explorer.py [folder]

Shows: a TreeState whose folders load on demand (`TreeNode(load=...)`), expand and collapse all, a search that
looks inside closed folders and opens the ones with matches, a fuzzy finder (ctrl+f) over every file built
in a background job (`work`), clickable Breadcrumbs, Code/Markdown in a scrolling Viewport and copying the path.
Every key in the footer is also a button.
"""

from __future__ import annotations

import os
import sys
from functools import partial
from pathlib import Path

from tuitela import (
    App,
    Breadcrumbs,
    Code,
    Field,
    Footer,
    Input,
    Markdown,
    Model,
    Panel,
    Text,
    Tree,
    TreeNode,
    TreeState,
    Update,
    Viewport,
    col,
    copy,
    focus,
    row,
    toast,
    work,
)
from tuitela.widgets.data.finder import find

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
SKIP = {"__pycache__", "node_modules", ".venv", ".git", "dist", "build"}
MAX_ENTRIES = 300  # entries listed per folder
MAX_FILES = 50_000  # files the background scan indexes (search and finder)
MAX_MATCHES = 500  # search results shown in the tree
EXPAND_LIMIT = 200  # folders "expand all" opens, breadth first
MAX_PREVIEW = 40_000
LANGUAGES = {".py": "python", ".js": "javascript", ".ts": "javascript", ".rs": "rust", ".go": "go",
             ".sh": "bash", ".json": "json", ".toml": "toml"}


class Explorer(Model):
    tree: TreeState = TreeState()
    searching: bool = False
    query: Field = Field()
    before: frozenset | None = None  # folders open before the search (restored when it is cleared)
    files: tuple[str, ...] | None = None  # every file, from the background scan (None: not scanned yet)
    finder_wanted: bool = False  # ctrl+f arrived before the scan finished


# ---------------------------------------------------------------- the file system


def visible(path: Path) -> bool:
    return not path.name.startswith(".") and path.name not in SKIP


def folders_first(path: Path) -> tuple[bool, str]:
    return not path.is_dir(), path.name.lower()


def listing(path: Path) -> list[Path]:
    try:
        entries = sorted(path.iterdir(), key=folders_first)
    except OSError:
        return []
    return [e for e in entries if visible(e)][:MAX_ENTRIES]


def key_of(path: Path) -> str:
    return str(path.relative_to(ROOT))


def scan() -> tuple[str, ...]:
    """Every file under ROOT (relative paths), up to MAX_FILES. Runs in a background job."""
    found: list[str] = []
    for folder, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP)
        base = Path(folder)
        found += [key_of(base / n) for n in sorted(names) if not n.startswith(".")]
        if len(found) >= MAX_FILES:
            break
    return tuple(found[:MAX_FILES])


def folders_of(key: str) -> set[str]:
    """The folders that hold `key` ("a/b/c.py" -> {"a", "a/b"})."""
    parts = Path(key).parts
    return {str(Path(*parts[:i])) for i in range(1, len(parts))}


# ---------------------------------------------------------------- the tree


def node(path: Path, shown: frozenset | None) -> TreeNode:
    if path.is_dir():
        return TreeNode(f"{path.name}/", key=key_of(path), data=path, load=partial(folder, shown=shown))
    return TreeNode(path.name, key=key_of(path), data=path)


def folder(parent: TreeNode, shown: frozenset | None) -> tuple[TreeNode, ...]:
    return children(parent.data, shown)


def children(path: Path, shown: frozenset | None = None) -> tuple[TreeNode, ...]:
    """The entries of `path`; under a search only the matching files and their folders (`shown`)."""
    return tuple(node(p, shown) for p in listing(path) if shown is None or key_of(p) in shown)


def start() -> Explorer:
    return Explorer(tree=TreeState(children(ROOT)))


def current(m: Explorer) -> Path:
    found = m.tree.current
    return found.data if found is not None else ROOT


def marked(m: Explorer, key: str | None) -> Explorer:
    """Mark the row of `key` (the first row if it is not shown)."""
    rows = m.tree.rows
    return m.set(tree=m.tree.to(next((i for i, r in enumerate(rows) if r.node.key == key), 0)))


def preview(path: Path):
    try:
        if path.is_dir():
            return Text(f"folder with {sum(1 for _ in path.iterdir())} items", style="$muted")
        data = path.read_bytes()[:MAX_PREVIEW]
    except OSError as e:
        return Text(f"could not read it: {e}", style="$error")
    if b"\0" in data:
        return Text(f"binary file ({path.stat().st_size} bytes)", style="$muted")
    text = data.decode("utf-8", errors="replace")
    return Markdown(text) if path.suffix == ".md" else Code(text, LANGUAGES.get(path.suffix))


def preview_key(key: str):
    return preview(ROOT / key)


# ---------------------------------------------------------------- search


def filtered(m: Explorer, shown: frozenset | None, expanded: frozenset) -> TreeState:
    return m.tree.with_roots(children(ROOT, shown)).set(expanded=expanded, index=0)


def searched(m: Explorer, text: str) -> Explorer:
    """Filter by name inside every folder (once the scan is done) and open the folders with matches."""
    before = m.tree.expanded if m.before is None else m.before
    text = text.lower()
    if not text:
        return m.set(tree=filtered(m, None, before), before=None)
    if m.files is None:
        return m.set(before=before)
    matches = [f for f in m.files if text in os.path.basename(f).lower()][:MAX_MATCHES]
    holders = set().union(*map(folders_of, matches)) if matches else set()
    return m.set(tree=filtered(m, frozenset(holders | set(matches)), before | holders), before=before)


def scanned(m: Explorer, files: tuple[str, ...]):
    ready = searched(m.set(files=files, finder_wanted=False), m.query.value)
    return (ready, open_finder(ready)[1]) if m.finder_wanted else ready


def end_search(m: Explorer):
    return m.set(searching=False), focus("tree")


def clear_search(m: Explorer):
    return searched(m, "").set(searching=False, query=Field()), focus("tree")


# ---------------------------------------------------------------- keys

update = Update()


@update.key("+", help="expand all")
def expand_all(m: Explorer) -> Explorer:
    """Open folders breadth first, up to EXPAND_LIMIT, so a huge tree cannot freeze the app."""
    opened, queue = set(m.tree.expanded), [ROOT]
    while queue and len(opened) < EXPAND_LIMIT:
        subfolders = [p for p in listing(queue.pop(0)) if p.is_dir()]
        opened |= {key_of(p) for p in subfolders[: EXPAND_LIMIT - len(opened)]}
        queue += subfolders
    return m.set(tree=m.tree.set(expanded=frozenset(opened)))


@update.key("-", help="collapse all")
def collapse_all(m: Explorer) -> Explorer:
    return m.set(tree=m.tree.set(expanded=frozenset(), index=0))


@update.key("/", help="search")
def start_search(m: Explorer):
    started = m.set(searching=True)
    if m.files is None:
        return started, [work(scan, name="scan", on_done=scanned), focus("query")]
    return started, focus("query")


@update.key("ctrl+f", help="find file")
def open_finder(m: Explorer):
    if m.files is None:
        return m.set(finder_wanted=True), [work(scan, name="scan", on_done=scanned),
                                           toast("indexing files…", title="Finder")]
    return m, find(m.files, on_pick=reveal, title=f"Find in {ROOT.name}", preview=preview_key)


def reveal(m: Explorer, key: str) -> Explorer:
    """Open the folders that hold the picked file and mark it."""
    shown = clear_search(m)[0]
    return marked(shown.set(tree=shown.tree.set(expanded=shown.tree.expanded | folders_of(key))), key)


@update.key("c", help="copy path")
def copy_path(m: Explorer):
    path = str(current(m))
    return m, [copy(path), toast(path, "success", "Path copied")]


def crumb(m: Explorer, i: int) -> Explorer:
    """Clicking a part of the path marks that folder."""
    parts = current(m).relative_to(ROOT).parts[:i]
    return marked(m, str(Path(*parts)) if parts else None)


# ---------------------------------------------------------------- view


def search_bar(m: Explorer) -> list:
    if not (m.searching or m.query.value):
        return []
    note = " indexing…" if m.files is None else ""
    return [row(Text("/ ", style="$primary"),
                Input(m.query, placeholder="search names in every folder…", suffix=note, on_change=searched,
                      on_submit=end_search, on_cancel=clear_search, grow=1))]


def view(m: Explorer):
    path = current(m)
    tree = Tree(m.tree, id="files") if len(m.tree) else Text("nothing found", style="$muted")
    crumbs = Breadcrumbs((ROOT.name, *path.relative_to(ROOT).parts), on_pick=crumb)
    shown = Viewport(preview(path), key=("preview", str(path)), grow=1)  # a new file starts at the top
    return col(
        row(Panel(col(*search_bar(m), tree), title="files", width=36),
            Panel(col(crumbs, shown, gap=1), title=path.name, grow=1), gap=1, grow=1),
        Footer(),
        gap=1,
    )


if __name__ == "__main__":
    App(start(), update, view, border="square").run()
